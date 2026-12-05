from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TransportTrip(models.Model):
    _inherit = "tms.trip"
    fleet_vehicle_id = fields.Many2one("fleet.vehicle", string="Vehicle", check_company=True, tracking=True)
    driver_employee_id = fields.Many2one("hr.employee", string="Driver", check_company=True, tracking=True)
    own_driver_identification = fields.Char(
        related="driver_employee_id.identification_id", string="Own driver identification", readonly=True,
    )
    fleet_vehicle_plate = fields.Char(
        related="fleet_vehicle_id.license_plate", string="Vehicle plate", readonly=True,
    )

    @api.onchange("execution_mode")
    def _onchange_execution_mode_fleet(self):
        if self.execution_mode == "subcontracted":
            self.fleet_vehicle_id = False
            self.driver_employee_id = False

    def write(self, vals):
        if vals.get("execution_mode") == "subcontracted":
            vals = dict(vals, fleet_vehicle_id=False, driver_employee_id=False)
        return super().write(vals)

    def _check_resource_availability(self):
        for trip in self.filtered(lambda record: record.execution_mode == "own"):
            if not trip.fleet_vehicle_id or not trip.driver_employee_id:
                raise ValidationError(_("An own-fleet trip needs a vehicle and a driver."))
            if not trip.driver_employee_id.identification_id:
                raise ValidationError(_("Set the driver's identification on the employee before assignment."))
            if not trip.fleet_vehicle_id.license_plate:
                raise ValidationError(_("Set the vehicle license plate before assignment."))
            domain = [("id", "!=", trip.id), ("state", "in", ("assigned", "dispatched", "in_transit")), ("planned_start", "<", trip.planned_end or trip.planned_start), ("planned_end", ">", trip.planned_start)]
            conflict = self.search(domain + ["|", ("fleet_vehicle_id", "=", trip.fleet_vehicle_id.id), ("driver_employee_id", "=", trip.driver_employee_id.id)], limit=1)
            if conflict:
                raise ValidationError(_("Vehicle or driver is already assigned to overlapping trip %s.") % conflict.name)

    @api.constrains("execution_mode", "fleet_vehicle_id", "driver_employee_id")
    def _check_execution_resources(self):
        for trip in self:
            if trip.execution_mode == "subcontracted" and (trip.fleet_vehicle_id or trip.driver_employee_id):
                raise ValidationError(_("A subcontracted trip cannot use own-fleet vehicle or driver data."))

    def action_assign(self):
        self.filtered(lambda trip: not trip.is_legacy_trip)._check_resource_availability()
        return super().action_assign()

    def _operational_assignment_values(self):
        self.ensure_one()
        if self.execution_mode == "own":
            return {
                "driver_name": self.driver_employee_id.name,
                "driver_identification": self.driver_employee_id.identification_id,
                "vehicle_plate": self.fleet_vehicle_id.license_plate,
            }
        return super()._operational_assignment_values()
