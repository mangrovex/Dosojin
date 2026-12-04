from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsCarrierServiceOrder(models.Model):
    _inherit = "tms.carrier.service.order"

    resource_assignment_id = fields.Many2one(
        "tms.carrier.resource.assignment",
        readonly=True,
        copy=False,
    )
    resource_state = fields.Selection(
        [
            ("pending", "Recursos pendientes"),
            ("assigned", "Recursos asignados"),
        ],
        default="pending",
        required=True,
        tracking=True,
        index=True,
    )
    resources_notified_at = fields.Datetime(readonly=True, copy=False)
    resources_activity_id = fields.Many2one(
        "mail.activity",
        readonly=True,
        copy=False,
    )
    documentation_required = fields.Boolean(tracking=True)
    documentation_state = fields.Selection(
        [
            ("undecided", "Por definir"),
            ("not_required", "No requerida"),
            ("pending", "Pendiente"),
            ("complete", "Completa"),
        ],
        default="undecided",
        required=True,
        tracking=True,
        index=True,
    )
    service_document_ids = fields.One2many(
        "tms.carrier.service.document",
        "carrier_service_order_id",
        string="Documentación del servicio",
    )
    service_document_count = fields.Integer(
        compute="_compute_document_progress",
        store=True,
    )
    required_document_count = fields.Integer(
        string="Documentos requeridos",
        default=1,
        tracking=True,
    )
    available_document_count = fields.Integer(
        string="Documentos disponibles",
        compute="_compute_document_progress",
        store=True,
    )
    sent_document_count = fields.Integer(
        string="Documentos enviados",
        compute="_compute_document_progress",
        store=True,
    )
    missing_document_count = fields.Integer(
        string="Documentos faltantes",
        compute="_compute_document_progress",
        store=True,
    )
    documents_sent_at = fields.Datetime(readonly=True, copy=False)
    documents_sent_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    documents_activity_id = fields.Many2one(
        "mail.activity",
        readonly=True,
        copy=False,
    )

    _required_document_count_check = models.Constraint(
        "CHECK(required_document_count > 0)",
        "La cantidad de documentos requeridos debe ser mayor que cero.",
    )

    @api.depends(
        "service_document_ids.state",
        "required_document_count",
        "documentation_required",
    )
    def _compute_document_progress(self):
        for provider_order in self:
            documents = provider_order.service_document_ids
            available = len(
                documents.filtered(lambda document: document.state == "uploaded")
            )
            sent = len(
                documents.filtered(
                    lambda document: document.state
                                     in ("sent", "registered", "rejected")
                )
            )
            usable = len(
                documents.filtered(
                    lambda document: document.state in ("sent", "registered")
                )
            )
            provider_order.service_document_count = len(documents)
            provider_order.available_document_count = available
            provider_order.sent_document_count = sent
            provider_order.missing_document_count = (
                max(
                    provider_order.required_document_count - usable,
                    0,
                )
                if provider_order.documentation_required
                else 0
            )

    def action_assign_resources(self, vehicle, driver):
        self.ensure_one()
        actor = self._response_actor()
        self._check_response_actor(actor)
        vehicle = self.env["tms.carrier.vehicle"].browse(vehicle.id).exists()
        driver = self.env["tms.carrier.driver"].browse(driver.id).exists()
        if not vehicle or not driver:
            raise ValidationError(_("No se encontraron los recursos seleccionados."))
        if self.state != "accepted":
            raise UserError(_("La orden debe estar aceptada para asignar recursos."))
        if self.resource_state == "assigned":
            raise UserError(_("La orden ya tiene recursos asignados."))
        vehicle.ensure_one()
        driver.ensure_one()
        if vehicle.carrier_profile_id.id != self.carrier_profile_id.id:
            raise ValidationError(_("El vehículo no pertenece al proveedor asignado."))
        if driver.carrier_profile_id.id != self.carrier_profile_id.id:
            raise ValidationError(_("El conductor no pertenece al proveedor asignado."))
        self.carrier_profile_id.check_eligible(self.cargo_mode)
        vehicle.check_eligible()
        driver.check_eligible()
        self._notification_requirements("resources")

        assignment = self.env["tms.carrier.resource.assignment"].create(
            {
                "carrier_service_order_id": self.id,
                "vehicle_id": vehicle.id,
                "driver_id": driver.id,
                "assigned_at": fields.Datetime.now(),
                "assigned_by_id": actor.id,
            }
        )
        self.write(
            {
                "resource_assignment_id": assignment.id,
                "resource_state": "assigned",
            }
        )
        self._notify_account_manager_tms05("resources")
        self.message_post(
            body=_(
                "El proveedor asignó vehículo %(vehicle)s y conductor %(driver)s.",
                vehicle=vehicle.vehicle_id.display_name,
                driver=driver.display_name,
            ),
            author_id=actor.partner_id.id,
        )
        return assignment

    def action_require_documentation(self, required_count=None):
        actor = self._response_actor()
        try:
            count = int(required_count or 0)
        except (TypeError, ValueError) as error:
            raise ValidationError(
                _("La cantidad de documentos requeridos no es válida.")
            ) from error
        for provider_order in self:
            provider_order._check_response_actor(actor)
            if provider_order.state != "accepted":
                raise UserError(_("La orden debe estar aceptada."))
            if provider_order.resource_state != "assigned":
                raise ValidationError(
                    _("Asigne los recursos antes de definir la documentación.")
                )
            document_count = count or provider_order.required_document_count
            if document_count <= 0:
                raise ValidationError(
                    _("La cantidad de documentos requeridos debe ser mayor que cero.")
                )
            if (
                    provider_order.documentation_state != "undecided"
                    and required_count is not None
                    and document_count != provider_order.required_document_count
            ):
                raise UserError(
                    _("No cambie la cantidad requerida después de iniciar el flujo.")
                )
            provider_order.with_context(tms_document_reception=True).write(
                {
                    "documentation_required": True,
                    "documentation_state": "pending",
                    "required_document_count": document_count,
                }
            )
        return True

    def action_mark_documentation_not_required(self):
        actor = self._response_actor()
        for provider_order in self:
            provider_order._check_response_actor(actor)
            if provider_order.state != "accepted":
                raise UserError(_("La orden debe estar aceptada."))
            if provider_order.resource_state != "assigned":
                raise ValidationError(
                    _("Asigne los recursos antes de definir la documentación.")
                )
            if provider_order.service_document_ids:
                raise ValidationError(
                    _("Existen documentos cargados; la orden debe tratarlos como requeridos.")
                )
        self.write(
            {
                "documentation_required": False,
                "documentation_state": "not_required",
            }
        )
        return True

    def action_send_documents(self):
        actor = self._response_actor()
        for provider_order in self:
            provider_order._check_response_actor(actor)
            if provider_order.state != "accepted":
                raise UserError(_("La orden debe estar aceptada."))
            if provider_order.resource_state != "assigned":
                raise ValidationError(_("La orden no tiene recursos asignados."))
            if not provider_order.documentation_required:
                raise ValidationError(_("Marque que el servicio requiere documentación."))
            documents = provider_order.service_document_ids.filtered(
                lambda document: document.state == "uploaded"
            )
            if not documents:
                raise ValidationError(
                    _("Cargue al menos un documento antes de enviarlo.")
                )
            provider_order._notification_requirements("documents")
            provider_order._notify_account_manager_tms05(
                "documents",
                attachment_ids=documents.attachment_id.ids,
            )
            now = fields.Datetime.now()
            documents.write(
                {
                    "state": "sent",
                    "sent_at": now,
                    "sent_by_id": actor.id,
                }
            )
            total_sent = len(
                provider_order.service_document_ids.filtered(
                    lambda document: document.state
                                     in ("sent", "registered", "rejected")
                )
            )
            usable_sent = len(
                provider_order.service_document_ids.filtered(
                    lambda document: document.state in ("sent", "registered")
                )
            )
            is_complete = usable_sent >= provider_order.required_document_count
            provider_order.with_context(tms_document_reception=True).write(
                {
                    "documentation_state": (
                        "complete" if is_complete else "pending"
                    ),
                    "document_reception_state": "pending",
                    "documents_sent_at": now,
                    "documents_sent_by_id": actor.id,
                }
            )
            provider_order.message_post(
                body=_(
                    "El proveedor envió %(count)s documento(s) al responsable.",
                    count=len(documents),
                ),
                author_id=actor.partner_id.id,
                attachment_ids=documents.attachment_id.ids,
            )
            if not is_complete:
                provider_order.message_post(
                    body=_(
                        "La documentación continúa incompleta: %(sent)s de %(required)s documentos enviados.",
                        sent=total_sent,
                        required=provider_order.required_document_count,
                    )
                )
        return True

    def _notification_requirements(self, response):
        if response in ("accepted", "rejected"):
            return super()._notification_requirements(response)
        self.ensure_one()
        manager = self.service_order_id.account_manager_id
        if not manager:
            raise ValidationError(
                _("La orden no tiene un responsable de cuenta para notificar.")
            )
        if not manager.email:
            raise ValidationError(
                _("El responsable de cuenta %s no tiene correo electrónico.")
                % manager.display_name
            )
        template_xmlid = (
            "tms_carrier.mail_template_carrier_resources_assigned"
            if response == "resources"
            else "tms_carrier.mail_template_carrier_documents_sent"
        )
        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template:
            raise UserError(_("No está configurada la plantilla de notificación."))
        return manager, template

    def _notify_account_manager_tms05(self, response, attachment_ids=None):
        self.ensure_one()
        manager, template = self._notification_requirements(response)
        email_values = {}
        if attachment_ids:
            email_values["attachment_ids"] = [(6, 0, attachment_ids)]
        if email_values:
            template.send_mail(
                self.id,
                force_send=False,
                email_values=email_values,
            )
        else:
            template.send_mail(self.id, force_send=False)
        summary = (
            _("Recursos asignados por el proveedor")
            if response == "resources"
            else _("Documentación recibida del proveedor")
        )
        activity = (
            self.documents_activity_id.exists()
            if response == "documents"
            else self.env["mail.activity"]
        )
        if not activity:
            activity = self.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=manager.id,
                summary=summary,
                note=_(
                    "Revise la orden %(order)s del proveedor %(provider)s.",
                    order=self.name,
                    provider=self.provider_id.display_name,
                ),
            )
        if response == "resources":
            self.resources_activity_id = activity[:1]
        else:
            self.with_context(tms_document_reception=True).write(
                {"documents_activity_id": activity[:1].id}
            )
        self.message_post(
            body=_(
                "Se notificó %(event)s al responsable %(manager)s.",
                event=(
                    _("la asignación de recursos")
                    if response == "resources"
                    else _("la documentación")
                ),
                manager=manager.display_name,
            ),
            partner_ids=manager.partner_id.ids,
            attachment_ids=attachment_ids or [],
        )
        if response == "resources":
            self.resources_notified_at = fields.Datetime.now()
        return True


class TmsCarrierResourceAssignment(models.Model):
    _name = "tms.carrier.resource.assignment"
    _description = "Recursos asignados por el proveedor"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "assigned_at desc, id desc"

    carrier_service_order_id = fields.Many2one(
        "tms.carrier.service.order",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    carrier_profile_id = fields.Many2one(
        related="carrier_service_order_id.carrier_profile_id",
        store=True,
        index=True,
    )
    vehicle_id = fields.Many2one(
        "tms.carrier.vehicle",
        required=True,
        ondelete="restrict",
        check_company=True,
        tracking=True,
        index=True,
    )
    driver_id = fields.Many2one(
        "tms.carrier.driver",
        required=True,
        ondelete="restrict",
        check_company=True,
        tracking=True,
        index=True,
    )
    assigned_at = fields.Datetime(required=True, readonly=True, index=True)
    assigned_by_id = fields.Many2one("res.users", required=True, readonly=True)
    state = fields.Selection(
        [("assigned", "Asignado"), ("released", "Liberado")],
        default="assigned",
        required=True,
        tracking=True,
        index=True,
    )
    planned_start = fields.Datetime(
        related="carrier_service_order_id.planned_start",
        store=True,
        index=True,
    )
    planned_end = fields.Datetime(
        related="carrier_service_order_id.planned_end",
        store=True,
        index=True,
    )
    company_id = fields.Many2one(
        related="carrier_service_order_id.company_id",
        store=True,
        index=True,
    )

    _provider_order_unique = models.Constraint(
        "UNIQUE(carrier_service_order_id)",
        "La orden del proveedor ya tiene recursos asignados.",
    )

    @api.constrains("vehicle_id", "driver_id", "planned_start", "planned_end", "state")
    def _check_resource_overlap(self):
        for assignment in self.filtered(lambda record: record.state == "assigned"):
            domain = [
                ("id", "!=", assignment.id),
                ("state", "=", "assigned"),
                ("planned_start", "<", assignment.planned_end),
                ("planned_end", ">", assignment.planned_start),
            ]
            if self.search_count(
                    domain + [("vehicle_id", "=", assignment.vehicle_id.id)]
            ):
                raise ValidationError(
                    _("El vehículo ya está asignado en el intervalo planificado.")
                )
            if self.search_count(
                    domain + [("driver_id", "=", assignment.driver_id.id)]
            ):
                raise ValidationError(
                    _("El conductor ya está asignado en el intervalo planificado.")
                )

    def unlink(self):
        raise UserError(_("Libere la asignación; no elimine su trazabilidad."))


class TmsCarrierServiceDocument(models.Model):
    _name = "tms.carrier.service.document"
    _description = "Documento del servicio enviado por proveedor"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, tracking=True)
    carrier_service_order_id = fields.Many2one(
        "tms.carrier.service.order",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    attachment_id = fields.Many2one(
        "ir.attachment",
        required=True,
        ondelete="restrict",
    )
    state = fields.Selection(
        [("uploaded", "Cargado"), ("sent", "Enviado")],
        default="uploaded",
        required=True,
        tracking=True,
        index=True,
    )
    sent_at = fields.Datetime(readonly=True, copy=False)
    sent_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    provider_id = fields.Many2one(
        related="carrier_service_order_id.provider_id",
        store=True,
        index=True,
    )
    company_id = fields.Many2one(
        related="carrier_service_order_id.company_id",
        store=True,
        index=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            provider_order = self.env["tms.carrier.service.order"].browse(
                values.get("carrier_service_order_id")
            ).exists()
            if provider_order and (
                    provider_order.state != "accepted"
                    or provider_order.resource_state != "assigned"
                    or provider_order.documentation_state != "pending"
            ):
                raise ValidationError(
                    _("La orden no admite nueva documentación en su estado actual.")
                )
        return super().create(vals_list)

    def unlink(self):
        if self.filtered(lambda document: document.state == "sent"):
            raise UserError(_("No puede eliminarse documentación ya enviada."))
        return super().unlink()
