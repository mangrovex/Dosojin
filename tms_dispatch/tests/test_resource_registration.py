from odoo.tests.common import TransactionCase


class TestResourceRegistration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.email = "responsable-tms07@example.test"
        cls.branch = cls.env["tms.branch"].create(
            {"name": "Guayaquil TMS-07", "code": "GYE-TMS07"}
        )
        cls.customer = cls.env["res.partner"].create({"name": "Cliente TMS-07"})
        cls.origin = cls.env["res.partner"].create({"name": "Origen TMS-07"})
        cls.destination = cls.env["res.partner"].create(
            {"name": "Destino TMS-07"}
        )
        cls.request_record = cls.env["tms.service.request"].create(
            {
                "branch_id": cls.branch.id,
                "partner_id": cls.customer.id,
                "account_manager_id": cls.env.user.id,
            }
        )
        provider_partner = cls.env["res.partner"].create(
            {
                "name": "Proveedor TMS-07",
                "email": "proveedor-tms07@example.test",
                "supplier_rank": 1,
            }
        )
        cls.carrier = cls.env["tms.carrier.profile"].create(
            {
                "partner_id": provider_partner.id,
                "tax_id_verified": True,
                "authorized_cargo_modes": "fcl",
            }
        )
        cls.carrier.action_approve()

    def _service_order(self, suffix, is_transport=True, hour=8):
        order = self.env["sale.order"].create(
            {
                "request_id": self.request_record.id,
                "branch_id": self.branch.id,
                "partner_id": self.customer.id,
                "operation_type": "distribution",
                "cargo_mode": "fcl",
                "service_type": "dedicated",
                "is_transport_service": is_transport,
                "origin_id": self.origin.id,
                "destination_id": self.destination.id,
                "planned_start": f"2026-09-10 {hour:02d}:00:00",
                "planned_end": f"2026-09-10 {hour + 4:02d}:00:00",
                "sale_amount": 500,
                "estimated_cost": 300,
            }
        )
        order.action_quote()
        order.action_confirm()
        order.action_plan()
        provider_order = order.action_assign_provider(self.carrier)
        provider_order.provider_work_order_reference = f"OT-TMS07-{suffix}"
        provider_order.action_accept()
        vehicle, driver = self._resources(suffix)
        assignment = provider_order.action_assign_resources(vehicle, driver)
        return order, provider_order, assignment

    def _resources(self, suffix):
        brand = self.env["fleet.vehicle.model.brand"].create(
            {"name": f"Marca TMS-07 {suffix}"}
        )
        vehicle_model = self.env["fleet.vehicle.model"].create(
            {"name": f"Camión TMS-07 {suffix}", "brand_id": brand.id}
        )
        fleet_vehicle = self.env["fleet.vehicle"].create(
            {
                "model_id": vehicle_model.id,
                "license_plate": f"TMS07-{suffix}",
            }
        )
        vehicle = self.env["tms.carrier.vehicle"].create(
            {
                "carrier_profile_id": self.carrier.id,
                "vehicle_id": fleet_vehicle.id,
                "enabled": True,
                "authorization_expiry": "2027-12-31",
                "weight_capacity": 10000,
                "volume_capacity": 40,
            }
        )
        driver_partner = self.env["res.partner"].create(
            {"name": f"Conductor TMS-07 {suffix}"}
        )
        driver = self.env["tms.carrier.driver"].create(
            {
                "name": f"Conductor TMS-07 {suffix}",
                "carrier_profile_id": self.carrier.id,
                "partner_id": driver_partner.id,
                "license_number": f"LIC-TMS07-{suffix}",
                "license_expiry": "2027-12-31",
                "enabled": True,
            }
        )
        return vehicle, driver

    def test_registers_provider_resources_and_generates_transport_guide(self):
        order, provider_order, assignment = self._service_order("01")

        assignment.action_register_in_tms()

        self.assertEqual(assignment.operations_state, "registered")
        self.assertEqual(assignment.registered_by_id, self.env.user)
        self.assertTrue(assignment.registered_at)
        self.assertEqual(assignment.trip_id.state, "assigned")
        self.assertEqual(assignment.trip_id.resource_source, "external")
        self.assertEqual(assignment.operational_assignment_id.state, "validated")
        self.assertEqual(provider_order.operational_trip_id, assignment.trip_id)
        self.assertEqual(assignment.transport_guide_id.service_order_id, order)
        self.assertEqual(
            assignment.transport_guide_id.action_print()["type"],
            "ir.actions.report",
        )

    def test_waits_for_all_request_services_before_generating_guides(self):
        _first_order, _first_provider_order, first = self._service_order(
            "02", hour=8
        )
        _second_order, _second_provider_order, second = self._service_order(
            "03", hour=14
        )

        first.action_register_in_tms()
        self.assertFalse(first.transport_guide_id)

        second.action_register_in_tms()
        self.assertTrue(first.transport_guide_id)
        self.assertTrue(second.transport_guide_id)

    def test_non_transport_service_does_not_generate_guide(self):
        _order, _provider_order, assignment = self._service_order(
            "04", is_transport=False
        )

        assignment.action_register_in_tms()

        self.assertEqual(assignment.operations_state, "registered")
        self.assertFalse(assignment.transport_guide_id)
