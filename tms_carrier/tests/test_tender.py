from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTmsCarrier(TransactionCase):
    def test_expired_driver_is_blocked(self):
        partner = self.env["res.partner"].create({"name": "Conductor Externo"})
        driver = self.env["tms.carrier.driver"].create({
            "name": "Luis Mendoza", "partner_id": partner.id, "license_number": "LIC-001",
            "license_expiry": fields.Date.context_today(self) - timedelta(days=1),
        })
        with self.assertRaises(ValidationError):
            driver.check_eligible()
