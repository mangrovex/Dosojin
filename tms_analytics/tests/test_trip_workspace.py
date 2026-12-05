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
