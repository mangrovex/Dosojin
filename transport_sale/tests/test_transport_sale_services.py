from odoo import fields
from odoo.tests.common import TransactionCase


class TestTransportSaleServices(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].search([], limit=1)
        cls.origin = cls.env["transport.location"].create({"name": "Terminal de origen", "location_type": "terminal"})
        cls.destination = cls.env["transport.location"].create({"name": "Patio de destino", "location_type": "yard"})
        cls.main_service = cls.env["product.template"].create({
            "name": "Transporte de importación", "type": "service", "is_transport_service": True,
        }).product_variant_id
        cls.complementary_service = cls.env["product.template"].create({
            "name": "Custodia", "type": "service", "is_transport_service": True,
        }).product_variant_id

    def test_confirmed_quote_copies_all_services_to_one_transport_order(self):
        sale = self.env["sale.order"].create({
            "partner_id": self.customer.id,
            "order_line": [
                (0, 0, {
                    "product_id": self.main_service.id, "product_uom_qty": 1.0, "price_unit": 120.0,
                    "transport_origin_location_id": self.origin.id,
                    "transport_destination_location_id": self.destination.id,
                    "transport_operation_kind": "import", "transport_planned_start": fields.Datetime.now(),
                }),
                (0, 0, {"product_id": self.complementary_service.id, "product_uom_qty": 1.0, "price_unit": 25.0}),
            ],
        })
        sale.action_confirm()
        self.assertEqual(sale.state, "sale")
        order = sale.order_line.mapped("transport_service_order_line_ids.order_id")
        self.assertEqual(len(order), 1)
        self.assertEqual(order.operation_origin, "quotation")
        self.assertEqual(order.service_line_ids.mapped("product_id"), self.main_service | self.complementary_service)
        self.assertEqual(order.service_line_ids.mapped("sale_line_id"), sale.order_line)
