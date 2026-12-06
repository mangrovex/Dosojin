from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsExecutionRecord(models.AbstractModel):
    _name = "tms.execution.record"
    _description = "Shared TMS execution links"
    _check_company_auto = True

    order_id = fields.Many2one("tms.order", ondelete="cascade", check_company=True, index=True)
    trip_id = fields.Many2one("tms.trip", ondelete="set null", check_company=True, index=True)
    service_order_id = fields.Many2one("sale.order", ondelete="restrict", check_company=True, index=True)
    company_id = fields.Many2one("res.company", compute="_compute_company_id", store=True, index=True)

    @api.depends("order_id.company_id", "service_order_id.company_id")
    def _compute_company_id(self):
        for record in self:
            record.company_id = (record.order_id or record.service_order_id).company_id

    _order_flow_check = models.Constraint(
        "CHECK((order_id IS NOT NULL AND service_order_id IS NULL) OR "
        "(order_id IS NULL AND service_order_id IS NOT NULL AND trip_id IS NOT NULL))",
        "Select one transport order or one provider order with its trip.",
    )

    @api.constrains("order_id", "service_order_id", "trip_id")
    def _check_order_trip(self):
        for record in self:
            if bool(record.order_id) == bool(record.service_order_id):
                raise ValidationError(_("Select exactly one transport or provider order."))
            trip = record.trip_id
            if record.order_id:
                if trip and (trip.is_legacy_trip or record.order_id not in trip.order_ids):
                    raise ValidationError(_("The transport order must belong to its trip."))
            elif not trip or not trip.is_legacy_trip or record.service_order_id not in trip.service_order_ids:
                raise ValidationError(_("The provider order must belong to its historical trip."))


class TmsEvent(models.Model):
    _name = "tms.event"
    _description = "Evento de ejecución TMS"
    _inherit = ["tms.execution.record", "mail.thread", "mail.activity.mixin"]
    _order = "actual_datetime desc, id desc"

    event_type_id = fields.Many2one("tms.event.type", required=True, ondelete="restrict", index=True, check_company=True)
    stop_id = fields.Many2one("tms.stop", check_company=True)
    location = fields.Char()
    reference = fields.Char()
    planned_datetime = fields.Datetime()
    actual_datetime = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    source = fields.Selection(
        [("backend", "Backend"), ("mobile", "Móvil"), ("portal", "Portal"), ("gps", "GPS"),
         ("webhook", "Webhook"), ("edi", "EDI"), ("geofence", "Geocerca"),
         ("integration", "Integración"), ("compensation", "Compensación")],
        default="backend",
        required=True,
        index=True,
    )
    user_id = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    device_id = fields.Char(index=True)
    notes = fields.Text()
    attachment_ids = fields.Many2many("ir.attachment", string="Evidencias")
    confirmed = fields.Boolean(default=True, readonly=True, index=True)
    compensates_event_id = fields.Many2one("tms.event", ondelete="restrict")

    @api.constrains("stop_id", "order_id")
    def _check_stop(self):
        for event in self:
            if event.stop_id and event.stop_id.order_id != event.order_id:
                raise ValidationError(_("The event stop must belong to its transport order."))

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        for event in events.filtered(lambda record: record.stop_id and record.event_type_id.stop_effect != "none"):
            field = "actual_arrival" if event.event_type_id.stop_effect == "arrival" else "actual_departure"
            if not event.stop_id[field] or event.actual_datetime < event.stop_id[field]:
                event.stop_id[field] = event.actual_datetime
        return events

    def write(self, values):
        protected = {
            "trip_id", "service_order_id", "order_id", "event_type_id", "actual_datetime",
            "latitude", "longitude", "source", "device_id",
        }
        if protected.intersection(values) and self.filtered(lambda event: event.service_order_id and event.confirmed):
            raise UserError(_("Los eventos confirmados son inmutables; registre un evento compensatorio."))
        return super().write(values)

    def unlink(self):
        if self.filtered(lambda event: event.service_order_id and event.confirmed):
            raise UserError(_("Los eventos confirmados no pueden eliminarse."))
        return super().unlink()

    def action_compensate(self, notes=None):
        self.ensure_one()
        return self.create({
            "trip_id": self.trip_id.id,
            "service_order_id": self.service_order_id.id,
            "order_id": self.order_id.id,
            "event_type_id": self.event_type_id.id,
            "source": "compensation",
            "notes": notes or _("Compensación del evento %s") % self.display_name,
            "compensates_event_id": self.id,
        })


class TmsIncident(models.Model):
    _name = "tms.incident"
    _description = "Incidente TMS"
    _inherit = ["tms.execution.record", "mail.thread", "mail.activity.mixin"]
    _order = "incident_datetime desc, id desc"

    name = fields.Char(default="/", required=True, tracking=True)
    incident_type_id = fields.Many2one("tms.incident.type", required=True, check_company=True)
    incident_datetime = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    state = fields.Selection(
        [("open", "Abierto"), ("investigating", "Investigando"), ("resolved", "Resuelto"),
         ("closed", "Cerrado")],
        default="open",
        tracking=True,
        index=True,
    )
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    description = fields.Text(required=True)
    root_cause = fields.Text()
    corrective_action = fields.Text()
    attachment_ids = fields.Many2many("ir.attachment")

    responsible_id = fields.Many2one("res.users", default=lambda self: self.env.user)
    estimated_cost = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="company_id.currency_id")

    _cost_check = models.Constraint("CHECK(estimated_cost >= 0)", "The estimated cost cannot be negative.")

    def action_resolve(self):
        for incident in self.filtered("service_order_id"):
            if not incident.root_cause or not incident.corrective_action:
                raise ValidationError(_("Registre causa raíz y acción correctiva."))
        self.write({"state": "resolved"})


class TmsPod(models.Model):
    _name = "tms.pod"
    _description = "Prueba de entrega TMS"
    _inherit = ["tms.execution.record", "mail.thread", "mail.activity.mixin"]
    _order = "delivery_datetime desc, id desc"

    name = fields.Char(default="/", required=True, tracking=True)
    receiver_name = fields.Char(required=True, tracking=True)
    receiver_document = fields.Char()
    exception_notes = fields.Text()
    delivery_datetime = fields.Datetime(default=fields.Datetime.now, required=True, index=True, tracking=True)
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    signature_attachment_id = fields.Many2one("ir.attachment", ondelete="restrict")
    photo_attachment_ids = fields.Many2many("ir.attachment", "tms_pod_photo_rel", string="Fotografías")
    attachment_ids = fields.Many2many("ir.attachment", "tms_pod_attachment_rel", string="Archivos")
    observations = fields.Text()
    damage_notes = fields.Text()
    difference_notes = fields.Text()
    delivery_result = fields.Selection(
        [("complete", "Completa"), ("partial", "Parcial"), ("rejected", "Rechazada")],
        required=True,
        default="complete",
        tracking=True,
    )
    state = fields.Selection(
        [("draft", "Borrador"), ("submitted", "Enviado"), ("validated", "Validado"),
         ("rejected", "Rechazado"), ("accepted", "Accepted")],
        default="draft",
        tracking=True,
        index=True,
    )
    exception_approved = fields.Boolean(tracking=True)

    _order_unique = models.Constraint(
        "UNIQUE(service_order_id)",
        "Solo puede existir un POD principal por orden de servicio.",
    )

    @api.constrains("state", "order_id", "service_order_id", "attachment_ids", "receiver_document")
    def _check_delivery_flow(self):
        for pod in self:
            if pod.order_id:
                if not pod.attachment_ids:
                    raise ValidationError(_("The proof of delivery requires evidence."))
                if pod.state not in ("draft", "accepted", "rejected"):
                    raise ValidationError(_("Use the transport proof of delivery states."))
            elif not pod.receiver_document or pod.state == "accepted":
                raise ValidationError(_("Provider proof requires receiver identification and provider delivery states."))
