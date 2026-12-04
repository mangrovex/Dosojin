from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import email_split

OPERATION_TYPES = [
    ("import", "Importación"),
    ("export", "Exportación"),
    ("warehouse_to_warehouse", "Bodega a bodega"),
    ("distribution", "Distribución"),
    ("pickup", "Retiro"),
    ("last_mile", "Última milla"),
    ("other", "Otro"),
]

CARGO_MODES = [
    ("fcl", "FCL"),
    ("lcl", "LCL"),
    ("loose", "Carga suelta"),
    ("refrigerated", "Refrigerada"),
    ("dangerous", "Peligrosa"),
    ("oversized", "Sobredimensionada"),
    ("bulk", "Granel"),
    ("other", "Otra"),
]

ORDER_STATES = [
    ("draft", "Borrador"),
    ("quoted", "Cotizada"),
    ("confirmed", "Confirmada"),
    ("to_plan", "Por planificar"),
    ("tendering", "En licitación"),
    ("assigned", "Asignada"),
    ("dispatched", "Despachada"),
    ("in_transit", "En tránsito"),
    ("delivered", "Entregada"),
    ("pod_pending", "POD pendiente"),
    ("completed", "Completada"),
    ("invoiced", "Facturada"),
    ("settled", "Liquidada"),
    ("closed", "Cerrada"),
    ("cancelled", "Cancelada"),
    ("on_hold", "En espera"),
    ("incident", "Con incidente"),
    ("rejected", "Rechazada"),
]


class TmsBranch(models.Model):
    _name = "tms.branch"
    _description = "Sucursal TMS"
    _order = "company_id, name"

    name = fields.Char(required=True)
    code = fields.Char(required=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)",
        "El código de sucursal debe ser único por compañía.",
    )


class TmsServiceLevel(models.Model):
    _name = "tms.service.level"
    _description = "Nivel de servicio TMS"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    target_hours = fields.Float()
    minimum_margin_percentage = fields.Float(default=10.0)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)",
        "El código de nivel de servicio debe ser único por compañía.",
    )


class TmsServiceRequest(models.Model):
    _name = "tms.service.request"
    _description = "Solicitud de transporte"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(default="/", required=True, readonly=True, copy=False, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    branch_id = fields.Many2one("tms.branch", check_company=True, tracking=True)
    partner_id = fields.Many2one("res.partner", required=True, index=True, tracking=True)
    contact_id = fields.Many2one("res.partner", tracking=True)
    requested_by_id = fields.Many2one("res.users", default=lambda self: self.env.user)
    account_manager_id = fields.Many2one(
        "res.users",
        string="Responsable de la cuenta",
        tracking=True,
        index=True,
    )
    source = fields.Selection(
        [("backend", "Backend"), ("portal", "Portal"), ("api", "API"), ("email", "Email")],
        default="backend",
        required=True,
        tracking=True,
    )
    operation_type = fields.Selection(OPERATION_TYPES, tracking=True)
    cargo_mode = fields.Selection(CARGO_MODES, tracking=True)
    service_type = fields.Selection(
        [("dedicated", "Dedicado"), ("consolidated", "Consolidado"), ("express", "Express")],
        default="dedicated",
    )
    origin_id = fields.Many2one("res.partner", tracking=True)
    destination_id = fields.Many2one("res.partner", tracking=True)
    planned_start = fields.Datetime(tracking=True)
    planned_end = fields.Datetime(tracking=True)
    weight = fields.Float()
    volume = fields.Float()
    cargo_description = fields.Text()
    customer_reference = fields.Char(index=True)
    email_from = fields.Char(readonly=True, copy=False, index=True)
    email_subject = fields.Char(readonly=True, copy=False)
    email_message_id = fields.Char(readonly=True, copy=False, index=True)
    received_at = fields.Datetime(readonly=True, copy=False, index=True)
    registered_at = fields.Datetime(readonly=True, copy=False)
    registered_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    account_manager_notified_at = fields.Datetime(readonly=True, copy=False)
    email_attachment_ids = fields.Many2many(
        "ir.attachment",
        compute="_compute_email_attachments",
        string="Adjuntos del correo",
    )
    email_attachment_count = fields.Integer(compute="_compute_email_attachments")
    state = fields.Selection(
        [("received", "Recibida"), ("draft", "Registrada"), ("qualified", "Calificada"), ("quoted", "Cotizada"),
         ("converted", "Convertida"), ("cancelled", "Cancelada")],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    service_order_id = fields.Many2one("sale.order", readonly=True, copy=False)

    _planned_dates_check = models.Constraint(
        "CHECK(planned_start IS NULL OR planned_end IS NULL OR planned_end >= planned_start)",
        "La fecha final planificada no puede ser anterior a la inicial.",
    )
    _email_message_unique = models.UniqueIndex(
        "(email_message_id) WHERE email_message_id IS NOT NULL",
    )

    @api.depends("message_ids.attachment_ids")
    def _compute_email_attachments(self):
        for request_record in self:
            attachments = request_record.message_ids.attachment_ids.filtered(
                lambda attachment: attachment.res_model == request_record._name
                                   and attachment.res_id == request_record.id
            )
            request_record.email_attachment_ids = attachments
            request_record.email_attachment_count = len(attachments)

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = self.env["ir.sequence"].next_by_code("tms.service.request") or "/"
            partner = self.env["res.partner"].browse(values.get("partner_id")).exists()
            if partner and not values.get("account_manager_id"):
                values["account_manager_id"] = (
                        partner.user_id or partner.commercial_partner_id.user_id
                ).id
        return super().create(vals_list)

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        """Crea una solicitud recibida conservando el correo y sus adjuntos en el chatter."""
        message_id = msg_dict.get("message_id")
        if message_id:
            existing = self.search([("email_message_id", "=", message_id)], limit=1)
            if existing:
                return existing
        custom_values = dict(custom_values or {})
        sender_addresses = email_split(msg_dict.get("email_from") or "")
        sender_email = sender_addresses[0].lower() if sender_addresses else False
        partner = self.env["res.partner"]
        if sender_email:
            partner = partner.search([
                "|",
                ("email_normalized", "=", sender_email),
                ("child_ids.email_normalized", "=", sender_email),
            ], limit=1)
        custom_values.update({
            "partner_id": partner.id or self.env.company.partner_id.id,
            "contact_id": partner.id or False,
            "account_manager_id": (
                    partner.user_id or partner.commercial_partner_id.user_id
            ).id if partner else False,
            "source": "email",
            "state": "received",
            "email_from": msg_dict.get("email_from"),
            "email_subject": msg_dict.get("subject") or _("Solicitud de servicio sin asunto"),
            "email_message_id": message_id,
            "received_at": fields.Datetime.now(),
        })
        return super().message_new(msg_dict, custom_values=custom_values)

    def action_register_intake(self):
        """Registra la solicitud recibida y notifica una sola vez al responsable de cuenta."""
        for request_record in self:
            if request_record.state != "received":
                raise UserError(_("Solo puede registrarse una solicitud recibida por correo."))
            if not request_record.partner_id or request_record.partner_id == self.env.company.partner_id:
                raise ValidationError(_("Identifique el cliente o prospecto antes de registrar la solicitud."))
            if not request_record.branch_id:
                raise ValidationError(_("Asigne la sucursal responsable antes de registrar la solicitud."))
            if not request_record.account_manager_id:
                raise ValidationError(_("Asigne el responsable de la cuenta antes de registrar la solicitud."))
            request_record.write({
                "state": "draft",
                "registered_at": fields.Datetime.now(),
                "registered_by_id": self.env.user.id,
            })
            request_record._notify_account_manager()
        return True

    def _notify_account_manager(self):
        for request_record in self.filtered(
                lambda item: item.account_manager_id and not item.account_manager_notified_at
        ):
            summary = _("Nueva solicitud de servicio: %s") % request_record.name
            activity = request_record.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=request_record.account_manager_id.id,
                summary=summary,
                note=_("El cliente %(customer)s envió una solicitud de servicio por %(channel)s.")
                     % {
                         "customer": request_record.partner_id.display_name,
                         "channel": request_record.source,
                     },
            )
            if "registration_activity_id" in request_record._fields:
                request_record.registration_activity_id = activity[:1]
            request_record.message_post(
                body=_("Se notificó al responsable de cuenta %(manager)s.")
                     % {"manager": request_record.account_manager_id.display_name},
                partner_ids=request_record.account_manager_id.partner_id.ids,
            )
            request_record.account_manager_notified_at = fields.Datetime.now()
        return True

    def action_qualify(self):
        for request_record in self:
            if request_record.state != "draft":
                raise UserError(_("Solo una solicitud registrada puede calificarse."))
            missing = [
                label for value, label in (
                    (request_record.operation_type, _("tipo de operación")),
                    (request_record.cargo_mode, _("modalidad de carga")),
                    (request_record.origin_id, _("origen")),
                    (request_record.destination_id, _("destino")),
                    (request_record.planned_start, _("inicio planificado")),
                    (request_record.planned_end, _("fin planificado")),
                ) if not value
            ]
            if missing:
                raise ValidationError(
                    _("Complete los datos operativos antes de calificar: %s") % ", ".join(missing)
                )
            request_record.state = "qualified"

    def action_create_order(self):
        self.ensure_one()
        if self.state not in ("qualified", "quoted"):
            raise UserError(_("La solicitud debe estar calificada o cotizada."))
        order = self.env["sale.order"].create({
            "request_id": self.id,
            "company_id": self.company_id.id,
            "branch_id": self.branch_id.id,
            "partner_id": self.partner_id.id,
            "contact_id": self.contact_id.id,
            "operation_type": self.operation_type,
            "cargo_mode": self.cargo_mode,
            "service_type": self.service_type,
            "origin_id": self.origin_id.id,
            "destination_id": self.destination_id.id,
            "planned_start": self.planned_start,
            "planned_end": self.planned_end,
        })
        self.write({"state": "converted", "service_order_id": order.id})
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "res_id": order.id,
            "view_mode": "form",
            "views": [(self.env.ref("tms_core.view_tms_service_order_form").id, "form")],
        }


class TmsServiceOrder(models.Model):
    _inherit = "sale.order"
    _order = "priority desc, planned_start, id"

    branch_id = fields.Many2one("tms.branch", check_company=True, tracking=True, index=True)
    contact_id = fields.Many2one("res.partner", tracking=True)
    request_id = fields.Many2one("tms.service.request", ondelete="restrict", tracking=True)
    crm_lead_id = fields.Many2one("crm.lead", tracking=True)
    operation_type = fields.Selection(OPERATION_TYPES, tracking=True, index=True)
    cargo_mode = fields.Selection(CARGO_MODES, tracking=True, index=True)
    service_type = fields.Selection(
        [("dedicated", "Dedicado"), ("consolidated", "Consolidado"), ("express", "Express")],
        default="dedicated",
        required=True,
        tracking=True,
    )
    origin_id = fields.Many2one("res.partner", tracking=True)
    destination_id = fields.Many2one("res.partner", tracking=True)
    planned_start = fields.Datetime(tracking=True, index=True)
    planned_end = fields.Datetime(tracking=True)
    actual_start = fields.Datetime(readonly=True, tracking=True)
    actual_end = fields.Datetime(readonly=True, tracking=True)
    priority = fields.Selection(
        [("0", "Normal"), ("1", "Alta"), ("2", "Urgente")], default="0", tracking=True
    )
    service_level_id = fields.Many2one("tms.service.level", check_company=True, tracking=True)
    sale_amount = fields.Monetary(currency_field="currency_id", tracking=True)
    estimated_cost = fields.Monetary(currency_field="currency_id", tracking=True)
    actual_cost = fields.Monetary(currency_field="currency_id", tracking=True)
    expected_margin = fields.Monetary(
        compute="_compute_margins", store=True, currency_field="currency_id"
    )
    actual_margin = fields.Monetary(
        compute="_compute_margins", store=True, currency_field="currency_id"
    )
    expected_margin_percentage = fields.Float(compute="_compute_margins", store=True)
    actual_margin_percentage = fields.Float(compute="_compute_margins", store=True)
    tms_state = fields.Selection(ORDER_STATES, default="draft", required=True, tracking=True, index=True)
    previous_tms_state = fields.Selection(ORDER_STATES, readonly=True, copy=False)
    exception_reason = fields.Text(readonly=True, copy=False)
    active = fields.Boolean(default=True)

    _planned_dates_check = models.Constraint(
        "CHECK(planned_end >= planned_start)",
        "La fecha final planificada no puede ser anterior a la inicial.",
    )
    _amounts_check = models.Constraint(
        "CHECK(sale_amount >= 0 AND estimated_cost >= 0 AND actual_cost >= 0)",
        "Los importes de la orden no pueden ser negativos.",
    )

    @api.depends("sale_amount", "estimated_cost", "actual_cost")
    def _compute_margins(self):
        for order in self:
            order.expected_margin = order.sale_amount - order.estimated_cost
            order.actual_margin = order.sale_amount - order.actual_cost
            order.expected_margin_percentage = (
                order.expected_margin / order.sale_amount * 100 if order.sale_amount else 0
            )
            order.actual_margin_percentage = (
                order.actual_margin / order.sale_amount * 100 if order.sale_amount else 0
            )

    def write(self, values):
        if "tms_state" in values and not self.env.context.get("tms_state_transition"):
            changed = self.filtered(lambda order: order.tms_state != values["tms_state"])
            if changed:
                raise UserError(_("El estado solo puede cambiarse mediante una acción del flujo TMS."))
        return super().write(values)

    def unlink(self):
        if any(order.tms_state not in ("draft", "cancelled") for order in self):
            raise UserError(_("Archive órdenes operativas; no las elimine."))
        return super().unlink()

    def _transition(self, allowed_states, target_state, message):
        for order in self:
            if order.tms_state not in allowed_states:
                raise UserError(
                    _(
                        "La orden %(order)s no puede pasar de %(source)s a %(target)s."
                    )
                    % {
                        "order": order.name,
                        "source": order.tms_state,
                        "target": target_state,
                    }
                )
            order.with_context(tms_state_transition=True).write({
                "tms_state": target_state,
                "previous_tms_state": order.tms_state,
                "exception_reason": False,
            })
            order.message_post(body=message)
        return True

    def action_quote(self):
        self._check_tms_operation_fields()
        return self._transition(("draft",), "quoted", _("Orden cotizada."))

    def action_confirm(self):
        historical = self.filtered("branch_id")
        if historical:
            historical._confirm_tms_service()
        commercial = self - historical
        return super(TmsServiceOrder, commercial).action_confirm() if commercial else True

    def _check_tms_operation_fields(self):
        fields_to_check = (
            "branch_id", "operation_type", "cargo_mode", "origin_id",
            "destination_id", "planned_start", "planned_end",
        )
        labels = self.fields_get(fields_to_check, ["string"])
        for order in self:
            missing = [labels[name]["string"] for name in fields_to_check if not order[name]]
            if missing:
                raise ValidationError(
                    _("Complete los datos operativos antes de continuar: %s") % ", ".join(missing)
                )

    def _confirm_tms_service(self):
        self._check_tms_operation_fields()
        for order in self:
            if order.sale_amount <= 0:
                raise ValidationError(_("La orden requiere un valor de venta antes de confirmarse."))
        return self._transition(("quoted",), "confirmed", _("Orden confirmada."))

    def action_plan(self):
        return self._transition(("confirmed",), "to_plan", _("Orden enviada a planificación."))

    def action_start_tender(self):
        return self._transition(("to_plan",), "tendering", _("Licitación iniciada."))

    def action_assign(self):
        return self._transition(("to_plan", "tendering"), "assigned", _("Recursos asignados."))

    def action_dispatch(self):
        return self._transition(("assigned",), "dispatched", _("Orden despachada."))

    def action_start_transit(self):
        result = self._transition(("dispatched",), "in_transit", _("Ejecución iniciada."))
        self.filtered(lambda order: not order.actual_start).with_context(tms_state_transition=True).write({
            "actual_start": fields.Datetime.now()
        })
        return result

    def action_deliver(self):
        return self._transition(("in_transit",), "delivered", _("Entrega registrada."))

    def action_request_pod(self):
        return self._transition(("delivered",), "pod_pending", _("POD solicitado."))

    def action_complete(self):
        return self._transition(("pod_pending",), "completed", _("Servicio completado."))

    def _ensure_service_order_sale_line(self):
        # Extension point for tms_pricing. See tms_pricing extension.
        return True

    def action_invoice(self):
        for order in self:
            if order.tms_state != "completed":
                raise UserError(_("La orden debe estar en estado completado para facturar."))
            sale_order = order.with_company(order.company_id)
            order._ensure_service_order_sale_line()
            if sale_order.state == "cancel":
                raise UserError(_("No se puede facturar con una orden de venta cancelada."))
            if sale_order.state in ("draft", "sent") and sale_order.order_line:
                super(TmsServiceOrder, sale_order).action_confirm()
            if sale_order.invoice_status == "no":
                raise UserError(_("La orden de venta no tiene líneas facturables para generar factura."))
            if sale_order.invoice_status == "to invoice":
                try:
                    invoices = sale_order._create_invoices(final=True)
                except UserError as exc:
                    raise UserError(
                        _("No se pudo crear la factura desde la venta. Corrija la orden de venta antes de continuar: %s")
                        % exc
                    )
                if not invoices and not sale_order.invoice_ids:
                    raise UserError(_("No se pudo generar factura en la orden de venta asociada."))
            elif sale_order.invoice_status == "upselling":
                sale_order._create_invoices(final=True)
        return self._transition(("completed",), "invoiced", _("Facturación validada."))

    def action_settle(self):
        return self._transition(("invoiced",), "settled", _("Liquidación validada."))

    def action_close(self):
        result = self._transition(("settled",), "closed", _("Orden cerrada."))
        self.with_context(tms_state_transition=True).write({"actual_end": fields.Datetime.now()})
        return result

    def action_cancel(self):
        historical = self.filtered("branch_id")
        if historical:
            historical._transition(
                ("draft", "quoted", "confirmed", "to_plan", "tendering", "assigned"),
                "cancelled",
                _("Orden cancelada."),
            )
        commercial = self - historical
        return super(TmsServiceOrder, commercial).action_cancel() if commercial else True

    def action_hold(self, reason=None):
        return self._set_exception("on_hold", reason or _("Orden puesta en espera."))

    def action_incident(self, reason=None):
        return self._set_exception("incident", reason or _("Orden marcada con incidente."))

    def action_reject(self, reason=None):
        return self._set_exception("rejected", reason or _("Orden rechazada."))

    def _set_exception(self, target_state, reason):
        for order in self:
            if order.tms_state in ("closed", "cancelled"):
                raise UserError(_("No se puede excepcionar una orden cerrada o cancelada."))
            order.with_context(tms_state_transition=True).write({
                "previous_tms_state": order.tms_state,
                "tms_state": target_state,
                "exception_reason": reason,
            })
            order.message_post(body=reason)
        return True

    def action_resume(self):
        for order in self:
            if order.tms_state not in ("on_hold", "incident") or not order.previous_tms_state:
                raise UserError(_("La orden no tiene un estado operativo al cual retornar."))
            target = order.previous_tms_state
            order.with_context(tms_state_transition=True).write({
                "tms_state": target,
                "exception_reason": False,
            })
            order.message_post(body=_("Excepción resuelta; se retoma el estado %s.") % target)
        return True
