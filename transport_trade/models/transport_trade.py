from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TransportContainerType(models.Model):
    _name = "tms.container.type"
    _table = "transport_container_type"
    _description = "Transport Container Type"
    _order = "sequence, name"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)", "The container type code must be unique per company."
    )


class TransportTradeOperation(models.Model):
    _name = "tms.trade.operation"
    _table = "transport_trade_operation"
    _description = "Transport Trade Operation"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "planned_date desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True, copy=False, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    operation_kind = fields.Selection(
        [("import", "Import"), ("export", "Export")], required=True, tracking=True, index=True
    )
    customer_id = fields.Many2one("res.partner", required=True, check_company=True, tracking=True)
    terminal_location_id = fields.Many2one(
        "tms.location", string="Terminal / Port", check_company=True, tracking=True
    )
    terminal_partner_id = fields.Many2one(
        "res.partner", string="Legacy terminal contact", check_company=True, tracking=True
    )
    planned_date = fields.Date(tracking=True)
    booking_reference = fields.Char(tracking=True)
    customs_reference = fields.Char(
        string="Customs Reference", tracking=True,
        help="External customs reference, such as DAI or DAE. It does not replace customs processing.",
    )
    master_transport_reference = fields.Char(string="Master transport reference")
    house_transport_reference = fields.Char(string="House transport reference")
    container_ids = fields.One2many("tms.container", "trade_operation_id", string="Containers")
    order_ids = fields.One2many("tms.order", "trade_operation_id", string="Transport Orders")
    active = fields.Boolean(default=True)

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if not values.get("terminal_location_id") and values.get("terminal_partner_id"):
                company = self.env["res.company"].browse(values.get("company_id")) or self.env.company
                values["terminal_location_id"] = self.env["tms.location"]._get_or_create_from_partner(
                    self.env["res.partner"].browse(values["terminal_partner_id"]), company
                ).id
            if values.get("terminal_location_id") and not values.get("terminal_partner_id"):
                values["terminal_partner_id"] = self.env["tms.location"].browse(values["terminal_location_id"]).partner_id.id
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        if vals.get("terminal_location_id") and "terminal_partner_id" not in vals:
            vals["terminal_partner_id"] = self.env["tms.location"].browse(vals["terminal_location_id"]).partner_id.id
        elif vals.get("terminal_partner_id") and "terminal_location_id" not in vals:
            vals["terminal_location_id"] = self.env["tms.location"]._get_or_create_from_partner(
                self.env["res.partner"].browse(vals["terminal_partner_id"]), self[:1].company_id
            ).id
        return super().write(vals)

    def action_prepare_transport_order(self):
        """Open one prefilled draft order without inventing the missing endpoint."""
        self.ensure_one()
        defaults = {
            "default_company_id": self.company_id.id,
            "default_customer_id": self.customer_id.id,
            "default_operation_kind": self.operation_kind,
            "default_operation_origin": "routing_order",
            "default_trade_operation_id": self.id,
            "default_external_reference": self.name,
        }
        if self.operation_kind == "import":
            defaults["default_origin_location_id"] = self.terminal_location_id.id
        else:
            defaults["default_destination_location_id"] = self.terminal_location_id.id
        return {
            "type": "ir.actions.act_window", "name": _("Transport Order"),
            "res_model": "tms.order", "view_mode": "form", "target": "current",
            "context": defaults,
        }

    @api.constrains("order_ids", "operation_kind")
    def _check_order_operation_kind(self):
        for operation in self:
            invalid = operation.order_ids.filtered(
                lambda order: order.operation_kind != operation.operation_kind
            )
            if invalid:
                raise ValidationError(_("A trade operation can only link orders of the same operation type."))


class TransportContainer(models.Model):
    _name = "tms.container"
    _table = "transport_container"
    _description = "Transport Container"
    _order = "number"
    _check_company_auto = True

    number = fields.Char(required=True, index=True)
    company_id = fields.Many2one(related="trade_operation_id.company_id", store=True, index=True)
    trade_operation_id = fields.Many2one(
        "tms.trade.operation", required=True, ondelete="cascade", check_company=True, index=True
    )
    container_type_id = fields.Many2one("tms.container.type", check_company=True)
    seal_number = fields.Char()
    shipping_line = fields.Char()
    notes = fields.Text()

    _number_operation_unique = models.Constraint(
        "UNIQUE(number, trade_operation_id)", "The container number must be unique within the trade operation."
    )


class TransportOrder(models.Model):
    _inherit = "tms.order"

    trade_operation_id = fields.Many2one(
        "tms.trade.operation", string="Trade Operation", check_company=True, tracking=True, index=True
    )
    trade_booking_reference = fields.Char(related="trade_operation_id.booking_reference", readonly=True)
    trade_customs_reference = fields.Char(related="trade_operation_id.customs_reference", readonly=True)
    trade_terminal_location_id = fields.Many2one(related="trade_operation_id.terminal_location_id", readonly=True)
    trade_container_ids = fields.Many2many("tms.container", compute="_compute_trade_containers", string="Container details")
    trade_container_numbers = fields.Char(compute="_compute_trade_containers", string="Containers")

    @api.depends("trade_operation_id.container_ids.number")
    def _compute_trade_containers(self):
        for order in self:
            containers = order.trade_operation_id.container_ids
            order.trade_container_ids = containers
            order.trade_container_numbers = ", ".join(containers.mapped("number"))

    @api.constrains("trade_operation_id", "operation_kind")
    def _check_trade_operation_kind(self):
        for order in self.filtered("trade_operation_id"):
            if order.operation_kind != order.trade_operation_id.operation_kind:
                raise ValidationError(_("The trade operation must have the same import or export type as the order."))


class TransportTrip(models.Model):
    _inherit = "tms.trip"

    dispatch_container_numbers = fields.Char(related="primary_order_id.trade_container_numbers", readonly=True)
