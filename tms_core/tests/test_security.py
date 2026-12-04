from odoo.tests.common import TransactionCase


class TestTmsSecurity(TransactionCase):
    def test_all_critical_models_have_company(self):
        for model_name in ("tms.service.request", "sale.order", "tms.integration.outbox"):
            self.assertIn("company_id", self.env[model_name]._fields)
