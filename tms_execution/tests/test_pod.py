from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTmsPod(TransactionCase):
    def test_complete_delivery_requires_signature(self):
        partner = self.env["res.partner"].create({"name": "Consignatario Nacional"})
        branch = self.env["tms.branch"].create({"name": "Nacional", "code": "NAC"})
        order = self.env["sale.order"].create({
            "branch_id": branch.id, "partner_id": partner.id, "operation_type": "distribution",
            "cargo_mode": "loose", "service_type": "dedicated", "origin_id": partner.id,
            "destination_id": partner.id, "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })
        trip = self.env["tms.trip"].create({
            "service_order_ids": [(6, 0, order.ids)], "origin_id": partner.id,
            "destination_id": partner.id, "planned_departure": "2026-08-01 08:00:00",
            "planned_arrival": "2026-08-01 18:00:00",
        })
        pod = self.env["tms.pod"].create({
            "name": "POD Nacional", "trip_id": trip.id, "service_order_id": order.id,
            "receiver_name": "Ana Torres", "receiver_document": "0912345678",
            "delivery_result": "complete",
        })
        with self.assertRaises(ValidationError):
            pod.action_validate()
