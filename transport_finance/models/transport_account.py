from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ResPartner(models.Model):
    _inherit = "res.partner"

    invoice_chassis_with_vat = fields.Boolean(
        string="Invoice chassis with VAT",
        company_dependent=True,
        help=(
            "Commercial instruction captured with the customer. It does not select a tax, "
            "company, account or invoice automatically; those rules remain pending validation."
        ),
    )


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    transport_order_id = fields.Many2one("transport.order", check_company=True, index=True, ondelete="restrict")
    transport_order_ids = fields.Many2many(
        "transport.order", "transport_account_move_line_order_rel", "move_line_id", "transport_order_id",
        string="Transport Orders", check_company=True, copy=False,
        help="Operational units to which this commercial or supplier line is allocated.",
    )


class TransportOrderService(models.Model):
    _inherit = "transport.order.service"

    tax_ids = fields.Many2many(
        "account.tax", string="Impuestos", check_company=True,
        domain=[("type_tax_use", "=", "sale")],
    )
    invoice_line_id = fields.Many2one(
        "account.move.line", string="Invoice line", readonly=True, check_company=True, ondelete="restrict",
    )

    @api.onchange("product_id")
    def _onchange_product_id_finance(self):
        super()._onchange_product_id()
        for line in self:
            if line.product_id:
                line.tax_ids = line.product_id.taxes_id._filter_taxes_by_company(line.company_id)


class TransportOrder(models.Model):
    _inherit = "transport.order"

    currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)
    expected_revenue_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Expected revenue")
    expected_cost_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Expected cost")
    committed_cost_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Committed cost")
    revenue_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Actual invoiced revenue")
    cost_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Actual billed cost")
    expense_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Open incident exposure")
    expected_margin_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Expected margin")
    margin_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id", string="Actual margin")
    revenue_deviation_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id")
    cost_deviation_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id")
    margin_deviation_amount = fields.Monetary(compute="_compute_financial_amounts", currency_field="currency_id")
    margin_percent = fields.Float(compute="_compute_financial_amounts")
    invoice_count = fields.Integer(compute="_compute_financial_amounts")
    charge_ids = fields.One2many("transport.charge", "order_id", string="Service charges")
    charge_count = fields.Integer(compute="_compute_charge_count")

    def _compute_charge_count(self):
        for order in self:
            order.charge_count = len(order.charge_ids)

    def action_view_charges(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Service charges"), "res_model": "transport.charge",
            "view_mode": "list,form", "domain": [("order_id", "=", self.id)],
            "context": {"default_order_id": self.id},
        }

    def action_create_charge_invoice(self):
        self.ensure_one()
        self._require_group("transport.group_transport_finance", _("Only Financial can create a charge invoice."))
        charges = self.charge_ids.filtered(lambda charge: charge.charge_type == "revenue" and charge.state == "proposed")
        if not charges:
            raise UserError(_("There are no proposed customer charges to invoice."))
        if charges.filtered(lambda charge: not charge.product_id):
            raise ValidationError(_("Set a product on every proposed charge before invoicing."))
        invoice = self.env["account.move"].create({
            "move_type": "out_invoice", "partner_id": self.customer_id.id, "company_id": self.company_id.id,
            "invoice_origin": self.name,
            "invoice_line_ids": [(0, 0, {
                "product_id": charge.product_id.id, "name": charge.name, "quantity": charge.quantity,
                "price_unit": charge.unit_price, "transport_order_id": self.id,
            }) for charge in charges],
        })
        charges.write({"state": "invoiced", "invoice_id": invoice.id})
        return {"type": "ir.actions.act_window", "res_model": "account.move", "res_id": invoice.id, "view_mode": "form"}

    def action_create_service_invoice(self):
        """Invoice a direct request without forcing a quotation or sale order."""
        self.ensure_one()
        self._require_group("transport.group_transport_finance", _("Only Financial can create a service invoice."))
        sale_order = getattr(self, "sale_order_id", False)
        if sale_order:
            raise UserError(_("This order comes from a sale. Create its invoice from the sales order."))
        lines = self.service_line_ids.filtered(lambda line: not line.invoice_line_id)
        if not lines:
            raise UserError(_("There are no direct services pending invoicing."))
        invoice = self.env["account.move"].create({
            "move_type": "out_invoice", "partner_id": self.customer_id.id,
            "company_id": self.company_id.id, "invoice_origin": self.name,
            "invoice_line_ids": [(0, 0, {
                "product_id": line.product_id.id, "name": line.description,
                "quantity": line.quantity, "product_uom_id": line.product_uom_id.id,
                "price_unit": line.price_unit, "tax_ids": [(6, 0, line.tax_ids.ids)],
                "transport_order_id": self.id,
            }) for line in lines],
        })
        invoice_lines = invoice.invoice_line_ids.filtered(lambda line: line.display_type == "product")
        for service, invoice_line in zip(lines, invoice_lines):
            service.invoice_line_id = invoice_line
        return {"type": "ir.actions.act_window", "res_model": "account.move", "res_id": invoice.id, "view_mode": "form"}

    def _compute_financial_amounts(self):
        amounts = defaultdict(lambda: {"revenue": 0.0, "cost": 0.0, "moves": set()})
        lines = self.env["account.move.line"].search([
            "|", ("transport_order_id", "in", self.ids), ("transport_order_ids", "in", self.ids),
            ("move_id.state", "=", "posted"),
            # Odoo 19 identifies ordinary invoice lines with ``product``;
            # testing against False silently excludes every invoice line.
            ("display_type", "=", "product"),
        ])
        for line in lines:
            linked_orders = line.transport_order_ids or line.transport_order_id
            if not linked_orders:
                continue
            has_sale_quantities = "sale_line_quantity" in self.env["transport.order"]._fields
            total_quantity = sum(linked_orders.mapped("sale_line_quantity")) if has_sale_quantities else len(linked_orders)
            total_quantity = total_quantity or len(linked_orders)
            for linked_order in linked_orders:
                share = ((linked_order.sale_line_quantity or 1.0) if has_sale_quantities else 1.0) / total_quantity
                bucket = amounts[linked_order.id]
                if line.move_id.move_type in ("out_invoice", "out_refund"):
                    bucket["revenue"] -= line.balance * share
                elif line.move_id.move_type in ("in_invoice", "in_refund"):
                    bucket["cost"] += line.balance * share
                bucket["moves"].add(line.move_id.id)
        for order in self:
            values = amounts[order.id]
            expected_revenue = order._expected_sale_revenue() + sum(order.charge_ids.filtered(lambda c: c.charge_type == "revenue" and c.state != "cancelled").mapped("subtotal"))
            expected_cost, committed_cost = order._purchase_costs()
            exposure = sum(order.incident_ids.filtered(lambda incident: incident.state == "open").mapped("estimated_cost"))
            expected_margin = expected_revenue - expected_cost
            order.revenue_amount = values["revenue"]
            order.cost_amount = values["cost"]
            order.expected_revenue_amount = expected_revenue
            order.expected_cost_amount = expected_cost
            order.committed_cost_amount = committed_cost
            order.expense_amount = exposure
            order.expected_margin_amount = expected_margin
            order.margin_amount = values["revenue"] - values["cost"] - exposure
            order.revenue_deviation_amount = values["revenue"] - expected_revenue
            order.cost_deviation_amount = values["cost"] - expected_cost
            order.margin_deviation_amount = order.margin_amount - expected_margin
            order.margin_percent = order.margin_amount / values["revenue"] * 100 if values["revenue"] else 0.0
            order.invoice_count = len(values["moves"])

    def _company_amount(self, amount, currency, date):
        self.ensure_one()
        return currency._convert(amount, self.company_id.currency_id, self.company_id, date or fields.Date.context_today(self))

    def _expected_sale_revenue(self):
        self.ensure_one()
        direct_services = self.service_line_ids.filtered(lambda line: not getattr(line, "sale_line_id", False))
        if direct_services:
            return sum(direct_services.mapped("price_subtotal"))
        sale_line = getattr(self, "sale_line_id", False)
        if not sale_line:
            return 0.0
        # Complementary services can use the existing transport_order_id on
        # their sale line.  Aggregate them with the principal sold service so
        # expected revenue matches the invoices linked to this operation.
        related_lines = sale_line.order_id.order_line.filtered(
            lambda line: line.transport_order_id == self and not line.display_type
        )
        if not related_lines:
            related_lines = sale_line
        return sum(
            self._company_amount(line.price_subtotal, line.currency_id, line.order_id.date_order)
            for line in related_lines
        )

    def _purchase_costs(self):
        self.ensure_one()
        purchase_lines = getattr(self, "purchase_line_ids", self.env["purchase.order.line"])
        expected = committed = 0.0
        for line in purchase_lines:
            amount = self._company_amount(line.price_subtotal, line.currency_id, line.order_id.date_order)
            expected += amount
            if line.order_id.state in ("purchase", "done"):
                committed += amount
        return expected, committed

    def action_view_invoices(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Invoices"), "res_model": "account.move",
            "view_mode": "list,form", "domain": ["|", ("line_ids.transport_order_id", "=", self.id), ("line_ids.transport_order_ids", "in", self.ids)],
        }

    def action_close_financial(self):
        self._require_group("transport.group_transport_finance", _("Only Financial can close an operation."))
        for order in self:
            if order.review_state != "analyst_approved":
                raise ValidationError(_("Financial review requires prior approval by the Analyst."))
            order._check_documents("financial")
            sale_line = getattr(order, "sale_line_id", False)
            if sale_line and not order.revenue_amount:
                raise ValidationError(_("Post the customer invoice linked to this transport order before financial closure."))
            purchase_lines = getattr(order, "purchase_line_ids", self.env["purchase.order.line"])
            if order.execution_mode == "subcontracted":
                if not purchase_lines:
                    raise ValidationError(_("Create the carrier purchase order before financial closure."))
                if not order.cost_amount:
                    raise ValidationError(_("Post the carrier vendor bill before financial closure."))
            order.with_context(transport_review_transition=True).write({
                "review_state": "financial_closed", "financial_reviewer_id": self.env.user.id,
                "financial_reviewed_at": fields.Datetime.now(),
            })
            order.message_post(body=_("Financial review completed and operation closed."))
        return True


class TransportStandbyRule(models.Model):
    _name = "transport.standby.rule"
    _description = "Transport Stand By Rule"
    _order = "sequence, id"
    _check_company_auto = True

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, index=True)
    customer_id = fields.Many2one("res.partner", check_company=True, help="Leave empty for a company default.")
    service_type_id = fields.Many2one("transport.service.type", check_company=True)
    operation_kind = fields.Selection(selection=lambda self: self.env["transport.order"]._fields["operation_kind"].selection)
    transport_mode = fields.Selection(selection=lambda self: self.env["transport.order"]._fields["transport_mode"].selection)
    stop_kind = fields.Selection(selection=lambda self: self.env["transport.stop"]._fields["stop_kind"].selection)
    free_time_hours = fields.Float(string="Included free time (h)", required=True, default=0.0)
    product_id = fields.Many2one("product.product", required=True, check_company=True)
    price_per_hour = fields.Monetary(required=True, default=0.0, currency_field="currency_id")
    currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)
    active = fields.Boolean(default=True)

    _nonnegative = models.Constraint("CHECK(free_time_hours >= 0 AND price_per_hour >= 0)", "Stand By values cannot be negative.")


class TransportCharge(models.Model):
    _name = "transport.charge"
    _description = "Transport Service Charge"
    _order = "order_id, id"
    _check_company_auto = True

    name = fields.Char(required=True, default="Service charge")
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    order_id = fields.Many2one("transport.order", required=True, ondelete="cascade", check_company=True, index=True)
    trip_id = fields.Many2one("transport.trip", ondelete="set null", check_company=True, index=True)
    stop_id = fields.Many2one("transport.stop", ondelete="set null", check_company=True, index=True)
    service_type_id = fields.Many2one("transport.service.type", check_company=True)
    charge_type = fields.Selection([("revenue", "Customer charge"), ("cost", "Supplier cost")], default="revenue", required=True)
    product_id = fields.Many2one("product.product", check_company=True)
    quantity = fields.Float(default=1.0, required=True)
    uom_name = fields.Char(default="Unit")
    unit_price = fields.Monetary(required=True, default=0.0, currency_field="currency_id")
    subtotal = fields.Monetary(compute="_compute_subtotal", store=True, currency_field="currency_id")
    currency_id = fields.Many2one(related="order_id.company_id.currency_id", readonly=True)
    standby_rule_id = fields.Many2one("transport.standby.rule", ondelete="set null", check_company=True)
    state = fields.Selection([("draft", "Draft"), ("proposed", "Proposed"), ("invoiced", "Invoiced"), ("cancelled", "Cancelled")], default="draft", required=True)
    invoice_id = fields.Many2one("account.move", readonly=True, check_company=True, ondelete="restrict")

    @api.depends("quantity", "unit_price")
    def _compute_subtotal(self):
        for charge in self:
            charge.subtotal = charge.quantity * charge.unit_price

    @api.constrains("order_id", "trip_id", "stop_id", "quantity", "unit_price")
    def _check_charge(self):
        for charge in self:
            if charge.quantity < 0 or charge.unit_price < 0:
                raise ValidationError(_("Charge quantities and prices cannot be negative."))
            if charge.trip_id and charge.order_id not in charge.trip_id.order_ids:
                raise ValidationError(_("The charge trip must execute its transport order."))
            if charge.stop_id and charge.stop_id.order_id != charge.order_id:
                raise ValidationError(_("The charge stop must belong to its transport order."))


class TransportStop(models.Model):
    _inherit = "transport.stop"

    standby_rule_id = fields.Many2one("transport.standby.rule", string="Stand By rule", check_company=True)
    standby_charge_ids = fields.One2many("transport.charge", "stop_id", string="Stand By charges")
    standby_rule_warning = fields.Char(compute="_compute_standby_rule_warning")

    @api.depends("standby_rule_id", "actual_service_start", "actual_service_end")
    def _compute_standby_rule_warning(self):
        for stop in self:
            stop.standby_rule_warning = (
                _("No Stand By rule matches this stop; no charge will be proposed automatically.")
                if (stop.actual_service_start or stop.actual_service_end) and not stop.standby_rule_id else False
            )

    @api.model_create_multi
    def create(self, vals_list):
        stops = super().create(vals_list)
        stops._apply_matching_standby_rule()
        return stops

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get("transport_standby_rule_applied") and {
            "stop_kind", "order_id", "actual_service_start", "actual_service_end",
        } & set(vals):
            self._apply_matching_standby_rule()
        return result

    def _apply_matching_standby_rule(self):
        """Apply the most specific configured rule without blocking execution.

        A coordinator should only enter arrival/service times.  Absence of a
        tariff is an operational warning, not a reason to reject the event.
        """
        for stop in self.filtered(lambda record: not record.standby_rule_id):
            rule = stop._find_standby_rule()
            if rule:
                stop.with_context(transport_standby_rule_applied=True).write({
                    "standby_rule_id": rule.id,
                    "free_time_hours": rule.free_time_hours,
                })

    def _find_standby_rule(self):
        self.ensure_one()
        domain = [("company_id", "=", self.company_id.id), ("active", "=", True)]
        rules = self.env["transport.standby.rule"].search(domain, order="sequence, id")
        order = self.order_id
        return rules.filtered(lambda rule: (
            (not rule.customer_id or rule.customer_id == order.customer_id)
            and (not rule.service_type_id or rule.service_type_id == order.service_type_id)
            and (not rule.operation_kind or rule.operation_kind == order.operation_kind)
            and (not rule.transport_mode or rule.transport_mode == order.transport_mode)
            and (not rule.stop_kind or rule.stop_kind == self.stop_kind)
        ))[:1]

    def action_apply_standby_rule(self):
        for stop in self:
            rule = stop._find_standby_rule()
            if not rule:
                raise UserError(_("No matching Stand By rule is configured for this stop."))
            stop.write({"standby_rule_id": rule.id, "free_time_hours": rule.free_time_hours})
        return True

    def action_propose_standby_charge(self):
        for stop in self:
            if not stop.standby_rule_id:
                stop.action_apply_standby_rule()
            if not stop.standby_excess_hours:
                continue
            existing = stop.standby_charge_ids.filtered(lambda charge: charge.state != "cancelled")
            if existing:
                continue
            rule = stop.standby_rule_id
            self.env["transport.charge"].create({
                "name": _("Stand By: %s") % stop.name,
                "order_id": stop.order_id.id, "trip_id": stop.trip_id.id, "stop_id": stop.id,
                "charge_type": "revenue", "product_id": rule.product_id.id,
                "quantity": stop.standby_excess_hours, "uom_name": "Hour", "unit_price": rule.price_per_hour,
                "standby_rule_id": rule.id, "state": "proposed",
            })
        return True
