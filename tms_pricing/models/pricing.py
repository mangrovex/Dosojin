import operator

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsRateCard(models.Model):
    _name = "tms.rate.card"
    _description = "Tarifario TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "priority desc, date_start desc, id desc"

    name = fields.Char(string="Nombre", required=True, tracking=True)
    code = fields.Char(string="Código", required=True, index=True)
    company_id = fields.Many2one(
        "res.company", string="Compañía", required=True, default=lambda self: self.env.company, index=True
    )
    partner_id = fields.Many2one("res.partner", string="Cliente", tracking=True, index=True)
    carrier_id = fields.Many2one("res.partner", string="Transportista", tracking=True, index=True)
    currency_id = fields.Many2one(
        "res.currency", string="Moneda", required=True, default=lambda self: self.env.company.currency_id
    )
    date_start = fields.Date(string="Inicio de vigencia", required=True, default=fields.Date.context_today, index=True)
    date_end = fields.Date(string="Fin de vigencia", required=True, index=True)
    priority = fields.Integer(string="Prioridad", default=10)
    minimum_margin_percentage = fields.Float(string="Margen mínimo (%)", default=12.0)
    state = fields.Selection(
        [("draft", "Borrador"), ("active", "Activo"), ("expired", "Vencido"), ("archived", "Archivado")],
        default="draft",
        string="Estado",
        tracking=True,
        index=True,
    )
    rule_ids = fields.One2many(string="Reglas", comodel_name="tms.rate.rule", inverse_name="rate_card_id")
    surcharge_ids = fields.One2many(string="Recargos", comodel_name="tms.rate.surcharge", inverse_name="rate_card_id")
    catalog_product_ids = fields.One2many(
        string="Productos y servicios",
        comodel_name="tms.rate.card.product",
        inverse_name="rate_card_id",
    )
    active = fields.Boolean(string="Activo", default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)",
        "El código del tarifario debe ser único por compañía.",
    )
    _dates_check = models.Constraint(
        "CHECK(date_end >= date_start)",
        "La vigencia final no puede ser anterior a la inicial.",
    )

    def action_activate(self):
        for card in self:
            if not card.rule_ids:
                raise ValidationError(_("El tarifario requiere al menos una regla."))
        self.write({"state": "active"})


class TmsRateCardProduct(models.Model):
    _name = "tms.rate.card.product"
    _description = "Producto y servicio del tarifario"
    _order = "category, name"

    rate_card_id = fields.Many2one(
        "tms.rate.card", string="Tarifario", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="rate_card_id.company_id", store=True)
    currency_id = fields.Many2one(related="rate_card_id.currency_id", string="Moneda", store=True)
    code = fields.Char(string="Código", required=True)
    code_auxiliary = fields.Char(string="Código auxiliar")
    category = fields.Char(string="Categoría")
    name = fields.Char(string="Nombre", required=True)
    catalog_code = fields.Char(string="Código catálogo")
    uom_name = fields.Char(string="Unidad")
    product_type = fields.Char(string="Tipo")
    personnel_expense_type = fields.Char(string="Tipo gasto personal")
    for_sale = fields.Boolean(string="Para la venta")
    sale_account = fields.Char(string="Cuenta de venta")
    for_purchase = fields.Boolean(string="Para la compra")
    purchase_account = fields.Char(string="Cuenta de compra")
    inventory = fields.Boolean(string="Inventariable")
    cost_account = fields.Char(string="Cuenta de costo")
    minimum_stock = fields.Float(string="Stock mínimo")
    serialized = fields.Boolean(string="Seriado")
    manual_price = fields.Boolean(string="PVP manual")
    price_1 = fields.Monetary(string="PVP1", currency_field="currency_id")
    price_1_with_tax = fields.Monetary(string="PVP1 + IVA", currency_field="currency_id")
    price_2 = fields.Monetary(string="PVP2", currency_field="currency_id")
    price_2_with_tax = fields.Monetary(string="PVP2 + IVA", currency_field="currency_id")
    price_3 = fields.Monetary(string="PVP3", currency_field="currency_id")
    price_3_with_tax = fields.Monetary(string="PVP3 + IVA", currency_field="currency_id")
    price_dist = fields.Monetary(string="PVPDist", currency_field="currency_id")
    price_dist_with_tax = fields.Monetary(string="PVPDist + IVA", currency_field="currency_id")
    max_price = fields.Monetary(string="Precio máximo", currency_field="currency_id")
    cost_price = fields.Monetary(string="Costo", currency_field="currency_id")
    product_tmpl_id = fields.Many2one("product.template", string="Plantilla de producto", index=True)
    product_id = fields.Many2one(
        "product.product",
        string="Producto Odoo",
        index=True,
        compute="_compute_product_id",
        store=True,
    )
    force_create_product = fields.Boolean(
        string="Forzar sincronización de producto",
        default=False,
    )
    has_photos = fields.Boolean(string="Tiene fotos")
    vat_percentage = fields.Float(string="Porcentaje IVA")
    ice_percentage = fields.Float(string="Porcentaje ICE")
    ice_value = fields.Float(string="Valor ICE")
    service_type = fields.Char(string="Tipo producto")
    for_import = fields.Boolean(string="Para importación")
    for_purchase_order = fields.Boolean(string="Para orden de compra")
    can_use_manual_name = fields.Boolean(string="Maneja nombre manual")
    credit_days = fields.Integer(string="Días de plazo")
    for_pos = fields.Boolean(string="Para POS")
    barcode = fields.Char(string="Código de barras")
    lead_time = fields.Float(string="Lead Time")
    last_incoming_movement = fields.Char(string="Últ. Mov. de ingreso")
    incoming_movement_date = fields.Date(string="Fecha de movimiento")
    last_purchase_invoice = fields.Char(string="Últ. Fac. de compra")
    last_purchase_invoice_date = fields.Date(string="Fecha de factura")
    active = fields.Boolean(string="Activo", default=True)

    _code_card_unique = models.UniqueIndex("(code, rate_card_id)")

    @api.depends("product_tmpl_id")
    def _compute_product_id(self):
        for rec in self:
            rec.product_id = rec.product_tmpl_id.product_variant_id if rec.product_tmpl_id else False

    def _resolve_uom(self):
        name = (self.uom_name or "").strip()
        if not name:
            name = _("Unidad")
        unit = self.env["uom.uom"].search([("name", "=ilike", name)], limit=1)
        if unit:
            return unit
        return self.env.ref("uom.product_uom_unit")

    def _resolve_account_by_code(self, code):
        if not code:
            return False
        account = self.env["account.account"].search([("code", "=", str(code).strip())], limit=1)
        if account:
            return account
        account = self.env["account.account"].search([("name", "=ilike", str(code).strip())], limit=1)
        return account

    def _resolve_product_category(self):
        category = self.env.ref("product.product_category_all", raise_if_not_found=False)
        if category:
            return category
        return self.env["product.category"].search([], order="id asc", limit=1)

    def _build_product_template_vals(self):
        unit = self._resolve_uom()
        vals = {
            "name": self.name,
            "default_code": self.code,
            "type": "service",
            "uom_id": unit.id,
            "sale_ok": bool(self.for_sale),
            "purchase_ok": bool(self.for_purchase),
            "invoice_policy": "order",
            "list_price": float(self.price_1 or self.price_2 or self.price_1_with_tax or 0.0),
            "standard_price": float(self.cost_price or 0.0),
            "categ_id": self._resolve_product_category().id or None,
        }
        if "uom_po_id" in self.env["product.template"]._fields:
            vals["uom_po_id"] = unit.id
        return vals

    def action_sync_product(self):
        for record in self:
            domain = [("default_code", "=", record.code)]
            if "company_id" in self.env["product.template"]._fields:
                domain.append(("company_id", "in", [False, record.company_id.id]))
            if not record.product_tmpl_id:
                existing = self.env["product.template"].search([
                    *domain,
                ], limit=1)
                if not existing:
                    record.product_tmpl_id = self.env["product.template"].create(record._build_product_template_vals())
                else:
                    record.product_tmpl_id = existing
            else:
                record.product_tmpl_id.write(record._build_product_template_vals())

            if record.product_tmpl_id.product_variant_id:
                record.product_tmpl_id.product_variant_id.write({
                    "active": bool(record.active),
                    "barcode": record.barcode or False,
                    "lst_price": float(record.price_1_with_tax or record.price_1 or 0.0),
                    "standard_price": float(record.cost_price or 0.0),
                })
            if record.product_tmpl_id.sale_ok:
                income_acc = record._resolve_account_by_code(record.sale_account)
                if income_acc:
                    record.product_tmpl_id.write({"income_account_id": income_acc.id})
            if record.product_tmpl_id.purchase_ok:
                expense_acc = record._resolve_account_by_code(record.purchase_account)
                if expense_acc:
                    record.product_tmpl_id.write({"expense_account_id": expense_acc.id})
        return True


class TmsRateRule(models.Model):
    _name = "tms.rate.rule"
    _description = "Regla tarifaria TMS"
    _order = "sequence, id"

    rate_card_id = fields.Many2one("tms.rate.card", string="Tarifario", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(string="Secuencia", default=10)
    name = fields.Char(string="Nombre de regla", required=True)
    operation_type = fields.Selection(
        string="Tipo de operación",
        selection=lambda self: self.env["sale.order"]._fields["operation_type"].selection,
    )
    cargo_mode = fields.Selection(
        string="Modo de carga",
        selection=lambda self: self.env["sale.order"]._fields["cargo_mode"].selection,
    )
    service_type = fields.Selection(
        string="Tipo de servicio",
        selection=[("dedicated", "Dedicado"), ("consolidated", "Consolidado"), ("express", "Express")],
    )
    origin_id = fields.Many2one("res.partner", string="Origen")
    destination_id = fields.Many2one("res.partner", string="Destino")
    vehicle_category_id = fields.Many2one("fleet.vehicle.model.category", string="Categoría de vehículo")
    minimum_weight = fields.Float(string="Peso mínimo")
    maximum_weight = fields.Float(string="Peso máximo")
    minimum_volume = fields.Float(string="Volumen mínimo")
    maximum_volume = fields.Float(string="Volumen máximo")
    minimum_distance = fields.Float(string="Distancia mínima")
    maximum_distance = fields.Float(string="Distancia máxima")
    base_sale_price = fields.Monetary(string="Precio base de venta", currency_field="currency_id")
    base_cost = fields.Monetary(string="Costo base", currency_field="currency_id")
    route_raw = fields.Char(string="Ruta original")
    free_hours_load = fields.Float(string="Horas libres carga inmediata")
    free_hours_location = fields.Float(string="Horas libres ubicación/retiro")
    generator_rent = fields.Monetary(string="Alquiler de generador", currency_field="currency_id")
    chassis_rent = fields.Monetary(string="Alquiler de chasis", currency_field="currency_id")
    flat_freight = fields.Float(string="Falso flete")
    sale_per_km = fields.Monetary(string="Tarifa venta por km", currency_field="currency_id")
    cost_per_km = fields.Monetary(string="Costo por km", currency_field="currency_id")
    sale_per_kg = fields.Monetary(string="Tarifa venta por kg", currency_field="currency_id")
    cost_per_kg = fields.Monetary(string="Costo por kg", currency_field="currency_id")
    currency_id = fields.Many2one(related="rate_card_id.currency_id", string="Moneda", store=True)
    condition_ids = fields.One2many(string="Condiciones", comodel_name="tms.rate.condition",
                                    inverse_name="rate_rule_id")
    active = fields.Boolean(string="Activo", default=True)

    _ranges_check = models.Constraint(
        "CHECK(maximum_weight = 0 OR maximum_weight >= minimum_weight)",
        "El peso máximo debe ser mayor o igual al mínimo.",
    )

    def matches(self, order, context_values=None):
        self.ensure_one()
        context_values = context_values or {}
        pairs = (
            ("operation_type", order.operation_type),
            ("cargo_mode", order.cargo_mode),
            ("service_type", order.service_type),
        )
        if any(getattr(self, field_name) and getattr(self, field_name) != value for field_name, value in pairs):
            return False
        if self.origin_id and self.origin_id != order.origin_id:
            return False
        if self.destination_id and self.destination_id != order.destination_id:
            return False
        weight = float(context_values.get("weight", 0))
        volume = float(context_values.get("volume", 0))
        distance = float(context_values.get("distance", 0))
        ranges = (
            (weight, self.minimum_weight, self.maximum_weight),
            (volume, self.minimum_volume, self.maximum_volume),
            (distance, self.minimum_distance, self.maximum_distance),
        )
        if any(value < minimum or (maximum and value > maximum) for value, minimum, maximum in ranges):
            return False
        return all(condition.evaluate(context_values) for condition in self.condition_ids)


class TmsRateCondition(models.Model):
    _name = "tms.rate.condition"
    _description = "Condición tarifaria TMS"
    _order = "sequence, id"

    rate_rule_id = fields.Many2one("tms.rate.rule", string="Regla tarifaria", required=True, ondelete="cascade")
    sequence = fields.Integer(string="Secuencia", default=10)
    field_name = fields.Selection(
        string="Campo",
        selection=[
            ("waiting_hours", "Horas de espera"), ("stops", "Paradas"), ("weight", "Peso"),
            ("volume", "Volumen"), ("distance", "Distancia"), ("empty_km", "Km vacíos"),
        ],
        required=True,
    )
    operator = fields.Selection(
        string="Operador",
        selection=[("eq", "="), ("ne", "!="), ("gt", ">"), ("gte", ">="), ("lt", "<"), ("lte", "<=")],
        required=True,
        default="gte",
    )
    value = fields.Float(string="Valor", required=True)

    def evaluate(self, values):
        self.ensure_one()
        comparators = {
            "eq": operator.eq, "ne": operator.ne, "gt": operator.gt,
            "gte": operator.ge, "lt": operator.lt, "lte": operator.le,
        }
        return comparators[self.operator](float(values.get(self.field_name, 0)), self.value)


class TmsRateSurcharge(models.Model):
    _name = "tms.rate.surcharge"
    _description = "Recargo tarifario TMS"
    _order = "sequence, id"

    rate_card_id = fields.Many2one("tms.rate.card", string="Tarifario", required=True, ondelete="cascade")
    sequence = fields.Integer(string="Secuencia", default=10)
    name = fields.Char(string="Nombre de recargo", required=True)
    surcharge_type = fields.Selection(
        [
            ("fuel", "Combustible"), ("toll", "Peaje"), ("waiting", "Espera"),
            ("overnight", "Pernoctación"), ("custody", "Custodia"), ("helper", "Ayudante"),
            ("overweight", "Sobrepeso"), ("container_return", "Devolución de contenedor"),
            ("demurrage", "Demora"), ("other", "Otro"),
        ],
        string="Tipo de recargo",
        required=True,
    )
    calculation = fields.Selection(
        [("fixed", "Fijo"), ("percentage", "Porcentaje"), ("per_unit", "Por unidad")],
        string="Tipo de cálculo",
        required=True,
        default="fixed",
    )
    amount = fields.Monetary(string="Monto", currency_field="currency_id")
    percentage = fields.Float(string="Porcentaje")
    unit_field = fields.Selection(
        string="Campo de unidad",
        selection=[("waiting_hours", "Horas de espera"), ("stops", "Paradas"), ("distance", "Distancia")],
    )
    threshold = fields.Float(string="Umbral")
    currency_id = fields.Many2one(related="rate_card_id.currency_id", string="Moneda", store=True)
    active = fields.Boolean(string="Activo", default=True)

    def compute_amount(self, base_amount, values):
        self.ensure_one()
        if self.calculation == "percentage":
            return base_amount * self.percentage / 100
        if self.calculation == "per_unit":
            units = max(float(values.get(self.unit_field, 0)) - self.threshold, 0)
            return units * self.amount
        return self.amount


class TmsQuote(models.Model):
    _name = "tms.quote"
    _description = "Cotización TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Número de cotización", default="/", required=True, readonly=True, copy=False, index=True
    )
    service_order_id = fields.Many2one(
        "sale.order", string="Orden de servicio", required=True, ondelete="restrict", index=True
    )
    partner_id = fields.Many2one(
        related="service_order_id.partner_id", string="Cliente", store=True, index=True
    )
    company_id = fields.Many2one(
        related="service_order_id.company_id", string="Compañía", store=True, index=True
    )
    currency_id = fields.Many2one(
        related="service_order_id.currency_id", string="Moneda", store=True
    )
    state = fields.Selection(
        [("draft", "Borrador"), ("calculated", "Calculada"), ("pending_approval", "Por aprobar"),
         ("approved", "Aprobada"), ("rejected", "Rechazada"), ("expired", "Vencida")],
        default="draft",
        string="Estado",
        required=True,
        tracking=True,
        index=True,
    )
    valid_until = fields.Date(
        string="Válida hasta", required=True,
        default=lambda self: fields.Date.add(fields.Date.context_today(self), days=15)
    )
    option_ids = fields.One2many(string="Opciones", comodel_name="tms.quote.option", inverse_name="quote_id")
    selected_option_id = fields.Many2one("tms.quote.option", string="Opción seleccionada", tracking=True)
    warnings = fields.Text(string="Advertencias", readonly=True)

    def _resolve_external_partner(self):
        self.ensure_one()
        order = self.service_order_id
        partner_field = order._fields.get("carrier_profile_id")
        if partner_field and order.carrier_profile_id:
            provider_partner = getattr(order.carrier_profile_id, "partner_id", False)
            if provider_partner:
                return provider_partner

        provider_order_field = order._fields.get("carrier_service_order_id")
        if provider_order_field and order.carrier_service_order_id:
            provider_partner = getattr(order.carrier_service_order_id, "provider_id", False)
            if provider_partner:
                return provider_partner
        return False

    def _search_rate_cards(self, today, context_values=None):
        self.ensure_one()
        context_values = context_values or {}
        base_domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "=", "active"),
            ("date_start", "<=", today),
            ("date_end", ">=", today),
        ]
        external_partner = self._resolve_external_partner() if self.service_order_id._uses_external_pricing() else False
        provider_partner = context_values.get("partner") or external_partner
        if provider_partner:
            partner_cards = self.env["tms.rate.card"].search(
                [*base_domain, ("partner_id", "=", provider_partner.id)],
                order="priority desc, id"
            )
            if partner_cards:
                return partner_cards

        return self.env["tms.rate.card"].search(
            [*base_domain, "|", ("partner_id", "=", False), ("partner_id", "=", self.partner_id.id)],
            order="priority desc, id",
        )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = self.env["ir.sequence"].next_by_code("tms.quote") or "/"
        return super().create(vals_list)

    def action_calculate(self, context_values=None):
        context_values = context_values or {}
        today = fields.Date.context_today(self)
        for quote in self:
            cards = quote._search_rate_cards(today, context_values=context_values)
            matched = False
            quote.option_ids.unlink()
            for card in cards:
                for rule in card.rule_ids.filtered("active"):
                    if not rule.matches(quote.service_order_id, context_values):
                        continue
                    distance = float(context_values.get("distance", 0))
                    weight = float(context_values.get("weight", 0))
                    sale = rule.base_sale_price + rule.sale_per_km * distance + rule.sale_per_kg * weight
                    cost = rule.base_cost + rule.cost_per_km * distance + rule.cost_per_kg * weight
                    surcharge_total = sum(
                        surcharge.compute_amount(sale, context_values)
                        for surcharge in card.surcharge_ids.filtered("active")
                    )
                    sale += surcharge_total
                    margin = sale - cost
                    margin_percentage = margin / sale * 100 if sale else 0
                    self.env["tms.quote.option"].create({
                        "quote_id": quote.id,
                        "rate_card_id": card.id,
                        "rate_rule_id": rule.id,
                        "name": rule.name,
                        "rate_card_product_id": card.catalog_product_ids.filtered(
                            lambda product: product.for_sale and product.product_id
                        )[:1].id,
                        "sale_price": sale,
                        "estimated_cost": cost,
                        "surcharge_amount": surcharge_total,
                        "gross_margin": margin,
                        "margin_percentage": margin_percentage,
                        "conditions_applied": ", ".join(rule.condition_ids.mapped("display_name")),
                        "requires_approval": margin_percentage < card.minimum_margin_percentage,
                    })
                    matched = True
            if not matched:
                raise UserError(_("No existe una regla tarifaria vigente aplicable."))
            quote.selected_option_id = quote.option_ids.sorted(
                lambda option: (option.requires_approval, -option.margin_percentage)
            )[:1]
            quote.state = "pending_approval" if quote.selected_option_id.requires_approval else "calculated"
        return True

    def _resolve_billing_product(self, option):
        option.ensure_one()
        if option.rate_card_product_id and option.rate_card_product_id.product_id and option.rate_card_product_id.for_sale:
            return option.rate_card_product_id
        product = option.rate_card_product_id
        if product and product.for_sale and not product.product_id:
            product.action_sync_product()
            if product.product_id:
                return product
        catalog_product = option.rate_card_id.catalog_product_ids.filtered(
            lambda record: bool(record.for_sale and record.product_id)
        )
        if catalog_product:
            option.rate_card_product_id = catalog_product[:1]
            return catalog_product[:1]
        if option.rate_card_product_id:
            return option.rate_card_product_id
        fallback = self.env["tms.rate.card.product"].create({
            "rate_card_id": option.rate_card_id.id,
            "code": _("SO-%s") % option.id,
            "name": option.name,
            "for_sale": True,
            "price_1": option.sale_price,
            "price_1_with_tax": option.sale_price,
            "cost_price": option.estimated_cost,
        })
        fallback.action_sync_product()
        option.rate_card_product_id = fallback
        return fallback

    def _ensure_customer_sale_order(self, option):
        self.ensure_one()
        option.ensure_one()
        service_order = self.service_order_id

        selected_product = self._resolve_billing_product(option)
        if not selected_product or not selected_product.product_id:
            raise ValidationError(_("No se pudo determinar un producto para facturación."))

        sale_order = service_order.with_company(service_order.company_id)
        if sale_order.state == "cancel":
            raise UserError(_("No se puede facturar una orden de venta cancelada para este servicio."))

        line = sale_order.order_line.filtered(lambda record: record.tms_quote_option_id == option)
        line_vals = {
            "product_id": selected_product.product_id.id,
            "name": option.name,
            "product_uom_qty": 1.0,
            "price_unit": option.sale_price,
            "tms_service_order_id": service_order.id,
            "tms_quote_option_id": option.id,
        }
        if line:
            line.write(line_vals)
        else:
            sale_order.order_line = [(0, 0, line_vals)]

        order = self.service_order_id
        pricing_mode = "external_provider" if order._uses_external_pricing() else "own_fleet"
        service_order.write({
            "service_product_tmpl_id": selected_product.product_tmpl_id.id,
            "service_pricing_mode": pricing_mode,
        })
        return sale_order

    def action_approve(self):
        for quote in self:
            option = quote.selected_option_id
            if not option:
                raise ValidationError(_("Seleccione una opción calculada."))
            if option.requires_approval and not self.env.user.has_group("tms_core.tms_group_manager"):
                raise UserError(_("Un gerente debe aprobar márgenes inferiores al mínimo."))
            quote.write({"state": "approved"})
            quote.service_order_id.write({
                "sale_amount": option.sale_price,
                "estimated_cost": option.estimated_cost,
            })
            quote._ensure_customer_sale_order(option)
            if quote.service_order_id.tms_state == "draft":
                quote.service_order_id.action_quote()
        return True


class TmsQuoteOption(models.Model):
    _name = "tms.quote.option"
    _description = "Opción de cotización TMS"
    _order = "requires_approval, margin_percentage desc, id"

    quote_id = fields.Many2one("tms.quote", string="Cotización", required=True, ondelete="cascade", index=True)
    name = fields.Char(string="Nombre de opción", required=True)
    rate_card_id = fields.Many2one("tms.rate.card", string="Tarifario", required=True)
    rate_rule_id = fields.Many2one("tms.rate.rule", string="Regla tarifaria", required=True)
    currency_id = fields.Many2one(related="quote_id.currency_id", string="Moneda", store=True)
    rate_card_product_id = fields.Many2one(
        "tms.rate.card.product",
        string="Producto tarifario",
        required=False,
        index=True,
    )
    sale_price = fields.Monetary(string="Precio de venta", currency_field="currency_id")
    estimated_cost = fields.Monetary(string="Costo estimado", currency_field="currency_id")
    surcharge_amount = fields.Monetary(string="Monto de recargos", currency_field="currency_id")
    gross_margin = fields.Monetary(string="Margen bruto", currency_field="currency_id")
    margin_percentage = fields.Float(string="Porcentaje de margen")
    conditions_applied = fields.Text(string="Condiciones aplicadas")
    warnings = fields.Text(string="Advertencias")
    requires_approval = fields.Boolean(string="Requiere aprobación", index=True)


class TmsServiceOrderPricing(models.Model):
    _inherit = "sale.order"

    service_product_tmpl_id = fields.Many2one(
        "product.template",
        string="Producto vinculado",
        copy=False,
        index=True,
    )
    service_pricing_mode = fields.Selection(
        [("own_fleet", "Flota propia"), ("external_provider", "Proveedor externo")],
        string="Modo de precio",
        readonly=True,
        copy=False,
    )

    def _has_assigned_own_resource(self):
        self.ensure_one()
        if "tms.trip" in self.env.registry and "service_order_ids" in self.env["tms.trip"]._fields:
            return bool(self.env["tms.trip"].search_count([
                ("service_order_ids", "in", self.ids),
                ("resource_source", "=", "own"),
                ("state", "in", ("planned", "assigned", "ready", "dispatched", "in_transit", "arrived")),
            ]))
        return False

    def _uses_external_pricing(self):
        self.ensure_one()
        if self.env.context.get("force_external_pricing") is not None:
            return bool(self.env.context.get("force_external_pricing"))

        # Si hay proveedor asociado y no hay evidencia de flota propia asignada, usar su tarifario.
        if self._resolve_rate_pricing_partner() and not self._has_assigned_own_resource():
            return True
        return False

    def _resolve_rate_pricing_partner(self):
        self.ensure_one()
        partner_field = self._fields.get("carrier_profile_id")
        if partner_field and self.carrier_profile_id:
            return self.carrier_profile_id.partner_id

        provider_order_field = self._fields.get("carrier_service_order_id")
        if provider_order_field and self.carrier_service_order_id:
            return self.carrier_service_order_id.provider_id
        return False

    def _resolve_external_pricing(self, context_values=None):
        context_values = context_values or {}
        if context_values.get("partner"):
            return True
        return self._uses_external_pricing()

    def _ensure_service_order_sale_line(self):
        for order in self:
            sale_order = order.with_company(order.company_id)

            existing_lines = sale_order.order_line.filtered("tms_service_order_id")
            if existing_lines:
                if any(existing_lines.mapped("product_id")):
                    continue
                existing_lines.unlink()

            quote = self.env["tms.quote"].search([("service_order_id", "=", order.id)], order="id desc", limit=1)
            if quote:
                option = quote.selected_option_id or quote.option_ids[:1]
                if option and option._name == "tms.quote.option":
                    catalog_product = quote._resolve_billing_product(option)
                    if catalog_product and catalog_product.product_id:
                        sale_order.order_line = [(0, 0, {
                            "product_id": catalog_product.product_id.id,
                            "name": option.name,
                            "product_uom_qty": 1.0,
                            "price_unit": option.sale_price,
                            "tms_service_order_id": order.id,
                            "tms_quote_option_id": option.id,
                        })]
                        order.write({
                            "service_product_tmpl_id": catalog_product.product_tmpl_id.id,
                            "service_pricing_mode": "external_provider"
                            if order._uses_external_pricing() else "own_fleet",
                        })
                        continue

            if order.sale_amount > 0:
                product_name = _("Servicio de viaje %s") % order.name
                default_code = "TMS-%s" % order.name
                template = self.env["product.template"].search([("default_code", "=", default_code)], limit=1)
                if not template:
                    template = self.env["product.template"].create({
                        "name": product_name,
                        "default_code": default_code,
                        "type": "service",
                        "sale_ok": True,
                        "invoice_policy": "order",
                    })
                sale_order.order_line = [(0, 0, {
                    "product_id": template.product_variant_id.id,
                    "name": product_name,
                    "product_uom_qty": 1.0,
                    "price_unit": order.sale_amount,
                    "tms_service_order_id": order.id,
                })]
                order.write({
                    "service_product_tmpl_id": template.id,
                    "service_pricing_mode": "own_fleet",
                })
        return True


class TmsServiceRequestPricing(models.Model):
    _inherit = "tms.service.request"

    service_product_tmpl_id = fields.Many2one(
        "product.template",
        string="Producto solicitado",
        compute="_compute_service_product_tmpl",
        store=True,
        copy=False,
    )

    @api.depends("service_order_id.service_product_tmpl_id", "service_order_ids.service_product_tmpl_id")
    def _compute_service_product_tmpl(self):
        for request_record in self:
            products = (
                    request_record.service_order_ids.service_product_tmpl_id
                    | request_record.service_order_id.service_product_tmpl_id
            ).filtered("id")
            request_record.service_product_tmpl_id = products[:1]


class TmsSaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    tms_service_order_id = fields.Many2one("sale.order", string="Orden de servicio")
    tms_quote_option_id = fields.Many2one(
        "tms.quote.option",
        string="Opción de cotización",
        index=True,
        copy=False,
    )
