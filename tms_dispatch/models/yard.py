from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsDock(models.Model):
    _name = "tms.dock"
    _description = "Muelle TMS"
    _order = "facility_id, sequence, name"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    facility_id = fields.Many2one("res.partner", required=True, index=True)
    dock_type = fields.Selection(
        [("inbound", "Recepción"), ("outbound", "Despacho"), ("both", "Mixto")],
        default="both", required=True,
    )
    capacity = fields.Integer(default=1, required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )

    _capacity_positive = models.Constraint(
        "CHECK(capacity > 0)", "La capacidad del muelle debe ser mayor que cero."
    )


class TmsDockAppointment(models.Model):
    _name = "tms.dock.appointment"
    _description = "Cita de muelle TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "scheduled_start, id"

    name = fields.Char(default="/", required=True, readonly=True, copy=False, index=True)
    dock_id = fields.Many2one("tms.dock", required=True, ondelete="restrict", index=True)
    facility_id = fields.Many2one(related="dock_id.facility_id", store=True, index=True)
    trip_id = fields.Many2one("tms.trip", required=True, ondelete="cascade", index=True)
    stop_id = fields.Many2one("tms.trip.stop", ondelete="set null")
    appointment_type = fields.Selection(
        [("pickup", "Retiro"), ("delivery", "Entrega"), ("cross_dock", "Cross-dock")],
        required=True, default="delivery",
    )
    scheduled_start = fields.Datetime(required=True, tracking=True, index=True)
    scheduled_end = fields.Datetime(required=True, tracking=True, index=True)
    actual_start = fields.Datetime(readonly=True, tracking=True)
    actual_end = fields.Datetime(readonly=True, tracking=True)
    state = fields.Selection(
        [("draft", "Borrador"), ("confirmed", "Confirmada"), ("checked_in", "En patio"),
         ("at_dock", "En muelle"), ("completed", "Completada"), ("cancelled", "Cancelada")],
        default="draft", required=True, tracking=True, index=True,
    )
    notes = fields.Text()
    company_id = fields.Many2one(related="dock_id.company_id", store=True, index=True)

    _dates_check = models.Constraint(
        "CHECK(scheduled_end > scheduled_start)",
        "El fin de la cita debe ser posterior al inicio.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = self.env["ir.sequence"].next_by_code("tms.dock.appointment") or "/"
        return super().create(vals_list)

    @api.constrains("dock_id", "scheduled_start", "scheduled_end", "state")
    def _check_dock_capacity(self):
        for appointment in self.filtered(lambda item: item.state not in ("cancelled",)):
            concurrent = self.search_count([
                ("id", "!=", appointment.id), ("dock_id", "=", appointment.dock_id.id),
                ("state", "not in", ("cancelled", "completed")),
                ("scheduled_start", "<", appointment.scheduled_end),
                ("scheduled_end", ">", appointment.scheduled_start),
            ])
            if concurrent >= appointment.dock_id.capacity:
                raise ValidationError(_("La capacidad del muelle está completa para ese horario."))

    def action_confirm(self):
        self._check_dock_capacity()
        self.filtered(lambda item: item.state == "draft").write({"state": "confirmed"})

    def action_check_in(self):
        self.filtered(lambda item: item.state == "confirmed").write({
            "state": "checked_in", "actual_start": fields.Datetime.now()
        })

    def action_assign_dock(self):
        if any(item.state != "checked_in" for item in self):
            raise UserError(_("La unidad debe haber ingresado al patio."))
        self.write({"state": "at_dock"})

    def action_complete(self):
        if any(item.state != "at_dock" for item in self):
            raise UserError(_("La unidad debe encontrarse en el muelle."))
        self.write({"state": "completed", "actual_end": fields.Datetime.now()})


class TmsYardVisit(models.Model):
    _name = "tms.yard.visit"
    _description = "Visita de patio TMS"
    _inherit = ["mail.thread"]
    _order = "check_in desc, id desc"

    appointment_id = fields.Many2one(
        "tms.dock.appointment", required=True, ondelete="cascade", index=True
    )
    trip_id = fields.Many2one(related="appointment_id.trip_id", store=True, index=True)
    facility_id = fields.Many2one(related="appointment_id.facility_id", store=True, index=True)
    vehicle_id = fields.Many2one(related="trip_id.vehicle_id", store=True)
    trailer_id = fields.Many2one(related="trip_id.trailer_id", store=True)
    driver_id = fields.Many2one(related="trip_id.driver_id", store=True)
    yard_location = fields.Char(help="Zona, fila o posición actual dentro del patio.")
    check_in = fields.Datetime(default=fields.Datetime.now, required=True, tracking=True)
    docked_at = fields.Datetime(readonly=True, tracking=True)
    check_out = fields.Datetime(readonly=True, tracking=True)
    dwell_minutes = fields.Integer(compute="_compute_dwell")
    state = fields.Selection(
        [("in_yard", "En patio"), ("at_dock", "En muelle"), ("departed", "Salida")],
        default="in_yard", required=True, tracking=True, index=True,
    )
    company_id = fields.Many2one(related="appointment_id.company_id", store=True, index=True)

    _appointment_unique = models.Constraint(
        "UNIQUE(appointment_id)", "Ya existe una visita para esta cita."
    )

    @api.depends("check_in", "check_out")
    def _compute_dwell(self):
        now = fields.Datetime.now()
        for visit in self:
            end = visit.check_out or now
            visit.dwell_minutes = max(int((end - visit.check_in).total_seconds() / 60), 0) if visit.check_in else 0

    def action_dock(self):
        self.write({"state": "at_dock", "docked_at": fields.Datetime.now()})
        self.appointment_id.action_assign_dock()

    def action_depart(self):
        self.write({"state": "departed", "check_out": fields.Datetime.now()})
        self.appointment_id.action_complete()
