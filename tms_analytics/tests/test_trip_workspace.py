from odoo import Command
from odoo.tests.common import TransactionCase


class TestTripWorkspace(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.origin = cls.env["res.partner"].create({"name": "Origen Workspace"})
        cls.destination = cls.env["res.partner"].create({"name": "Destino Workspace"})
        provider = cls.env["res.partner"].create({"name": "Proveedor Workspace"})
        cls.carrier = cls.env["tms.carrier.profile"].create({
            "partner_id": provider.id,
        })
        cls.scheduled = cls.env["tms.trip"].create({
            "origin_id": cls.origin.id,
            "destination_id": cls.destination.id,
            "planned_departure": "2026-09-01 08:00:00",
            "planned_arrival": "2026-09-01 12:00:00",
            "state": "planned",
        })
        cls.running = cls.env["tms.trip"].create({
            "origin_id": cls.origin.id,
            "destination_id": cls.destination.id,
            "planned_departure": "2026-09-02 08:00:00",
            "planned_arrival": "2026-09-02 12:00:00",
            "state": "in_transit",
            "carrier_profile_id": cls.carrier.id,
        })
        cls.completed = cls.env["tms.trip"].create({
            "origin_id": cls.origin.id,
            "destination_id": cls.destination.id,
            "planned_departure": "2026-08-01 08:00:00",
            "planned_arrival": "2026-08-01 12:00:00",
            "actual_departure": "2026-08-01 08:10:00",
            "actual_arrival": "2026-08-01 11:50:00",
            "state": "completed",
        })
        cls.delayed = cls.env["tms.trip"].create({
            "origin_id": cls.origin.id,
            "destination_id": cls.destination.id,
            "planned_departure": "2026-08-04 08:00:00",
            "planned_arrival": "2026-08-04 12:00:00",
            "state": "planned",
        })

    def test_workspace_groups_trip_states(self):
        result = self.env["tms.analytics.service"].trip_workspace({})

        self.assertGreaterEqual(result["kpis"]["scheduled"], 1)
        self.assertGreaterEqual(result["kpis"]["running"], 1)
        self.assertGreaterEqual(result["kpis"]["completed"], 1)
        rows = {row["id"]: row for row in result["rows"]}
        self.assertEqual(rows[self.running.id]["resource_source"], "external")
        self.assertEqual(rows[self.running.id]["carrier"], "Proveedor Workspace")

    def test_workspace_filters_resource_source_and_state(self):
        result = self.env["tms.analytics.service"].trip_workspace({
            "state_group": "running",
            "resource_source": "external",
        })

        self.assertIn(self.running.id, [row["id"] for row in result["rows"]])
        self.assertNotIn(self.scheduled.id, [row["id"] for row in result["rows"]])

    def test_workspace_filters_delayed_trips(self):
        result = self.env["tms.analytics.service"].trip_workspace({"delayed": True})

        row_ids = [row["id"] for row in result["rows"]]
        self.assertIn(self.delayed.id, row_ids)
        self.assertNotIn(self.completed.id, row_ids)
        self.assertEqual(result["count"], len(row_ids))

    def _new_native_trip(self):
        carrier = self.carrier.partner_id
        product = self.env["product.product"].create({"name": "Workspace transport", "type": "service"})
        order = self.env["tms.order"].create({
            "customer_id": self.destination.id,
            "operation_kind": "import",
            "transport_mode": "fcl",
            "service_line_ids": [Command.create({
                "product_id": product.id, "description": product.name,
                "quantity": 1, "product_uom_id": product.uom_id.id,
            })],
            "origin_partner_id": self.origin.id,
            "destination_partner_id": self.destination.id,
            "execution_mode": "subcontracted",
            "carrier_id": carrier.id,
            "planned_start": "2026-09-02 08:00:00",
            "planned_end": "2026-09-02 12:00:00",
        })
        order.action_plan()
        return order.trip_ids

    def test_workspace_filters_both_flows_by_carrier_partner(self):
        """COMP-004: One carrier option finds both flows and selects their forms."""
        trip = self._new_native_trip()
        carrier = self.carrier.partner_id
        workspace = self.env["tms.analytics.service"].trip_workspace({
            "carrier_partner_id": carrier.id,
            "resource_source": "external",
        })
        rows = {row["id"]: row for row in workspace["rows"]}
        self.assertEqual(rows[trip.id]["form_view_id"], self.env.ref("transport.transport_trip_view_form").id)
        self.assertEqual(rows[self.running.id]["form_view_id"], self.env.ref("tms_dispatch.view_trip_form").id)
        self.assertEqual([item["id"] for item in workspace["options"]["carriers"]].count(carrier.id), 1)

    def test_delivered_trip_awaiting_pod_is_not_overdue(self):
        """COMP-005: A recorded delivery stays visible with its pending POD."""
        trip = self._new_native_trip()
        trip.with_context(transport_state_transition=True).write({
            "state": "delivered",
            "planned_end": "2026-09-02 12:00:00",
            "actual_delivery_at": "2026-09-02 13:00:00",
        })
        analytics = self.env["tms.analytics.service"]
        row = analytics._trip_workspace_row(trip, trip.actual_delivery_at)
        self.assertEqual(row["actual_arrival"], "2026-09-02 13:00:00")
        self.assertEqual(row["pending_pod_count"], 1)
        self.assertFalse(row["delayed"])
        self.assertNotIn(trip, self.env["tms.trip"].search(
            analytics._trip_workspace_domain({"delayed": True}),
        ))
