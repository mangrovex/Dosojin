from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTransportCompliance(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Cliente refrigerado"})
        cls.branch = cls.env["tms.branch"].create({"name": "Frío GYE", "code": "COLD-GYE"})
        cls.order = cls.env["sale.order"].create({
            "branch_id": cls.branch.id, "partner_id": cls.partner.id,
            "operation_type": "distribution", "cargo_mode": "loose",
            "service_type": "dedicated", "origin_id": cls.partner.id,
            "destination_id": cls.partner.id,
            "planned_start": "2026-08-15 08:00:00",
            "planned_end": "2026-08-15 18:00:00",
            "temperature_controlled": True,
            "minimum_temperature": 2,
            "maximum_temperature": 8,
        })
        cls.trip = cls.env["tms.trip"].create({
            "service_order_ids": [(6, 0, cls.order.ids)],
            "origin_id": cls.partner.id, "destination_id": cls.partner.id,
            "planned_departure": "2026-08-15 08:00:00",
            "planned_arrival": "2026-08-15 18:00:00",
        })

    def test_controlled_load_requires_document(self):
        with self.assertRaises(ValidationError):
            self.order.check_transport_compliance()
        attachment = self.env["ir.attachment"].create({
            "name": "protocolo-frio.pdf", "raw": b"Test",
        })
        self.order.compliance_document_ids = [(4, attachment.id)]
        self.assertTrue(self.order.check_transport_compliance())

    def test_temperature_excursion_creates_incident(self):
        log = self.env["tms.temperature.log"].create({
            "service_order_id": self.order.id,
            "trip_id": self.trip.id,
            "temperature": 11,
            "source": "sensor",
        })
        self.assertTrue(log.is_excursion)
        self.assertEqual(self.order.temperature_excursion_count, 1)
        self.assertEqual(
            self.env["tms.incident"].search_count([
                ("service_order_id", "=", self.order.id),
                ("incident_type_id.code", "=", "TEMP_EXCURSION"),
            ]),
            1,
        )
