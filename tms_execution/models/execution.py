from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsEvent(models.Model):
    _name = "tms.event"
    _description = "Evento de ejecución TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "actual_datetime desc, id desc"
    _check_company_auto = True

    trip_id = fields.Many2one("tms.trip", required=True, ondelete="restrict", index=True)
    service_order_id = fields.Many2one("sale.order", required=True, ondelete="restrict", index=True)
    event_type_id = fields.Many2one("tms.event.type", required=True, ondelete="restrict", index=True, check_company=True)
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
    company_id = fields.Many2one(related="trip_id.company_id", store=True, index=True)

    @api.constrains("service_order_id", "trip_id")
    def _check_order_trip(self):
        for event in self:
            if event.service_order_id not in event.trip_id.service_order_ids:
                raise ValidationError(_("La orden no pertenece al viaje del evento."))

    def write(self, values):
        protected = {
            "trip_id", "service_order_id", "event_type_id", "actual_datetime",
            "latitude", "longitude", "source", "device_id",
        }
        if protected.intersection(values) and any(self.mapped("confirmed")):
            raise UserError(_("Los eventos confirmados son inmutables; registre un evento compensatorio."))
        return super().write(values)

    def unlink(self):
        if any(self.mapped("confirmed")):
            raise UserError(_("Los eventos confirmados no pueden eliminarse."))
        return super().unlink()

    def action_compensate(self, notes=None):
        self.ensure_one()
        return self.create({
            "trip_id": self.trip_id.id,
            "service_order_id": self.service_order_id.id,
            "event_type_id": self.event_type_id.id,
            "source": "compensation",
            "notes": notes or _("Compensación del evento %s") % self.display_name,
            "compensates_event_id": self.id,
        })


class TmsIncident(models.Model):
    _name = "tms.incident"
    _description = "Incidente TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "incident_datetime desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    trip_id = fields.Many2one("tms.trip", required=True, ondelete="restrict", index=True)
    service_order_id = fields.Many2one("sale.order", required=True, ondelete="restrict", index=True)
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
    company_id = fields.Many2one(related="trip_id.company_id", store=True, index=True)

    def action_resolve(self):
        for incident in self:
            if not incident.root_cause or not incident.corrective_action:
                raise ValidationError(_("Registre causa raíz y acción correctiva."))
        self.write({"state": "resolved"})


class TmsPod(models.Model):
    _name = "tms.pod"
    _description = "Prueba de entrega TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "delivery_datetime desc, id desc"

    name = fields.Char(required=True, tracking=True)
    trip_id = fields.Many2one("tms.trip", required=True, ondelete="restrict", index=True)
    service_order_id = fields.Many2one("sale.order", required=True, ondelete="restrict", index=True)
    receiver_name = fields.Char(required=True)
    receiver_document = fields.Char(required=True)
    delivery_datetime = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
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
         ("rejected", "Rechazado")],
        default="draft",
        tracking=True,
        index=True,
    )
    exception_approved = fields.Boolean(tracking=True)
    checklist_ids = fields.One2many("tms.document.checklist", "pod_id")
    company_id = fields.Many2one(related="trip_id.company_id", store=True, index=True)

    _order_unique = models.Constraint(
        "UNIQUE(service_order_id)",
        "Solo puede existir un POD principal por orden de servicio.",
    )

    def action_validate(self):
        for pod in self:
            missing = pod.checklist_ids.filtered(lambda item: item.required and not item.completed)
            if missing:
                raise ValidationError(_("Existen elementos obligatorios del checklist sin completar."))
            if pod.delivery_result == "complete" and not pod.signature_attachment_id:
                raise ValidationError(_("La entrega completa requiere firma."))
            if pod.delivery_result != "complete" and not pod.exception_approved:
                raise ValidationError(_("La entrega parcial o rechazada requiere aprobación de excepción."))
            pod.state = "validated"
            order = pod.service_order_id
            if order.tms_state == "delivered":
                order.action_request_pod()
            if order.tms_state == "pod_pending":
                order.action_complete()


class TmsDocumentChecklist(models.Model):
    _name = "tms.document.checklist"
    _description = "Checklist documental TMS"
    _order = "sequence, id"
    _check_company_auto = True

    pod_id = fields.Many2one("tms.pod", required=True, ondelete="cascade", index=True)
    requirement_id = fields.Many2one("tms.document.requirement", required=True, ondelete="restrict", check_company=True)
    sequence = fields.Integer(default=10)
    required = fields.Boolean(default=True)
    completed = fields.Boolean()
    attachment_id = fields.Many2one("ir.attachment")
    notes = fields.Text()
    company_id = fields.Many2one(related="pod_id.company_id", store=True, index=True)
