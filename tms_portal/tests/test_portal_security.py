from odoo.tests.common import TransactionCase


class TestTmsPortalSecurity(TransactionCase):
    def test_portal_rules_are_partner_based(self):
        rule = self.env.ref("tms_portal.rule_service_order_portal_v2")
        self.assertIn("commercial_partner_id", rule.domain)

        carrier_rule = self.env.ref(
            "tms_portal.rule_carrier_service_order_portal_v2"
        )
        self.assertIn("provider_id.commercial_partner_id", carrier_rule.domain)

        vehicle_rule = self.env.ref("tms_portal.rule_carrier_vehicle_portal_v2")
        self.assertIn(
            "carrier_profile_id.partner_id.commercial_partner_id",
            vehicle_rule.domain,
        )

        document_rule = self.env.ref(
            "tms_portal.rule_carrier_service_document_portal_v2"
        )
        self.assertIn("provider_id.commercial_partner_id", document_rule.domain)
