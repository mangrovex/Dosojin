from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TmsPod(models.Model):
    _inherit = "tms.pod"

    checklist_ids = fields.One2many("tms.document.checklist", "pod_id")

    def _check_provider_evidence(self):
        for pod in self:
            if pod.checklist_ids.filtered(lambda item: item.required and not item.completed):
                raise ValidationError(_("Existen elementos obligatorios del checklist sin completar."))
            if pod.delivery_result == "complete" and not pod.signature_attachment_id:
                raise ValidationError(_("La entrega completa requiere firma."))
            if pod.delivery_result != "complete" and not pod.exception_approved:
                raise ValidationError(_("La entrega parcial o rechazada requiere aprobación de excepción."))

    @api.constrains("state", "delivery_result", "signature_attachment_id", "exception_approved", "checklist_ids")
    def _check_validated_evidence(self):
        self.filtered(lambda pod: pod.service_order_id and pod.state == "validated")._check_provider_evidence()

    def action_validate(self):
        for pod in self:
            if not pod.service_order_id:
                raise ValidationError(_("Only provider proof uses this validation action."))
            pod._check_provider_evidence()
            pod.state = "validated"
            order = pod.service_order_id
            if order.tms_state == "delivered":
                order.action_request_pod()
            if order.tms_state == "pod_pending":
                order.action_complete()


class TmsTrip(models.Model):
    _inherit = "tms.trip"

    def _validated_provider_pods(self):
        self.ensure_one()
        return self.env["tms.pod"].search([
            ("trip_id", "=", self.id), ("state", "=", "validated"),
        ])

    def action_complete(self):
        for trip in self.filtered("is_legacy_trip"):
            proofs = trip._validated_provider_pods()
            if trip.service_order_ids - proofs.service_order_id:
                raise ValidationError(_("El viaje requiere un POD validado por cada orden de servicio."))
            proofs._check_provider_evidence()
        return super().action_complete()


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
