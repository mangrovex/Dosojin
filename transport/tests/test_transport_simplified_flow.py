from ast import literal_eval
from datetime import timedelta

from odoo import Command, fields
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
        Location = cls.env["tms.location"]
        cls.origin = Location.create({"name": "Port of Guayaquil", "location_type": "port"})
        cls.destination = Location.create({"name": "Customer delivery yard", "location_type": "delivery"})
        cls.alternate_origin = Location.create({"name": "Alternative terminal", "location_type": "terminal"})

    def _new_order(self):
        return self.env["tms.order"].create({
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
        self.assertEqual(order._name, "tms.order")
        self.assertEqual(order.service_line_ids._name, "tms.order.service")
        self.assertNotIn("transport.order", self.env)
        self.assertNotIn("transport.order.service", self.env)
        self.assertEqual(order.operation_origin, "direct")
        self.assertFalse(getattr(order, "sale_line_id", False))
        order.action_plan()
        self.assertEqual(order.state, "planned")

    def test_document_requirements_use_one_catalog(self):
        order = self._new_order()
        document_type = self.env["tms.document.type"].create({
            "name": "Gate pass", "code": "shared_catalog_gate_pass",
        })
        requirement = self.env["tms.document.requirement"].create({
            "name": "Gate pass before dispatch",
            "document_type_id": document_type.id,
            "operation_kind": "import",
            "blocking_stage": "dispatch",
        })
        self.assertNotIn("transport.document.requirement", self.env)
        self.assertIn(requirement, order._missing_document_requirements("dispatch"))
        self.assertNotIn(requirement, order._missing_document_requirements("ready"))
        if "tms.document.checklist" in self.env:
            field = self.env["tms.document.checklist"]._fields["requirement_id"]
            self.assertEqual(field.comodel_name, requirement._name)

    def test_execution_uses_shared_tms_catalogs(self):
        for suffix in ("event", "incident"):
            field = self.env[f"tms.{suffix}"]._fields[f"{suffix}_type_id"]
            self.assertEqual(field.comodel_name, f"tms.{suffix}.type")
            self.assertNotIn(f"transport.{suffix}.type", self.env)

        company = self.env.company
        other_company = self.env["res.company"].create({"name": "Other catalog company"})
        operator = new_test_user(
            self.env, login="transport_catalog_operator",
            groups="transport.group_transport_operations", company_id=company.id,
        )
        event_type = self.env["tms.event.type"]
        shared, own, other = event_type.create([
            {"name": "Shared arrival", "code": "catalog_arrival", "company_id": False},
            {"name": "Company arrival", "code": "catalog_arrival", "company_id": company.id},
            {"name": "Other arrival", "code": "catalog_arrival", "company_id": other_company.id},
        ])
        visible = event_type.with_user(operator).search([("id", "in", (shared | own | other).ids)])
        self.assertEqual(set(visible.ids), {shared.id, own.id})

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
        self.assertEqual(order.trip_ids._name, "tms.trip")
        self.assertNotIn("transport.trip", self.env)
        self.assertEqual(order.trip_ids.stop_ids.sorted("sequence").mapped("location_id"), self.origin | self.destination)

    def test_shared_trip_registry_keeps_board_scoped_to_operational_orders(self):
        self.assertNotIn("transport.trip", self.env)
        order = self._new_order()
        order.action_plan()
        trip_model = self.env["tms.trip"]
        board_domain = literal_eval(self.env.ref("transport.transport_trip_dispatch_board_action").domain)
        self.assertIn(order.trip_ids, trip_model.search(board_domain))
        if "service_order_ids" in trip_model._fields:
            historical = trip_model.create({
                "origin_id": self.customer.id, "destination_id": self.customer.id,
                "planned_departure": order.trip_ids.planned_start,
                "planned_arrival": order.trip_ids.planned_start + timedelta(hours=1),
            })
            self.assertTrue(historical.is_legacy_trip)
            self.assertEqual(historical.planned_start, historical.planned_departure)
            self.assertNotIn(historical, trip_model.search(board_domain))

    def test_native_execution_uses_shared_models(self):
        """COMP-001: Native execution uses shared records and updates the stop."""
        for model in ("event", "incident", "pod"):
            self.assertNotIn(f"transport.{model}", self.env)
        order = self._new_order()
        order.action_plan()
        operator = new_test_user(
            self.env, login="shared_execution_operator",
            groups="base.group_user,transport.group_transport_operations", company_id=order.company_id.id,
        )
        trip = order.trip_ids
        stop = order.stop_ids[:1]
        event_type = self.env["tms.event.type"].create({
            "name": "Test arrival", "code": "TEST_ARRIVAL", "stop_effect": "arrival",
        })
        event = self.env["tms.event"].with_user(operator).create({
            "order_id": order.id, "trip_id": trip.id, "stop_id": stop.id,
            "event_type_id": event_type.id,
        })
        incident_type = self.env["tms.incident.type"].create({
            "name": "Test delay", "code": "TEST_DELAY",
        })
        incident = self.env["tms.incident"].with_user(operator).create({
            "order_id": order.id, "trip_id": trip.id, "incident_type_id": incident_type.id,
            "description": "Test delay",
        })
        self.assertEqual(order.event_ids, event)
        self.assertEqual(order.incident_ids, incident)
        self.assertEqual(stop.actual_arrival, event.actual_datetime)
        self.assertEqual(event.company_id, order.company_id)

    def test_route_change_only_updates_unexecuted_endpoints(self):
        order = self._new_order()
        order.action_plan()
        order.origin_location_id = self.alternate_origin

        self.assertEqual(order.trip_ids.stop_ids.sorted("sequence")[:1].location_id, self.alternate_origin)

    def test_legacy_partner_endpoints_are_materialized_as_locations(self):
        order = self.env["tms.order"].create({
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

    def test_board_distinguishes_delivery_performance_from_pod_closure(self):
        """COMP-002: Closing a delivered trip requires accepted proof with evidence."""
        for offset, expected in ((-1, "late"), (1, "on_time")):
            with self.subTest(performance=expected):
                now = fields.Datetime.now()
                driver = self.env["res.partner"].search([("vat", "!=", False)], limit=1)
                order = self._new_order()
                order.write({
                    "execution_mode": "subcontracted", "carrier_id": self.customer.id,
                    "external_driver_id": (driver or self.customer).id,
                    "external_vehicle_plate": "ABC-1234",
                    "planned_start": now - timedelta(hours=2),
                    "planned_end": now + timedelta(hours=offset),
                })
                if not order.external_driver_id.vat:
                    order.external_driver_id.with_context(no_vat_validation=True).vat = "DRIVER-TEST-ID"
                order.action_plan()
                trip = order.trip_ids
                trip.action_assign()
                trip.action_start_execution()
                trip.action_deliver()

                self.assertTrue(trip.actual_delivery_at)
                self.assertEqual(trip.delivery_performance, expected)
                self.assertEqual(trip.pending_pod_count, 1)
                self.assertFalse(trip.actual_end)
                with self.assertRaises(ValidationError):
                    trip.action_complete()

                evidence = self.env["ir.attachment"].create({
                    "name": "Delivery evidence", "raw": b"test delivery evidence",
                })
                proof_values = {
                    "order_id": order.id, "trip_id": trip.id, "receiver_name": "Test receiver",
                }
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    self.env["tms.pod"].create(dict(proof_values, state="accepted"))
                proof = self.env["tms.pod"].create(dict(
                    proof_values, attachment_ids=[Command.link(evidence.id)],
                ))
                with self.assertRaises(ValidationError):
                    trip.action_complete()
                proof.state = "accepted"
                self.assertEqual(trip.pending_pod_count, 0)
                delivered_at = trip.actual_delivery_at
                trip.action_complete()
                self.assertGreaterEqual(trip.actual_end, delivered_at)
                self.assertEqual(trip.actual_delivery_at, delivered_at)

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
