from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class TestTransportOperationalFlow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Reuse valid localized master data: this database requires additional
        # partner fields (for example ``tipo_persona``) outside the TMS scope.
        partners = cls.env["res.partner"].search([], limit=3)
        cls.customer = partners[0]
        cls.origin = cls.env["transport.location"].create({"name": "Port terminal", "location_type": "port"})
        cls.destination = cls.env["transport.location"].create({"name": "Customer plant", "location_type": "customer_site"})
        cls.service = cls.env["product.product"].search([("type", "=", "service")], limit=1) or cls.env["product.product"].create({
            "name": "Transport Test Service", "type": "service",
        })
        cls.rule = cls.env["transport.standby.rule"].create({
            "name": "Default port standby", "free_time_hours": 2.0,
            "stop_kind": "port", "product_id": cls.service.id, "price_per_hour": 25.0,
        })

    def _new_order(self, operation_kind="import", transport_mode="fcl"):
        return self.env["transport.order"].create({
            "customer_id": self.customer.id, "operation_kind": operation_kind,
            "transport_mode": transport_mode, "movement_type": "loaded_transport",
            "planned_start": fields.Datetime.now(),
            "service_line_ids": [(0, 0, {"product_id": self.service.id, "description": self.service.name, "quantity": 1.0, "product_uom_id": self.service.uom_id.id, "price_unit": 100.0})],
            "stop_ids": [
                (0, 0, {"sequence": 10, "name": "Port", "location_id": self.origin.id, "stop_kind": "port"}),
                (0, 0, {"sequence": 20, "name": "Plant", "location_id": self.destination.id, "stop_kind": "plant"}),
            ],
        })

    def test_direct_fcl_lcl_single_trip_and_standby_charge(self):
        direct_import = self._new_order("import", "fcl")
        self.assertEqual(direct_import.operation_origin, "direct")
        self.assertTrue(direct_import.service_line_ids)
        self.assertEqual(direct_import.service_line_ids.product_id, self.service)
        direct_import.action_plan()
        first_trip = direct_import.trip_ids
        direct_import.action_create_trip()
        self.assertEqual(direct_import.trip_ids, first_trip)
        stop = direct_import.stop_ids.filtered(lambda record: record.stop_kind == "port")
        stop.write({
            "trip_id": first_trip.id, "standby_rule_id": self.rule.id, "free_time_hours": 2.0,
            "actual_service_start": fields.Datetime.now(),
            "actual_service_end": fields.Datetime.now() + timedelta(hours=5),
        })
        self.assertEqual(stop.standby_actual_hours, 5.0)
        self.assertEqual(stop.standby_excess_hours, 3.0)
        stop.action_propose_standby_charge()
        charge = stop.standby_charge_ids
        self.assertEqual(charge.quantity, 3.0)
        self.assertEqual(charge.state, "proposed")
        self.assertEqual(self._new_order("export", "fcl").operation_kind, "export")
        self.assertEqual(self._new_order("import", "lcl").transport_mode, "lcl")

    def test_standby_without_excess_and_manual_audit(self):
        order = self._new_order()
        stop = order.stop_ids[:1]
        now = fields.Datetime.now()
        stop.write({
            "actual_service_start": now, "actual_service_end": now + timedelta(hours=2),
            "free_time_hours": 2.0,
        })
        self.assertEqual(stop.standby_excess_hours, 0.0)
        stop.write({
            "standby_manual_override": True, "standby_manual_hours": 1.0,
            "standby_adjustment_reason": "Customer-approved adjustment",
        })
        self.assertEqual(stop.standby_excess_hours, 1.0)
