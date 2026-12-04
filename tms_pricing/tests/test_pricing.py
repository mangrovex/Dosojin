from odoo.tests.common import TransactionCase


class TestTmsPricing(TransactionCase):
    def test_rate_rule_calculates_margin_and_surcharge(self):
        partner = self.env["res.partner"].create({"name": "Industria Andina"})
        branch = self.env["tms.branch"].create({"name": "Quito", "code": "UIO"})
        order = self.env["sale.order"].create({
            "branch_id": branch.id, "partner_id": partner.id, "operation_type": "distribution",
            "cargo_mode": "loose", "service_type": "dedicated", "origin_id": partner.id,
            "destination_id": partner.id, "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })
        card = self.env["tms.rate.card"].create({
            "name": "Distribución Sierra", "code": "DIST-SIE",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "state": "active",
            "rule_ids": [(0, 0, {
                "name": "Base distribución", "operation_type": "distribution",
                "cargo_mode": "loose", "base_sale_price": 500, "base_cost": 300,
                "sale_per_km": 1, "cost_per_km": 0.5,
            })],
            "surcharge_ids": [(0, 0, {
                "name": "Combustible", "surcharge_type": "fuel",
                "calculation": "percentage", "percentage": 10,
            })],
        })
        self.assertTrue(card)
        quote = self.env["tms.quote"].create({"service_order_id": order.id})
        quote.action_calculate({"distance": 100})
        option = quote.selected_option_id
        self.assertEqual(option.sale_price, 660)
        self.assertEqual(option.estimated_cost, 350)
        self.assertGreater(option.margin_percentage, 40)

    def test_quote_approval_creates_sale_order_with_product(self):
        partner = self.env["res.partner"].create({"name": "Cliente Test TMS"})
        branch = self.env["tms.branch"].create({"name": "Guayaquil", "code": "GYE"})
        order = self.env["sale.order"].create({
            "branch_id": branch.id,
            "partner_id": partner.id,
            "operation_type": "distribution",
            "cargo_mode": "loose",
            "service_type": "dedicated",
            "origin_id": partner.id,
            "destination_id": partner.id,
            "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })
        card = self.env["tms.rate.card"].create({
            "name": "Tarifa Test", "code": "TAR-TEST",
            "date_start": "2026-01-01", "date_end": "2026-12-31", "state": "active",
            "rule_ids": [(0, 0, {
                "name": "Base", "operation_type": "distribution", "cargo_mode": "loose",
                "base_sale_price": 100, "base_cost": 50,
            })],
            "catalog_product_ids": [(0, 0, {
                "code": "SVC-TEST",
                "name": "SERVICIO DE PRUEBA",
                "for_sale": True,
                "price_1": 100,
            })],
        })
        quote = self.env["tms.quote"].create({"service_order_id": order.id})
        quote.action_calculate({"distance": 10})
        option = quote.selected_option_id
        quote.action_approve()
        self.assertEqual(order.tms_state, "quoted")
        so_lines = order.order_line.filtered(
            lambda line: line.tms_quote_option_id == option
        )
        self.assertTrue(so_lines)
        self.assertEqual(so_lines[:1].product_id, option.rate_card_product_id.product_id)
