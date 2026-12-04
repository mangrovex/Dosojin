from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTmsTrip(TransactionCase):
    def test_identifies_own_fleet_resources(self):
        partner = self.env["res.partner"].create({"name": "Base Farletza"})
        employee = self.env["hr.employee"].create({"name": "Chofer propio"})
        driver = self.env["tms.carrier.driver"].create({
            "name": "Chofer propio",
            "employee_id": employee.id,
            "license_number": "OWN-001",
            "license_expiry": "2027-12-31",
        })
        brand = self.env["fleet.vehicle.model.brand"].create({"name": "Marca propia"})
        vehicle_model = self.env["fleet.vehicle.model"].create({
            "name": "Camión propio", "brand_id": brand.id,
        })
        vehicle = self.env["fleet.vehicle"].create({
            "model_id": vehicle_model.id, "license_plate": "FZT-0001",
        })
        trip = self.env["tms.trip"].create({
            "origin_id": partner.id,
            "destination_id": partner.id,
            "planned_departure": "2026-08-01 08:00:00",
            "planned_arrival": "2026-08-01 18:00:00",
            "vehicle_id": vehicle.id,
            "driver_id": driver.id,
        })

        self.assertEqual(trip.resource_source, "own")

    def test_capacity_blocks_unapproved_overload(self):
        partner = self.env["res.partner"].create({"name": "Centro Logístico Durán"})
        trip = self.env["tms.trip"].create({
            "origin_id": partner.id, "destination_id": partner.id,
            "planned_departure": "2026-08-01 08:00:00",
            "planned_arrival": "2026-08-01 18:00:00",
            "weight_capacity": 100,
        })
        branch = self.env["tms.branch"].create({"name": "Durán", "code": "DUR"})
        order = self.env["sale.order"].create({
            "branch_id": branch.id, "partner_id": partner.id, "operation_type": "distribution",
            "cargo_mode": "loose", "service_type": "dedicated", "origin_id": partner.id,
            "destination_id": partner.id, "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
        })
        with self.assertRaises(ValidationError):
            self.env["tms.load"].create({
                "name": "Carga consolidada", "trip_id": trip.id,
                "line_ids": [(0, 0, {
                    "service_order_id": order.id, "description": "Pallets", "weight": 120,
                })],
            })
