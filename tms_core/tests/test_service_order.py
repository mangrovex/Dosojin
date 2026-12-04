from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user


class TestTmsServiceOrder(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["tms.branch"].create({"name": "Guayaquil", "code": "GYE"})
        cls.partner = cls.env["res.partner"].create({"name": "Exportadora del Pacífico"})

    def _order(self):
        return self.env["sale.order"].create({
            "branch_id": self.branch.id,
            "partner_id": self.partner.id,
            "operation_type": "export",
            "cargo_mode": "fcl",
            "service_type": "dedicated",
            "origin_id": self.partner.id,
            "destination_id": self.partner.id,
            "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })

    def test_explicit_state_machine_and_margin(self):
        order = self._order()
        with self.assertRaises(UserError):
            order.write({"tms_state": "closed"})
        order.action_quote()
        with self.assertRaises(ValidationError):
            order.action_confirm()
        order.write({"sale_amount": 1000, "estimated_cost": 700})
        order.action_confirm()
        order.action_plan()
        self.assertEqual(order.tms_state, "to_plan")
        self.assertEqual(order.expected_margin, 300)

    def test_multi_company_rule_field_is_required(self):
        order = self._order()
        self.assertEqual(order.company_id, self.env.company)

    def test_mixed_confirmation_preserves_native_sales_and_legacy_state(self):
        product = self.env["product.product"].create({"name": "Sale service", "type": "service"})
        sale = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "order_line": [Command.create({"product_id": product.id, "price_unit": 100})],
        })
        historical = self._order()
        historical.sale_amount = 100
        historical.action_quote()
        if "is_transport_service" in product.product_tmpl_id._fields:
            transport_product = product.product_tmpl_id.copy({"is_transport_service": True}).product_variant_id
            historical.order_line = [Command.create({
                "product_id": transport_product.id, "price_unit": 100,
            })]

        (sale | historical).action_confirm()

        self.assertEqual(sale.state, "sale")
        self.assertFalse(sale.branch_id)
        self.assertEqual(sale.tms_state, "draft")
        self.assertEqual(historical.tms_state, "confirmed")
        self.assertEqual(historical.state, "draft")
        if "transport_order_ids" in historical.order_line._fields:
            self.assertFalse(historical.order_line.transport_order_ids)

    def test_salesperson_can_confirm_without_tms_permissions(self):
        salesperson = new_test_user(
            self.env, login="sales_without_tms", groups="sales_team.group_sale_salesman",
        )
        product = self.env["product.product"].create({"name": "Commercial sale", "type": "service"})
        sale = self.env["sale.order"].with_user(salesperson).create({
            "partner_id": self.partner.id,
            "order_line": [Command.create({"product_id": product.id, "price_unit": 100})],
        })

        sale.action_confirm()
        self.assertEqual(sale.state, "sale")
        self.assertFalse(sale.branch_id)
        sale.action_cancel()
        self.assertEqual(sale.state, "cancel")
        self.assertEqual(sale.tms_state, "draft")

    def test_email_request_is_identified_registered_and_notified_once(self):
        self.partner.write({
            "email": "servicios@exportadorapacifico.ec",
            "user_id": self.env.user.id,
        })
        request_record = self.env["tms.service.request"].message_new({
            "subject": "Transporte contenedor desde puerto",
            "email_from": "Exportadora del Pacífico <servicios@exportadorapacifico.ec>",
            "message_id": "<tms-01@example.test>",
            "body": "<p>Solicitamos transporte de un contenedor.</p>",
        }, custom_values={"branch_id": self.branch.id})
        self.assertEqual(request_record.state, "received")
        self.assertEqual(request_record.partner_id, self.partner)
        self.assertEqual(request_record.account_manager_id, self.env.user)
        self.assertEqual(request_record.email_message_id, "<tms-01@example.test>")
        duplicate = self.env["tms.service.request"].message_new({
            "subject": "Reintento del mismo correo",
            "email_from": "servicios@exportadorapacifico.ec",
            "message_id": "<tms-01@example.test>",
            "body": "<p>Duplicado.</p>",
        })
        self.assertEqual(duplicate, request_record)

        request_record.action_register_intake()
        self.assertEqual(request_record.state, "draft")
        self.assertTrue(request_record.account_manager_notified_at)
        activity_count = len(request_record.activity_ids)
        request_record._notify_account_manager()
        self.assertEqual(len(request_record.activity_ids), activity_count)

    def test_unknown_sender_requires_customer_identification(self):
        request_record = self.env["tms.service.request"].message_new({
            "subject": "Solicitud prospecto",
            "email_from": "unknown@example.test",
            "message_id": "<unknown@example.test>",
            "body": "<p>Servicio terrestre requerido.</p>",
        }, custom_values={"branch_id": self.branch.id})
        with self.assertRaises(ValidationError):
            request_record.action_register_intake()
