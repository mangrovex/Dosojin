from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestDockAndYard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.facility = cls.env["res.partner"].create({"name": "Centro logístico"})
        cls.branch = cls.env["tms.branch"].create({"name": "Patio GYE", "code": "YARD-GYE"})
        cls.order = cls.env["sale.order"].create({
            "branch_id": cls.branch.id, "partner_id": cls.facility.id,
            "operation_type": "distribution", "cargo_mode": "loose",
            "service_type": "dedicated", "origin_id": cls.facility.id,
            "destination_id": cls.facility.id,
            "planned_start": "2026-08-15 08:00:00",
            "planned_end": "2026-08-15 18:00:00",
        })
        cls.trip = cls.env["tms.trip"].create({
            "service_order_ids": [(6, 0, cls.order.ids)],
            "origin_id": cls.facility.id, "destination_id": cls.facility.id,
            "planned_departure": "2026-08-15 08:00:00",
            "planned_arrival": "2026-08-15 18:00:00",
        })
        cls.dock = cls.env["tms.dock"].create({
            "name": "Muelle 1", "facility_id": cls.facility.id, "capacity": 1,
        })

    def _appointment(self, start="2026-08-15 09:00:00", end="2026-08-15 10:00:00"):
        return self.env["tms.dock.appointment"].create({
            "dock_id": self.dock.id, "trip_id": self.trip.id,
            "appointment_type": "delivery", "scheduled_start": start,
            "scheduled_end": end,
        })

    def test_capacity_prevents_overbooking(self):
        self._appointment()
        with self.assertRaises(ValidationError):
            self._appointment("2026-08-15 09:30:00", "2026-08-15 10:30:00")

    def test_gate_to_dock_flow(self):
        appointment = self._appointment()
        appointment.action_confirm()
        appointment.action_check_in()
        visit = self.env["tms.yard.visit"].create({
            "appointment_id": appointment.id, "yard_location": "Fila A-01",
        })
        visit.action_dock()
        self.assertEqual(appointment.state, "at_dock")
        visit.action_depart()
        self.assertEqual(appointment.state, "completed")
        self.assertEqual(visit.state, "departed")
