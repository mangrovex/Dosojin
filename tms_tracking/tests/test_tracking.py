from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTmsTracking(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Cliente tracking"})
        cls.branch = cls.env["tms.branch"].create({"name": "Guayaquil", "code": "GYE-TRK"})
        cls.order = cls.env["sale.order"].create({
            "branch_id": cls.branch.id,
            "partner_id": cls.partner.id,
            "operation_type": "distribution",
            "cargo_mode": "loose",
            "service_type": "dedicated",
            "origin_id": cls.partner.id,
            "destination_id": cls.partner.id,
            "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })

    def test_public_token_and_last_gps_position(self):
        self.assertTrue(self.order.tracking_token)
        first_token = self.order.tracking_token
        self.env["tms.gps.position"].create({
            "service_order_id": self.order.id,
            "recorded_at": "2026-08-01 10:00:00",
            "latitude": -2.170998,
            "longitude": -79.922359,
            "speed": 45,
            "source": "device",
        })
        latest = self.env["tms.gps.position"].create({
            "service_order_id": self.order.id,
            "recorded_at": "2026-08-01 11:00:00",
            "latitude": -2.180000,
            "longitude": -79.910000,
            "source": "device",
        })
        self.assertEqual(self.order.last_gps_position_id, latest)
        self.order.action_regenerate_tracking_token()
        self.assertNotEqual(first_token, self.order.tracking_token)

    def test_eta_snapshot_updates_eta_and_creates_alert(self):
        snapshot = self.env["tms.eta.snapshot"].create({
            "service_order_id": self.order.id,
            "eta": "2026-08-01 20:30:00",
            "source": "gps",
        })
        self.assertEqual(self.order.tracking_eta, snapshot.eta)
        self.assertEqual(self.order.tracking_delay_minutes, 150)
        alert = self.order.delay_alert_ids
        self.assertEqual(len(alert), 1)
        self.assertEqual(alert.severity, "critical")

    def test_invalid_gps_coordinates_are_rejected(self):
        with self.assertRaises(ValidationError):
            self.env["tms.gps.position"].create({
                "service_order_id": self.order.id,
                "latitude": -91,
                "longitude": -79,
            })
