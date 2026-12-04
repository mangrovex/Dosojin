from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class TmsCarrierServiceOrder(models.Model):
    _inherit = "tms.carrier.service.order"

    document_reception_state = fields.Selection(
        [
            ("not_applicable", "No aplica"),
            ("pending", "Pendiente de registro"),
            ("incomplete", "Incompleta"),
            ("complete", "Completa"),
        ],
        default="not_applicable",
        required=True,
        tracking=True,
        index=True,
    )
    registered_document_count = fields.Integer(
        compute="_compute_reception_progress",
        store=True,
    )
    rejected_document_count = fields.Integer(
        compute="_compute_reception_progress",
        store=True,
    )
    document_reception_completed_at = fields.Datetime(readonly=True, copy=False)
    document_reception_completed_by_id = fields.Many2one(
        "res.users",
        readonly=True,
        copy=False,
    )

    def write(self, values):
        protected = {
            "document_reception_state",
            "document_reception_completed_at",
            "document_reception_completed_by_id",
            "documents_activity_id",
        }
        if protected.intersection(values) and not self.env.context.get(
                "tms_document_reception"
        ):
            raise UserError(
                _("Use las acciones documentales para modificar la recepción.")
            )
        return super().write(values)

    @api.depends("service_document_ids.state", "documentation_required")
    def _compute_reception_progress(self):
        for provider_order in self:
            provider_order.registered_document_count = len(
                provider_order.service_document_ids.filtered(
                    lambda document: document.state == "registered"
                )
            )
            provider_order.rejected_document_count = len(
                provider_order.service_document_ids.filtered(
                    lambda document: document.state == "rejected"
                )
            )

    def action_mark_document_reception_incomplete(self):
        actor = self.env.user
        self._check_document_reception_authorization(actor)
        for provider_order in self:
            if not provider_order.documentation_required:
                raise ValidationError(_("El servicio no requiere documentación."))
            if not provider_order.service_document_ids.filtered(
                    lambda document: document.state
                                     in ("sent", "registered", "rejected")
            ):
                raise ValidationError(_("No existen documentos enviados para revisar."))
            provider_order.with_context(tms_document_reception=True).sudo().write(
                {
                    "document_reception_state": "incomplete",
                    "documentation_state": "pending",
                    "document_reception_completed_at": False,
                    "document_reception_completed_by_id": False,
                }
            )
            provider_order.sudo().message_post(
                body=_(
                    "Documentación marcada incompleta por %(user)s: "
                    "%(accepted)s aceptado(s), %(rejected)s rechazado(s).",
                    user=actor.display_name,
                    accepted=provider_order.registered_document_count,
                    rejected=provider_order.rejected_document_count,
                )
            )
        return True

    def action_mark_document_reception_complete(self):
        actor = self.env.user
        self._check_document_reception_authorization(actor)
        for provider_order in self:
            pending = provider_order.service_document_ids.filtered(
                lambda document: document.state == "sent"
            )
            if pending:
                raise ValidationError(
                    _("Registre todos los documentos enviados antes de completar.")
                )
            if (
                    provider_order.registered_document_count
                    < provider_order.required_document_count
            ):
                raise ValidationError(
                    _(
                        "Se requieren %(required)s documentos aceptados y existen %(registered)s.",
                        required=provider_order.required_document_count,
                        registered=provider_order.registered_document_count,
                    )
                )
            now = fields.Datetime.now()
            provider_order.with_context(tms_document_reception=True).sudo().write(
                {
                    "document_reception_state": "complete",
                    "document_reception_completed_at": now,
                    "document_reception_completed_by_id": actor.id,
                }
            )
            if provider_order.documents_activity_id.exists():
                provider_order.documents_activity_id.sudo().action_done()
                provider_order.with_context(
                    tms_document_reception=True
                ).sudo().write({"documents_activity_id": False})
            provider_order.sudo().message_post(
                body=_(
                    "Documentación del servicio validada como completa por %s.",
                    actor.display_name,
                )
            )
            provider_order._after_document_reception_complete()
        return True

    def _check_document_reception_authorization(self, actor):
        operational = (
                actor.has_group("tms_core.tms_group_operations")
                or actor.has_group("tms_core.tms_group_planner")
                or actor.has_group("tms_core.tms_group_manager")
                or actor.has_group("base.group_system")
        )
        if not operational and not actor.has_group(
                "tms_core.tms_group_commercial"
        ):
            raise AccessError(_("No tiene permisos para registrar documentos."))
        if not operational:
            foreign = self.filtered(
                lambda order: order.service_order_id.account_manager_id != actor
            )
            if foreign:
                raise AccessError(
                    _("Solo puede registrar documentos de sus propias cuentas.")
                )
        return True

    def _after_document_reception_complete(self):
        """Hook para procesos que esperan la validación documental."""
        return True


class TmsCarrierServiceDocument(models.Model):
    _inherit = "tms.carrier.service.document"

    state = fields.Selection(
        selection_add=[
            ("registered", "Registrado y aceptado"),
            ("rejected", "Registrado con novedad"),
        ],
        ondelete={"registered": "set default", "rejected": "set default"},
    )
    reception_result = fields.Selection(
        [("accepted", "Aceptado"), ("rejected", "Rechazado")],
        readonly=True,
        copy=False,
    )
    document_type = fields.Selection(
        [
            ("vehicle", "Vehículo"),
            ("driver", "Conductor"),
            ("cargo", "Carga"),
            ("service", "Servicio"),
            ("other", "Otro"),
        ],
        readonly=True,
        copy=False,
    )
    external_reference = fields.Char(readonly=True, copy=False)
    reception_notes = fields.Text(readonly=True, copy=False)
    received_at = fields.Datetime(readonly=True, copy=False, index=True)
    received_by_id = fields.Many2one("res.users", readonly=True, copy=False)

    def write(self, values):
        protected = {
            "reception_result",
            "document_type",
            "external_reference",
            "reception_notes",
            "received_at",
            "received_by_id",
        }
        protected_state = "state" in values and any(
            document.state in ("sent", "registered", "rejected")
            for document in self
        )
        if (
                protected.intersection(values) or protected_state
        ) and not self.env.context.get("tms_document_reception"):
            raise UserError(
                _("Use la acción Registrar para modificar la recepción documental.")
            )
        return super().write(values)

    def action_open_reception_wizard(self):
        self.ensure_one()
        self.carrier_service_order_id._check_document_reception_authorization(
            self.env.user
        )
        if self.state != "sent":
            raise UserError(_("Solo puede registrar un documento enviado."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Registrar documento recibido"),
            "res_model": "tms.document.reception.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_document_id": self.id},
        }

    def _register_reception(self, values):
        self.ensure_one()
        actor = self.env.user
        provider_order = self.carrier_service_order_id
        provider_order._check_document_reception_authorization(actor)
        if self.state != "sent":
            raise UserError(_("El documento ya fue registrado."))
        result = values["reception_result"]
        self.with_context(tms_document_reception=True).sudo().write(
            {
                "state": "registered" if result == "accepted" else "rejected",
                "reception_result": result,
                "document_type": values["document_type"],
                "external_reference": values.get("external_reference"),
                "reception_notes": values.get("reception_notes"),
                "received_at": fields.Datetime.now(),
                "received_by_id": actor.id,
            }
        )
        provider_order.with_context(tms_document_reception=True).sudo().write(
            {"document_reception_state": "pending"}
        )
        provider_order.sudo().message_post(
            body=_(
                "Documento %(document)s registrado por %(user)s con resultado %(result)s.",
                document=self.name,
                user=actor.display_name,
                result=_("Aceptado") if result == "accepted" else _("Rechazado"),
            ),
            attachment_ids=self.attachment_id.ids,
        )
        return True


class TmsDocumentReceptionWizard(models.TransientModel):
    _name = "tms.document.reception.wizard"
    _description = "Registro de documento recibido"

    document_id = fields.Many2one(
        "tms.carrier.service.document",
        required=True,
        readonly=True,
    )
    carrier_service_order_id = fields.Many2one(
        related="document_id.carrier_service_order_id",
        readonly=True,
    )
    attachment_id = fields.Many2one(
        related="document_id.attachment_id",
        readonly=True,
    )
    document_type = fields.Selection(
        [
            ("vehicle", "Vehículo"),
            ("driver", "Conductor"),
            ("cargo", "Carga"),
            ("service", "Servicio"),
            ("other", "Otro"),
        ],
        required=True,
        default="service",
    )
    external_reference = fields.Char()
    reception_result = fields.Selection(
        [("accepted", "Aceptar"), ("rejected", "Registrar con novedad")],
        required=True,
        default="accepted",
    )
    reception_notes = fields.Text()

    def action_confirm(self):
        self.ensure_one()
        if self.reception_result == "rejected" and not self.reception_notes:
            raise ValidationError(
                _("Indique la novedad cuando el documento es rechazado.")
            )
        self.document_id._register_reception(
            {
                "document_type": self.document_type,
                "external_reference": self.external_reference,
                "reception_result": self.reception_result,
                "reception_notes": self.reception_notes,
            }
        )
        return {"type": "ir.actions.act_window_close"}
