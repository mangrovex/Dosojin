from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TmsServiceOrderCompliance(models.Model):
    _inherit = "sale.order"

    dangerous_goods = fields.Boolean(string="Mercancía peligrosa", tracking=True)
    un_number = fields.Char(string="Número ONU", tracking=True)
    hazard_class = fields.Char(string="Clase de riesgo", tracking=True)
    packing_group = fields.Selection(
        [("I", "I - Peligro alto"), ("II", "II - Peligro medio"), ("III", "III - Peligro bajo")],
        string="Grupo de embalaje", tracking=True,
    )
    emergency_instructions = fields.Text(string="Instrucciones de emergencia")
    temperature_controlled = fields.Boolean(string="Cadena de frío", tracking=True)
    minimum_temperature = fields.Float(string="Temperatura mínima °C", tracking=True)
    maximum_temperature = fields.Float(string="Temperatura máxima °C", tracking=True)
    customs_reference = fields.Char(string="Referencia aduanera", tracking=True, index=True)
    seal_number = fields.Char(string="Número de sello", tracking=True)
    compliance_document_ids = fields.Many2many(
        "ir.attachment", "tms_order_compliance_attachment_rel",
        "service_order_id", "attachment_id", string="Documentos de cumplimiento",
    )
    temperature_log_ids = fields.One2many(
        "tms.temperature.log", "service_order_id", string="Registros de temperatura"
    )
    temperature_excursion_count = fields.Integer(
        compute="_compute_temperature_excursions", store=True
    )

    @api.depends("temperature_log_ids.is_excursion")
    def _compute_temperature_excursions(self):
        for order in self:
            order.temperature_excursion_count = len(order.temperature_log_ids.filtered("is_excursion"))

    @api.constrains("temperature_controlled", "minimum_temperature", "maximum_temperature")
    def _check_temperature_range(self):
        for order in self:
            if order.temperature_controlled and order.minimum_temperature >= order.maximum_temperature:
                raise ValidationError(_("La temperatura mínima debe ser menor que la máxima."))

    def check_transport_compliance(self):
        for order in self:
            if order.dangerous_goods and not (
                    order.un_number and order.hazard_class and order.emergency_instructions
            ):
                raise ValidationError(_(
                    "La orden %s requiere número ONU, clase de riesgo e instrucciones de emergencia."
                ) % order.display_name)
            if (order.dangerous_goods or order.temperature_controlled) and not order.compliance_document_ids:
                raise ValidationError(_(
                    "La orden %s requiere documentos de cumplimiento antes del despacho."
                ) % order.display_name)
        return True


class TmsTripCompliance(models.Model):
    _inherit = "tms.trip"

    def _check_resources(self):
        result = super()._check_resources()
        self.service_order_ids.check_transport_compliance()
        return result


class TmsTemperatureLog(models.Model):
    _name = "tms.temperature.log"
    _description = "Registro de temperatura TMS"
    _order = "recorded_at desc, id desc"

    service_order_id = fields.Many2one(
        "sale.order", required=True, ondelete="cascade", index=True
    )
    trip_id = fields.Many2one("tms.trip", ondelete="cascade", index=True)
    recorded_at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    temperature = fields.Float(required=True)
    source = fields.Selection(
        [("sensor", "Sensor"), ("driver", "Conductor"), ("api", "API"), ("manual", "Manual")],
        default="manual", required=True,
    )
    device_reference = fields.Char(index=True)
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    attachment_id = fields.Many2one("ir.attachment", string="Evidencia")
    is_excursion = fields.Boolean(compute="_compute_excursion", store=True, index=True)
    company_id = fields.Many2one(related="service_order_id.company_id", store=True, index=True)

    @api.depends(
        "temperature", "service_order_id.minimum_temperature",
        "service_order_id.maximum_temperature", "service_order_id.temperature_controlled",
    )
    def _compute_excursion(self):
        for log in self:
            order = log.service_order_id
            log.is_excursion = bool(
                order.temperature_controlled
                and (log.temperature < order.minimum_temperature or log.temperature > order.maximum_temperature)
            )

    @api.model_create_multi
    def create(self, vals_list):
        logs = super().create(vals_list)
        for company, excursions in logs.filtered(lambda log: log.is_excursion and log.trip_id).grouped("company_id").items():
            incident_type = self.env["tms.incident.type"].search(
                [("code", "=", "TEMP_EXCURSION"), ("company_id", "in", [False, company.id])],
                order="company_id", limit=1,
            )
            if not incident_type:
                continue
            for log in excursions:
                self.env["tms.incident"].create({
                    "name": _("Excursión de temperatura"),
                    "trip_id": log.trip_id.id,
                    "service_order_id": log.service_order_id.id,
                    "incident_type_id": incident_type.id,
                    "latitude": log.latitude,
                    "longitude": log.longitude,
                    "description": _("Temperatura registrada: %s °C") % log.temperature,
                    "attachment_ids": [(4, log.attachment_id.id)] if log.attachment_id else [],
                })
        return logs
