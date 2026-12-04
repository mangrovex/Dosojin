from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestProviderService(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.email = "responsable-tms09@example.test"
        cls.branch = cls.env["tms.branch"].create(
            {"name": "Guayaquil TMS-09", "code": "GYE-TMS09"}
        )
        cls.customer = cls.env["res.partner"].create({"name": "Cliente TMS-09"})
        cls.origin = cls.env["res.partner"].create({"name": "Origen TMS-09"})
        cls.destination = cls.env["res.partner"].create(
            {"name": "Destino TMS-09"}
        )
        request_record = cls.env["tms.service.request"].create(
            {
                "branch_id": cls.branch.id,
                "partner_id": cls.customer.id,
                "account_manager_id": cls.env.user.id,
            }
        )
        cls.order = cls.env["sale.order"].create(
            {
                "request_id": request_record.id,
                "branch_id": cls.branch.id,
                "partner_id": cls.customer.id,
                "operation_type": "distribution",
                "cargo_mode": "fcl",
                "service_type": "dedicated",
                "origin_id": cls.origin.id,
                "destination_id": cls.destination.id,
                "planned_start": "2026-10-10 08:00:00",
                "planned_end": "2026-10-10 18:00:00",
                "sale_amount": 600,
                "estimated_cost": 350,
            }
        )
        cls.order.action_quote()
        cls.order.action_confirm()
        cls.order.action_plan()
        partner = cls.env["res.partner"].create(
            {
                "name": "Proveedor TMS-09",
                "email": "proveedor-tms09@example.test",
                "supplier_rank": 1,
            }
        )
        carrier = cls.env["tms.carrier.profile"].create(
            {
                "partner_id": partner.id,
                "tax_id_verified": True,
                "authorized_cargo_modes": "fcl",
            }
        )
        carrier.action_approve()
        cls.provider_order = cls.order.action_assign_provider(carrier)
        cls.provider_order.provider_work_order_reference = "OT-TMS09-001"
        cls.provider_order.action_accept()
        brand = cls.env["fleet.vehicle.model.brand"].create(
            {"name": "Marca TMS-09"}
        )
        vehicle_model = cls.env["fleet.vehicle.model"].create(
            {"name": "Camión TMS-09", "brand_id": brand.id}
        )
        fleet_vehicle = cls.env["fleet.vehicle"].create(
            {"model_id": vehicle_model.id, "license_plate": "TMS-0901"}
        )
        vehicle = cls.env["tms.carrier.vehicle"].create(
            {
                "carrier_profile_id": carrier.id,
                "vehicle_id": fleet_vehicle.id,
                "enabled": True,
                "authorization_expiry": "2027-12-31",
            }
        )
        driver_partner = cls.env["res.partner"].create(
            {"name": "Conductor TMS-09"}
        )
        driver = cls.env["tms.carrier.driver"].create(
            {
                "name": "Conductor TMS-09",
                "carrier_profile_id": carrier.id,
                "partner_id": driver_partner.id,
                "license_number": "LIC-TMS09",
                "license_expiry": "2027-12-31",
                "enabled": True,
            }
        )
        cls.assignment = cls.provider_order.action_assign_resources(
            vehicle, driver
        )
        cls.provider_order.action_mark_documentation_not_required()

    def test_service_requires_operational_resource_registration(self):
        with self.assertRaises(ValidationError):
            self.provider_order.action_start_provider_service()

    def test_provider_executes_service_and_submits_signed_pod(self):
        self.assignment.action_register_in_tms()
        self.provider_order.action_start_provider_service()
        signature = self.env["ir.attachment"].create(
            {
                "name": "firma-entrega.png",
                "raw": b"FIRMA",
                "res_model": self.provider_order._name,
                "res_id": self.provider_order.id,
            }
        )

        pod = self.provider_order.action_complete_provider_service(
            receiver_name="Ana Torres",
            receiver_document="0912345678",
            signature_attachment=signature,
            observations="Entrega conforme.",
        )

        self.assertEqual(self.provider_order.execution_state, "completed")
        self.assertEqual(self.provider_order.completion_pod_id, pod)
        self.assertEqual(pod.state, "validated")
        self.assertEqual(self.order.tms_state, "completed")
        self.assertEqual(self.assignment.trip_id.state, "completed")
        event_codes = self.env["tms.event"].search(
            [("service_order_id", "=", self.order.id)]
        ).mapped("event_type_id.code")
        self.assertIn("in_transit", event_codes)
        self.assertIn("delivered", event_codes)
        self.assertIn("pod_received", event_codes)
        self.assertIn("completed", event_codes)

    def test_completion_waits_for_post_service_documents(self):
        self.assignment.action_register_in_tms()
        self.provider_order.action_start_provider_service()
        signature = self.env["ir.attachment"].create(
            {
                "name": "acta-firmada.pdf",
                "raw": b"PDF",
                "res_model": self.provider_order._name,
                "res_id": self.provider_order.id,
            }
        )

        self.provider_order.action_complete_provider_service(
            receiver_name="Luis Mora",
            receiver_document="0999999999",
            signature_attachment=signature,
            pending_document_count=1,
        )

        self.assertEqual(
            self.provider_order.execution_state,
            "documentation_pending",
        )
        self.assertEqual(self.provider_order.documentation_state, "pending")
        self.assertEqual(
            self.provider_order.document_reception_state,
            "incomplete",
        )
