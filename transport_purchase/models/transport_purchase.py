from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"
    is_transport_cost = fields.Boolean(string="Transport Cost Service")


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"
    transport_order_id = fields.Many2one("transport.order", check_company=True, ondelete="restrict", index=True)

    def _prepare_account_move_line(self, move=False):
        values = super()._prepare_account_move_line(move=move)
        if self.transport_order_id:
            values["transport_order_id"] = self.transport_order_id.id
        return values


class TransportOrder(models.Model):
    _inherit = "transport.order"
    purchase_product_id = fields.Many2one("product.product", string="Carrier Service Product", check_company=True)
    purchase_line_ids = fields.One2many("purchase.order.line", "transport_order_id")
    purchase_order_count = fields.Integer(compute="_compute_purchase_order_count")

    @api.depends("purchase_line_ids.order_id")
    def _compute_purchase_order_count(self):
        for order in self:
            order.purchase_order_count = len(order.purchase_line_ids.mapped("order_id"))

    def action_create_carrier_rfq(self):
        self.ensure_one()
        self._require_group("transport.group_transport_operations", _("Only a Coordinator can create a carrier RFQ."))
        if self.execution_mode != "subcontracted" or not self.carrier_id or not self.purchase_product_id:
            raise UserError(_("A subcontracted order needs a carrier and a carrier service product."))
        if self.state not in ("ready", "planned"):
            raise UserError(_("Create the carrier RFQ before operational execution starts."))
        if self.purchase_line_ids:
            return self.action_view_purchase_orders()
        purchase = self.env["purchase.order"].create({"partner_id": self.carrier_id.id, "company_id": self.company_id.id, "origin": self.name, "order_line": [(0, 0, {"product_id": self.purchase_product_id.id, "name": self.purchase_product_id.display_name, "product_qty": 1, "product_uom_id": self.purchase_product_id.uom_id.id, "price_unit": 0, "transport_order_id": self.id})]})
        return {"type": "ir.actions.act_window", "res_model": "purchase.order", "res_id": purchase.id, "view_mode": "form"}

    def action_view_purchase_orders(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Purchase Orders"), "res_model": "purchase.order", "view_mode": "list,form", "domain": [("order_line.transport_order_id", "=", self.id)]}

    @api.constrains("execution_mode", "purchase_line_ids")
    def _check_subcontracted_purchase_consistency(self):
        for order in self:
            if order.execution_mode == "own" and order.purchase_line_ids:
                raise ValidationError(_("Own-fleet orders cannot keep carrier purchase lines. Change or remove the purchase before switching execution mode."))
