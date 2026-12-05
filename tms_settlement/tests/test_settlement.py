from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTmsSettlement(TransactionCase):
    def test_settlement_requires_approved_freight_audit(self):
        partner = self.env["res.partner"].create({"name": "Transportista Liquidación"})
        branch = self.env["tms.branch"].create({"name": "Liquidación", "code": "LIQ"})
        order = self.env["sale.order"].create({
            "branch_id": branch.id, "partner_id": partner.id, "operation_type": "distribution",
            "cargo_mode": "loose", "service_type": "dedicated", "origin_id": partner.id,
            "destination_id": partner.id, "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })
        profile = self.env["tms.carrier.profile"].create({"partner_id": partner.id})
        trip = self.env["tms.trip"].create({
            "service_order_ids": [(6, 0, order.ids)], "carrier_profile_id": profile.id,
            "origin_id": partner.id, "destination_id": partner.id,
            "planned_departure": "2026-08-01 08:00:00",
            "planned_arrival": "2026-08-01 18:00:00",
        })
        audit = self.env["tms.freight.audit"].create({
            "service_order_id": order.id, "trip_id": trip.id, "carrier_id": profile.id,
        })
        settlement = self.env["tms.settlement"].create({
            "service_order_id": order.id, "trip_id": trip.id,
            "carrier_id": profile.id, "freight_audit_id": audit.id,
            "line_ids": [(0, 0, {
                "concept_type": "contracted", "name": "Flete contratado", "amount": 500,
            })],
        })
        with self.assertRaises(ValidationError):
            settlement.action_approve()
        audit.state = "approved"
        settlement.action_approve()
        self.assertEqual(settlement.amount_total, 500)
