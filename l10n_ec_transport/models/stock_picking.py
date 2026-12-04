from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    transport_order_id = fields.Many2one(
        "transport.order", string="Transport Order", check_company=True, index=True, ondelete="restrict"
    )
    transport_trip_id = fields.Many2one(
        "transport.trip", string="Transport Trip", check_company=True, index=True, ondelete="restrict"
    )

    @api.constrains("transport_order_id", "transport_trip_id")
    def _check_transport_trip_order(self):
        for picking in self.filtered(lambda record: record.transport_order_id and record.transport_trip_id):
            if picking.transport_order_id not in picking.transport_trip_id.order_ids:
                raise ValidationError(_("The linked transport trip must execute the linked transport order."))


class TransportOrder(models.Model):
    _inherit = "transport.order"

    picking_ids = fields.One2many("stock.picking", "transport_order_id", string="Pickings")
    picking_count = fields.Integer(compute="_compute_picking_count")
    # These are real inventory documents linked for historical/reference
    # purposes.  They must never override the TMS delivery-guide indicator.
    stock_delivery_guide_count = fields.Integer(compute="_compute_picking_count")

    @api.depends("picking_ids", "picking_ids.l10n_ec_edi_document_number", "picking_ids.l10n_ec_edi_status")
    def _compute_picking_count(self):
        for order in self:
            order.picking_count = len(order.picking_ids)
            order.stock_delivery_guide_count = len(order.picking_ids.filtered("l10n_ec_is_delivery_guide"))

    def action_view_pickings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Pickings"), "res_model": "stock.picking",
            "view_mode": "list,form", "domain": [("id", "in", self.picking_ids.ids)],
            "context": {"default_transport_order_id": self.id},
        }

    def action_view_stock_delivery_guides(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Delivery Guides"), "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [("id", "in", self.picking_ids.filtered("l10n_ec_is_delivery_guide").ids)],
        }


class TransportTrip(models.Model):
    _inherit = "transport.trip"

    picking_ids = fields.One2many("stock.picking", "transport_trip_id", string="Pickings")
    picking_count = fields.Integer(compute="_compute_picking_count")

    @api.depends("picking_ids")
    def _compute_picking_count(self):
        for trip in self:
            trip.picking_count = len(trip.picking_ids)

    def action_view_pickings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Pickings"), "res_model": "stock.picking",
            "view_mode": "list,form", "domain": [("id", "in", self.picking_ids.ids)],
            "context": {"default_transport_trip_id": self.id},
        }
