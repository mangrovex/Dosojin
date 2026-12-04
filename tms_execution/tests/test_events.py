from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestTmsEvents(TransactionCase):
    def test_confirmed_event_is_immutable(self):
        partner = self.env["res.partner"].create({"name": "Terminal Portuario"})
        branch = self.env["tms.branch"].create({"name": "Puerto", "code": "PTO"})
        order = self.env["sale.order"].create({
            "branch_id": branch.id, "partner_id": partner.id, "operation_type": "import",
            "cargo_mode": "fcl", "service_type": "dedicated", "origin_id": partner.id,
            "destination_id": partner.id, "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })
        trip = self.env["tms.trip"].create({
            "service_order_ids": [(6, 0, order.ids)], "origin_id": partner.id,
            "destination_id": partner.id, "planned_departure": "2026-08-01 08:00:00",
            "planned_arrival": "2026-08-01 18:00:00",
        })
        event = self.env["tms.event"].create({
            "trip_id": trip.id, "service_order_id": order.id,
            "event_type_id": self.env.ref("tms_execution.event_checkpoint").id,
        })
        with self.assertRaises(UserError):
            event.write({"latitude": -2.1})
        with self.assertRaises(UserError):
            event.unlink()
