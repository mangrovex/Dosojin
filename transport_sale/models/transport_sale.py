from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_transport_service = fields.Boolean(string="Creates Transport Order")


class SaleOrder(models.Model):
    _inherit = "sale.order"

    transport_order_count = fields.Integer(compute="_compute_transport_order_count")

    @api.depends("order_line.transport_order_ids")
    def _compute_transport_order_count(self):
        for order in self:
            order.transport_order_count = len(order.order_line.mapped("transport_order_ids"))

    def _action_confirm(self):
        result = super()._action_confirm()
        commercial = self.filtered(lambda order: not getattr(order, "branch_id", False))
        commercial._create_transport_orders_from_lines()
        return result

    def _create_transport_orders_from_lines(self):
        for sale in self:
            transport_lines = sale.order_line.filtered(
                lambda line: not line.display_type and line.product_id.type == "service" and (
                    line.product_template_id.is_transport_service
                    or line.transport_origin_location_id
                    or line.transport_destination_location_id
                )
            )
            transport_lines._create_missing_transport_orders()

    def action_view_transport_orders(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Transport Orders"), "res_model": "transport.order", "view_mode": "list,form", "domain": [("id", "in", self.order_line.mapped("transport_order_ids").ids)]}


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    transport_order_id = fields.Many2one("transport.order", check_company=True, ondelete="restrict", index=True, copy=False)
    transport_order_ids = fields.One2many(
        "transport.order", "sale_line_id", string="Transport Orders", copy=False,
    )
    transport_service_order_line_ids = fields.One2many(
        "transport.order.service", "sale_line_id", string="Transport service order lines", copy=False,
    )
    transport_origin_location_id = fields.Many2one("transport.location", string="Transport Origin", check_company=True)
    transport_destination_location_id = fields.Many2one("transport.location", string="Transport Destination", check_company=True)
    # Compatibility with quotations created by the former partner-based UI.
    transport_origin_id = fields.Many2one("res.partner", string="Legacy transport origin contact", check_company=True)
    transport_destination_id = fields.Many2one("res.partner", string="Legacy transport destination contact", check_company=True)
    transport_operation_kind = fields.Selection(selection=lambda self: self.env["transport.order"]._fields["operation_kind"].selection, default="local")
    transport_execution_mode = fields.Selection([("own", "Own Fleet"), ("subcontracted", "Subcontracted")], default="own")
    transport_carrier_id = fields.Many2one("res.partner", string="Carrier", check_company=True)
    transport_planned_start = fields.Datetime(string="Planned Start")

    @api.depends(
        "product_template_id.is_transport_service",
        "transport_order_ids.state",
        "transport_order_ids.sale_line_quantity",
        "transport_service_order_line_ids.order_id.state",
        "transport_service_order_line_ids.quantity",
    )
    def _compute_qty_delivered(self):
        """Use the current operational state as the delivery source for TMS services.

        This deliberately does not use the delivery guide picking: the picking proves
        movement of goods, while a completed TMS order proves the commercial service.
        Recomputing from the orders keeps corrections, cancellations and retries
        idempotent.
        """
        transport_lines = self.filtered(
            lambda line: line.product_template_id.is_transport_service and not line.display_type
        )
        other_lines = self - transport_lines
        if other_lines:
            super(SaleOrderLine, other_lines)._compute_qty_delivered()
        for line in transport_lines:
            delivered_services = line.transport_service_order_line_ids.filtered(
                lambda service: service.order_id.state in ("delivered", "completed")
            )
            if delivered_services:
                line.qty_delivered = sum(delivered_services.mapped("quantity"))
            else:
                delivered_orders = line.transport_order_ids.filtered(
                    lambda order: order.state in ("delivered", "completed")
                )
                line.qty_delivered = sum(delivered_orders.mapped("sale_line_quantity"))

    def _create_missing_transport_orders(self):
        """Create operational orders with every service of the same quotation.

        The former implementation created one order per sale line, forcing the
        coordinator to re-enter complementary services and splitting a single
        customer request.  Lines sharing a route form one operational request;
        un-routed complementary lines join it when the quotation has one route.
        """
        TransportOrder = self.env["transport.order"]
        lines = self.filtered(lambda line: not line.transport_service_order_line_ids)
        if not lines:
            return
        routed_lines = lines.filtered(
            lambda line: line._get_transport_location("origin") and line._get_transport_location("destination")
        )
        if not routed_lines:
            raise ValidationError(_("Set an origin and destination on at least one transport service line before confirming the quotation."))
        route_keys = {
            (line._get_transport_location("origin").id, line._get_transport_location("destination").id,
             line.transport_operation_kind, line.transport_execution_mode, line.transport_carrier_id.id,
             line.transport_planned_start or line.order_id.commitment_date)
            for line in routed_lines
        }
        if len(route_keys) > 1 and (lines - routed_lines):
            raise ValidationError(_("Give each complementary transport service a route when this quotation contains more than one route."))
        grouped = {}
        default_key = next(iter(route_keys))
        for line in lines:
            origin = line._get_transport_location("origin")
            destination = line._get_transport_location("destination")
            key = (
                origin.id, destination.id, line.transport_operation_kind, line.transport_execution_mode,
                line.transport_carrier_id.id, line.transport_planned_start or line.order_id.commitment_date,
            ) if origin and destination else default_key
            grouped.setdefault(key, self.env["sale.order.line"])
            grouped[key] |= line
        for key, group_lines in grouped.items():
            origin_id, destination_id, operation_kind, execution_mode, carrier_id, planned_start = key
            primary = group_lines[:1]
            max_units = max(group_lines.mapped("product_uom_qty"))
            unit_count = round(max_units)
            if unit_count < 1 or not primary.product_uom_id.is_zero(max_units - unit_count):
                raise ValidationError(_("Transport services managed by TMS require a whole number of operational units."))
            for sequence in range(1, unit_count + 1):
                service_values = []
                for line in group_lines:
                    service_values.append((0, 0, {
                        "sale_line_id": line.id, "product_id": line.product_id.id,
                        "description": line.name, "quantity": line.product_uom_qty / unit_count,
                        "product_uom_id": line.product_uom_id.id, "price_unit": line.price_unit,
                        "tax_ids": [(6, 0, line.tax_ids.ids)],
                    }))
                order = TransportOrder.sudo().create({
                    "company_id": primary.company_id.id, "customer_id": primary.order_id.partner_id.id,
                    "contact_id": primary.order_id.partner_shipping_id.id, "customer_reference": primary.order_id.client_order_ref,
                    "external_reference": "%s / %s" % (primary.order_id.name, sequence),
                    "operation_kind": operation_kind, "operation_origin": "quotation", "execution_mode": execution_mode,
                    "carrier_id": carrier_id, "planned_start": planned_start or fields.Datetime.now(),
                    "sale_line_id": primary.id, "sale_line_quantity": primary.product_uom_qty / unit_count,
                    "origin_location_id": origin_id, "destination_location_id": destination_id,
                    "service_line_ids": service_values,
                })
                for line in group_lines.filtered(lambda sale_line: not sale_line.transport_order_id):
                    line.transport_order_id = order

    def _get_transport_location(self, endpoint):
        self.ensure_one()
        location = getattr(self, "transport_%s_location_id" % endpoint)
        if location:
            return location
        partner = getattr(self, "transport_%s_id" % endpoint)
        if not partner:
            return self.env["transport.location"].browse()
        location = self.env["transport.location"].sudo()._get_or_create_from_partner(partner, self.company_id)
        self.write({"transport_%s_location_id" % endpoint: location.id})
        return location

    def action_view_transport_orders(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Transport Orders"),
            "res_model": "transport.order",
            "view_mode": "list,form",
            "domain": [("sale_line_id", "=", self.id)],
        }

    def _prepare_invoice_line(self, **optional_values):
        values = super()._prepare_invoice_line(**optional_values)
        linked_orders = self.transport_service_order_line_ids.mapped("order_id") or self.transport_order_ids or self.transport_order_id
        if linked_orders:
            # Invoice lines are standard Sales lines and can represent several
            # delivered operational units.  Keep every unit linked so the finance
            # dashboard can allocate revenue without duplicating invoices.
            delivered_orders = linked_orders.filtered(
                lambda order: order.state in ("delivered", "completed")
            )
            already_invoiced = self.invoice_lines.mapped("transport_order_ids") | self.invoice_lines.mapped("transport_order_id")
            orders_to_invoice = delivered_orders - already_invoiced
            if orders_to_invoice:
                values["transport_order_id"] = orders_to_invoice[0].id
                values["transport_order_ids"] = [(6, 0, orders_to_invoice.ids)]
        return values


class TransportOrder(models.Model):
    _inherit = "transport.order"

    sale_line_id = fields.Many2one(
        "sale.order.line", string="Sales Order Line", check_company=True,
        ondelete="restrict", index=True, copy=False,
    )
    sale_line_quantity = fields.Float(
        string="Commercial Delivered Quantity", default=1.0, required=True,
        help="Quantity of this sales line delivered when this transport order is delivered.",
    )
    sale_order_id = fields.Many2one(related="sale_line_id.order_id", string="Sales Order", readonly=True)

    @api.constrains("sale_line_quantity")
    def _check_sale_line_quantity(self):
        for order in self:
            if order.sale_line_id and order.sale_line_quantity <= 0:
                raise ValidationError(_("The commercial delivered quantity must be greater than zero."))


class TransportOrderService(models.Model):
    _inherit = "transport.order.service"

    sale_line_id = fields.Many2one(
        "sale.order.line", string="Sale Order Line", check_company=True, ondelete="restrict", readonly=True,
    )
