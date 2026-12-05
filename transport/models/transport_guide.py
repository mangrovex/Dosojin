from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TransportOperationalGuide(models.Model):
    """Internal operational guide; it is deliberately unrelated to SRI EDI."""

    _name = "tms.operational.guide"
    _table = "transport_operational_guide"
    _description = "Operational Transport Guide"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "generated_at desc, id desc"
    _check_company_auto = True

    name = fields.Char(default="New", required=True, readonly=True, copy=False, index=True)
    order_id = fields.Many2one(
        "tms.order", required=True, ondelete="restrict", check_company=True, index=True,
    )
    trip_id = fields.Many2one(
        "tms.trip", required=True, ondelete="restrict", check_company=True, index=True,
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    customer_id = fields.Many2one(related="order_id.customer_id", store=True, readonly=True)
    carrier_id = fields.Many2one(related="trip_id.carrier_id", store=True, readonly=True)
    origin_location_id = fields.Many2one(
        related="order_id.origin_location_id", store=True, readonly=True,
    )
    destination_location_id = fields.Many2one(
        related="order_id.destination_location_id", store=True, readonly=True,
    )
    planned_start = fields.Datetime(related="trip_id.planned_start", store=True, readonly=True)
    planned_end = fields.Datetime(related="trip_id.planned_end", store=True, readonly=True)
    driver_name = fields.Char(required=True, readonly=True)
    driver_identification = fields.Char(required=True, readonly=True)
    vehicle_plate = fields.Char(required=True, readonly=True)
    generated_at = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now)
    generated_by_id = fields.Many2one(
        "res.users", required=True, readonly=True, default=lambda self: self.env.user,
    )
    state = fields.Selection(
        [("generated", "Generated"), ("cancelled", "Cancelled")],
        default="generated", required=True, readonly=True, tracking=True, index=True,
    )

    _order_trip_unique = models.Constraint(
        "UNIQUE(order_id, trip_id)", "An operational guide already exists for this trip and order."
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "New") == "New":
                values["name"] = self.env["ir.sequence"].next_by_code(
                    "tms.operational.guide"
                ) or "New"
        return super().create(vals_list)

    @api.constrains("order_id", "trip_id")
    def _check_trip_order(self):
        for guide in self:
            if guide.order_id not in guide.trip_id.order_ids:
                raise ValidationError(_("The guide order must belong to its trip."))

    def action_print(self):
        return self.env.ref("transport.action_report_operational_guide").report_action(self)

    def action_cancel(self):
        self.write({"state": "cancelled"})
        return True

    def unlink(self):
        raise UserError(_("Cancel the operational guide; do not delete its traceability."))


class TransportTrip(models.Model):
    _inherit = "tms.trip"

    operational_guide_ids = fields.One2many(
        "tms.operational.guide", "trip_id", string="Operational guides",
    )
    operational_guide_count = fields.Integer(compute="_compute_operational_guide_count")

    @api.depends("operational_guide_ids")
    def _compute_operational_guide_count(self):
        for trip in self:
            trip.operational_guide_count = len(trip.operational_guide_ids)

    def _operational_assignment_values(self):
        self.ensure_one()
        if self.execution_mode == "subcontracted":
            return {
                "driver_name": self.external_driver_id.name,
                "driver_identification": self.external_driver_id.vat,
                "vehicle_plate": self.external_vehicle_plate,
            }
        return {"driver_name": False, "driver_identification": False, "vehicle_plate": False}

    def _validate_operational_assignment(self):
        for trip in self:
            values = trip._operational_assignment_values()
            missing = []
            if trip.execution_mode == "subcontracted" and not trip.carrier_id:
                missing.append(_("carrier"))
            if not values.get("driver_name"):
                missing.append(_("driver"))
            if not values.get("driver_identification"):
                missing.append(_("driver identification"))
            if not values.get("vehicle_plate"):
                missing.append(_("vehicle plate"))
            if missing:
                raise ValidationError(_(
                    "Complete the assignment before continuing: %s"
                ) % ", ".join(missing))

    def _ensure_operational_guides(self):
        Guide = self.env["tms.operational.guide"]
        for trip in self:
            identity = trip._operational_assignment_values()
            for order in trip.order_ids:
                existing = Guide.search([
                    ("trip_id", "=", trip.id), ("order_id", "=", order.id),
                ], limit=1)
                if not existing:
                    Guide.create({
                        "order_id": order.id, "trip_id": trip.id,
                        **identity,
                    })
                    order.message_post(body=_("Operational transport guide generated after assignment."))
        return True

    def action_assign(self):
        operational = self.filtered(lambda trip: not trip.is_legacy_trip)
        operational._validate_operational_assignment()
        result = super().action_assign()
        operational._ensure_operational_guides()
        return result

    def action_generate_operational_guide(self):
        for trip in self:
            if trip.state == "draft":
                raise UserError(_("Assign the driver and vehicle before generating the guide."))
        self._validate_operational_assignment()
        self._ensure_operational_guides()
        return self.action_view_operational_guides()

    def action_view_operational_guides(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Operational guides"),
            "res_model": "tms.operational.guide", "view_mode": "list,form",
            "domain": [("trip_id", "=", self.id)],
            "context": {"default_trip_id": self.id},
        }


class TransportOrder(models.Model):
    _inherit = "tms.order"

    operational_guide_ids = fields.One2many(
        "tms.operational.guide", "order_id", string="Operational guides",
    )
    operational_guide_count = fields.Integer(compute="_compute_operational_guide_count")

    @api.depends("operational_guide_ids")
    def _compute_operational_guide_count(self):
        for order in self:
            order.operational_guide_count = len(order.operational_guide_ids)

    def action_view_operational_guides(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Operational guides"),
            "res_model": "tms.operational.guide", "view_mode": "list,form",
            "domain": [("order_id", "=", self.id)],
            "context": {"default_order_id": self.id},
        }
