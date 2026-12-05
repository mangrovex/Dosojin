from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TransportOrderService(models.Model):
    """Commercial services requested in an operational transport order.

    This is deliberately a small operational snapshot of an existing Odoo
    product.  It does not create a second service catalogue: product, unit and
    price defaults always come from ``product.product``.  Finance and Sales
    add taxes, invoicing and source-sale links without making them mandatory.
    """

    _name = "tms.order.service"
    _table = "transport_order_service"
    _description = "Transport Order Service"
    _order = "order_id, sequence, id"
    _check_company_auto = True

    order_id = fields.Many2one(
        "tms.order", required=True, ondelete="cascade", check_company=True, index=True,
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    sequence = fields.Integer(string="Secuencia", default=10)
    product_id = fields.Many2one(
        "product.product", string="Producto/Servicio", required=True, check_company=True,
        domain="[('type', '=', 'service'), '|', ('categ_id.transport_operation_scope', '=', 'all'), ('categ_id.transport_operation_scope', '=', parent.operation_kind)]",
    )
    description = fields.Text(string="Descripción", required=True)
    quantity = fields.Float(string="Cantidad", required=True, default=1.0)
    product_uom_id = fields.Many2one("uom.uom", string="Unidad de medida", required=True)
    currency_id = fields.Many2one(related="order_id.company_id.currency_id", readonly=True)
    price_unit = fields.Monetary(string="Precio unitario", required=True, default=0.0, currency_field="currency_id")
    price_subtotal = fields.Monetary(
        compute="_compute_price_subtotal", store=True, currency_field="currency_id", string="Subtotal",
    )

    _quantity_check = models.Constraint(
        "CHECK(quantity > 0)", "The service quantity must be greater than zero."
    )

    @api.depends("quantity", "price_unit")
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.quantity * line.price_unit

    @api.onchange("product_id")
    def _onchange_product_id(self):
        for line in self:
            if line.product_id:
                description_getter = getattr(line.product_id, "get_product_multiline_description_sale", None)
                line.description = description_getter() if description_getter else line.product_id.display_name
                line.product_uom_id = line.product_id.uom_id
                line.price_unit = line.product_id.lst_price

    @api.constrains("product_id")
    def _check_service_product(self):
        if self.filtered(lambda line: line.product_id.type != "service"):
            raise ValidationError(_("Only products of type Service can be added to a transport order."))


class ProductCategory(models.Model):
    _inherit = "product.category"

    transport_operation_scope = fields.Selection(
        [
            ("all", "General transport service"),
            ("import", "Import transport service"),
            ("export", "Export transport service"),
        ],
        string="Transport service scope",
        default="all",
        help="Controls in which transport operations services in this existing product category are offered.",
    )


class ProductTemplate(models.Model):
    _inherit = "product.template"

    transport_service_kind = fields.Selection(
        [
            ("ground_transport", "Ground transport"),
            ("ground_transport_generator", "Ground transport with generator included"),
            ("positioning", "Positioning"),
            ("pickup", "Pickup"),
            ("standby", "Stand By"),
            ("chassis_day", "Chassis day"),
            ("generator", "Independent generator"),
            ("stevedoring", "Stevedoring"),
            ("lock", "Lock"),
            ("custody", "Custody"),
            ("appointment", "Appointments / turns"),
        ],
        string="Transport service kind",
        help=(
            "Classifies an existing Odoo service product for transport operations. "
            "Taxes, accounts and companies remain configured on the product and its fiscal settings."
        ),
    )
