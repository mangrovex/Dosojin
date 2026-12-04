from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestTmsServiceRegistration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["tms.branch"].create(
            {"name": "Guayaquil TMS-02", "code": "GYE-TMS02"}
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Cliente BPM TMS-02"}
        )
        cls.origin = cls.env["res.partner"].create({"name": "Puerto de Guayaquil"})
        cls.destination = cls.env["res.partner"].create({"name": "Bodega Quito"})

    def _request(self):
        return self.env["tms.service.request"].create(
            {
                "branch_id": self.branch.id,
                "partner_id": self.customer.id,
                "account_manager_id": self.env.user.id,
                "state": "draft",
            }
        )

    def _service_values(self, request_record, **overrides):
        values = {
            "request_id": request_record.id,
            "operation_type": "import",
            "cargo_mode": "fcl",
            "service_type": "dedicated",
            "origin_id": self.origin.id,
            "destination_id": self.destination.id,
            "planned_start": "2026-08-01 08:00:00",
            "planned_end": "2026-08-01 18:00:00",
            "cargo_description": "Contenedor de prueba",
        }
        values.update(overrides)
        return values

    def test_new_and_incomplete_services_complete_the_request(self):
        request_record = self._request()
        first = self.env["tms.service.request.service"].create(
            self._service_values(request_record)
        )
        second = self.env["tms.service.request.service"].create(
            self._service_values(request_record, destination_id=False)
        )

        first.action_mark_complete()
        with self.assertRaises(ValidationError):
            second.action_mark_complete()
        self.assertEqual(request_record.service_registration_state, "incomplete")
        self.assertEqual(request_record.pending_service_count, 1)

        second.destination_id = self.destination
        second.action_mark_complete()
        self.assertEqual(request_record.service_count, 2)
        self.assertEqual(request_record.complete_service_count, 2)
        self.assertEqual(request_record.pending_service_count, 0)
        self.assertEqual(request_record.service_registration_state, "complete")
        self.assertTrue(request_record.services_registration_completed_at)

    def test_editing_complete_service_reopens_registration(self):
        request_record = self._request()
        service = self.env["tms.service.request.service"].create(
            self._service_values(request_record)
        )
        service.action_mark_complete()

        service.planned_end = "2026-08-01 20:00:00"
        self.assertEqual(service.state, "incomplete")
        self.assertEqual(request_record.pending_service_count, 1)

    def test_qualification_requires_complete_services(self):
        request_record = self._request()
        service = self.env["tms.service.request.service"].create(
            self._service_values(request_record, destination_id=False)
        )
        with self.assertRaises(ValidationError):
            request_record.action_qualify()

        service.destination_id = self.destination
        service.action_mark_complete()
        request_record.action_qualify()
        self.assertEqual(request_record.state, "qualified")
        with self.assertRaises(UserError):
            service.destination_id = self.origin

    def test_one_order_is_created_for_each_registered_service(self):
        request_record = self._request()
        services = self.env["tms.service.request.service"]
        services |= services.create(self._service_values(request_record))
        services |= services.create(
            self._service_values(
                request_record,
                cargo_mode="lcl",
                planned_start="2026-08-02 08:00:00",
                planned_end="2026-08-02 18:00:00",
            )
        )
        services.action_mark_complete()
        request_record.action_qualify()

        action = request_record.action_create_order()
        self.assertEqual(request_record.state, "converted")
        self.assertEqual(len(request_record.service_order_ids), 2)
        self.assertTrue(all(services.mapped("service_order_id")))
        self.assertEqual(
            set(request_record.service_order_ids.mapped("cargo_mode")),
            {"fcl", "lcl"},
        )
        self.assertEqual(action["domain"], [("id", "in", request_record.service_order_ids.ids)])

    def test_legacy_header_becomes_a_service_before_qualification(self):
        request_record = self._request()
        request_record.write(
            {
                "operation_type": "distribution",
                "cargo_mode": "loose",
                "service_type": "express",
                "origin_id": self.origin.id,
                "destination_id": self.destination.id,
                "planned_start": "2026-08-03 08:00:00",
                "planned_end": "2026-08-03 12:00:00",
            }
        )
        request_record._ensure_service_lines()
        with self.assertRaises(ValidationError):
            request_record.action_qualify()
        self.assertEqual(len(request_record.service_ids), 1)
        request_record.service_ids.action_mark_complete()
        request_record.action_qualify()
        self.assertEqual(request_record.state, "qualified")
