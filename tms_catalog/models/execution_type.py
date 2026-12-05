from odoo import fields, models


class TmsEventType(models.Model):
    _name = "tms.event.type"
    _description = "TMS Event Type"
    _order = "sequence, name"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, index=True)
    stop_effect = fields.Selection(
        [("none", "None"), ("arrival", "Arrival"), ("departure", "Departure")],
        default="none", required=True,
    )
    closes_delivery = fields.Boolean()
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE NULLS NOT DISTINCT (code, company_id)",
        "The event type code must be unique per company or shared catalog.",
    )


class TmsIncidentType(models.Model):
    _name = "tms.incident.type"
    _description = "TMS Incident Type"
    _order = "sequence, name"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    code = fields.Char(index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, index=True)
    severity = fields.Selection(
        [("low", "Low"), ("medium", "Medium"), ("high", "High"), ("critical", "Critical")],
        default="medium", required=True,
    )
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE (code, company_id)", "The incident type code must be unique per company.",
    )
    _shared_code_unique = models.UniqueIndex(
        "(code) WHERE company_id IS NULL", "The shared incident type code must be unique.",
    )
