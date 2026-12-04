from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, new_test_user


class TestTransportSimplifiedFlow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Localized installations can require partner fields outside TMS.
        # Reuse their valid master data instead of manufacturing contacts.
        partners = cls.env["res.partner"].search([], limit=4)
        cls.customer = partners[0]
        cls.service = cls.env["product.product"].create({
            "name": "Transport test service", "type": "service",
        })
        Location = cls.env["transport.location"]
        cls.origin = Location.create({"name": "Port of Guayaquil", "location_type": "port"})
        cls.destination = Location.create({"name": "Customer delivery yard", "location_type": "delivery"})
        cls.alternate_origin = Location.create({"name": "Alternative terminal", "location_type": "terminal"})

    def _new_order(self):
        return self.env["transport.order"].create({
            "customer_id": self.customer.id,
            "operation_kind": "import",
            "transport_mode": "fcl",
            "origin_location_id": self.origin.id,
            "destination_location_id": self.destination.id,
            "service_line_ids": [Command.create({
                "product_id": self.service.id, "description": self.service.name,
                "quantity": 1, "product_uom_id": self.service.uom_id.id,
            })],
        })

    def test_direct_request_does_not_depend_on_sale_or_stock(self):
        order = self._new_order()
        self.assertEqual(order.operation_origin, "direct")
        self.assertFalse(getattr(order, "sale_line_id", False))
        order.action_plan()
        self.assertEqual(order.state, "planned")

    def test_operational_access_is_scoped_by_role_and_company(self):
        order = self._new_order()
        order.action_plan()
        company = order.company_id
        other_company = self.env["res.company"].create({"name": "Other transport company"})
        commercial = new_test_user(
            self.env, login="transport_commercial_scope",
            groups="transport.group_transport_user", company_id=company.id,
        )
        operations = new_test_user(
            self.env, login="transport_operations_scope",
            groups="transport.group_transport_operations", company_id=company.id,
        )
        other_operations = new_test_user(
            self.env, login="transport_other_operations_scope",
            groups="transport.group_transport_operations", company_id=other_company.id,
        )
        self.assertFalse(order.with_user(commercial).has_access("read"))
        self.assertTrue(order.with_user(operations).has_access("read"))
        self.assertTrue(order.trip_ids.with_user(operations).has_access("write"))
        self.assertFalse(order.with_user(other_operations).has_access("read"))
        self.assertFalse(order.trip_ids.with_user(other_operations).has_access("write"))

    def test_plan_creates_one_trip_and_two_execution_stops(self):
        order = self._new_order()

        order.action_plan()

        self.assertEqual(order.state, "planned")
        self.assertEqual(len(order.trip_ids), 1)
        self.assertEqual(order.trip_ids.stop_ids.sorted("sequence").mapped("location_id"), self.origin | self.destination)

    def test_route_change_only_updates_unexecuted_endpoints(self):
        order = self._new_order()
        order.action_plan()
        order.origin_location_id = self.alternate_origin

        self.assertEqual(order.trip_ids.stop_ids.sorted("sequence")[:1].location_id, self.alternate_origin)

    def test_legacy_partner_endpoints_are_materialized_as_locations(self):
        order = self.env["transport.order"].create({
            "customer_id": self.customer.id,
            "origin_partner_id": self.customer.id,
            "destination_partner_id": self.customer.id,
        })
        self.assertTrue(order.origin_location_id)
        self.assertTrue(order.destination_location_id)
        self.assertEqual(order.origin_location_id.partner_id, self.customer)

    def test_compatibility_action_never_creates_a_second_trip(self):
        order = self._new_order()
        order.action_plan()
        first_trip = order.trip_ids
        action = order.action_create_trip()

        self.assertEqual(order.trip_ids, first_trip)
        self.assertEqual(len(order.stop_ids), 2)
        self.assertEqual(action["res_id"], first_trip.id)

    def test_trip_assignment_generates_non_sri_operational_guide(self):
        driver = self.env["res.partner"].search([("vat", "!=", False)], limit=1)
        if not driver:
            driver = self.customer
            driver.with_context(no_vat_validation=True).vat = "DRIVER-TEST-ID"
        order = self._new_order()
        order.write({
            "execution_mode": "subcontracted", "carrier_id": self.customer.id,
            "external_driver_id": driver.id, "external_vehicle_plate": "ABC-1234",
        })
        order.action_plan()

        order.trip_ids.action_assign()

        self.assertEqual(order.trip_ids.state, "assigned")
        self.assertEqual(len(order.operational_guide_ids), 1)
        self.assertEqual(order.operational_guide_ids.driver_identification, driver.vat)
        self.assertEqual(order.operational_guide_ids.vehicle_plate, "ABC-1234")
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "transport.action_report_operational_guide", order.operational_guide_ids.ids,
        )
        self.assertIn(b"ABC-1234", html)

    def test_subcontracted_lcl_can_be_planned_before_carrier_assignment(self):
        order = self._new_order()
        order.write({"transport_mode": "lcl", "execution_mode": "subcontracted"})

        order.action_plan()

        self.assertEqual(order.state, "planned")
        with self.assertRaises(ValidationError):
            order.trip_ids.action_assign()
