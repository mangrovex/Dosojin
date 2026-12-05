from odoo.tests.common import TransactionCase


class TestTmsFreightAudit(TransactionCase):
    def test_missing_pod_is_material_discrepancy(self):
        partner = self.env["res.partner"].create({"name": "Transportes Auditados"})
        branch = self.env["tms.branch"].create({"name": "Auditoría", "code": "AUD"})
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
            "approved_amount": 500,
        })
        audit.action_run_audit()
        self.assertEqual(audit.state, "review_required")
        self.assertEqual(audit.material_discrepancy_count, 1)
