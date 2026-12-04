
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestProviderSearchBpm(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.email = "responsable@example.test"
        cls.branch = cls.env["tms.branch"].create(
            {"name": "Guayaquil TMS-03", "code": "GYE-TMS03"}
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Cliente TMS-03"}
        )
        cls.origin = cls.env["res.partner"].create({"name": "Origen TMS-03"})
        cls.destination = cls.env["res.partner"].create(
            {"name": "Destino TMS-03"}
        )
        cls.request_record = cls.env["tms.service.request"].create(
            {
                "branch_id": cls.branch.id,
                "partner_id": cls.customer.id,
                "account_manager_id": cls.env.user.id,
            }
        )

    def _service_order(self):
        order = self.env["sale.order"].create(
            {
                "request_id": self.request_record.id,
                "branch_id": self.branch.id,
                "partner_id": self.customer.id,
                "operation_type": "distribution",
                "cargo_mode": "fcl",
                "service_type": "dedicated",
                "origin_id": self.origin.id,
                "destination_id": self.destination.id,
                "planned_start": "2026-08-10 08:00:00",
                "planned_end": "2026-08-10 18:00:00",
                "sale_amount": 500,
                "estimated_cost": 300,
            }
        )
        order.action_quote()
        order.action_confirm()
        order.action_plan()
        return order

    def _carrier(self, name="Proveedor elegible", cargo_modes="fcl"):
        partner = self.env["res.partner"].create(
            {
                "name": name,
                "email": "%s@example.test" % name.lower().replace(" ", "-"),
                "supplier_rank": 1,
            }
        )
        profile = self.env["tms.carrier.profile"].create(
            {
                "partner_id": partner.id,
                "tax_id_verified": True,
                "authorized_cargo_modes": cargo_modes,
            }
        )
        profile.action_approve()
        return profile

    def _assigned_provider_order(self, carrier_name="Proveedor respuesta"):
        order = self._service_order()
        carrier = self._carrier(carrier_name)
        provider_order = order.action_assign_provider(carrier)
        return order, carrier, provider_order

    def _accepted_provider_order(self, carrier_name="Proveedor recursos"):
        order, carrier, provider_order = self._assigned_provider_order(carrier_name)
        provider_order.provider_work_order_reference = "OT-RECURSOS-001"
        provider_order.action_accept()
        return order, carrier, provider_order

    def _carrier_resources(self, carrier):
        brand = self.env["fleet.vehicle.model.brand"].create(
            {"name": "Marca TMS-05"}
        )
        vehicle_model = self.env["fleet.vehicle.model"].create(
            {"name": "Camión TMS-05", "brand_id": brand.id}
        )
        fleet_vehicle = self.env["fleet.vehicle"].create(
            {"model_id": vehicle_model.id, "license_plate": "TMS-0501"}
        )
        vehicle = self.env["tms.carrier.vehicle"].create(
            {
                "carrier_profile_id": carrier.id,
                "vehicle_id": fleet_vehicle.id,
                "enabled": True,
                "authorization_expiry": "2027-12-31",
            }
        )
        driver_partner = self.env["res.partner"].create(
            {"name": "Conductor TMS-05"}
        )
        driver = self.env["tms.carrier.driver"].create(
            {
                "name": "Conductor TMS-05",
                "carrier_profile_id": carrier.id,
                "partner_id": driver_partner.id,
                "license_number": "LIC-TMS-0501",
                "license_expiry": "2027-12-31",
                "enabled": True,
            }
        )
        return vehicle, driver

    def test_search_assigns_eligible_provider_and_sends_order(self):
        order = self._service_order()
        eligible = self._carrier()
        incompatible = self._carrier("Proveedor LCL", cargo_modes="lcl")

        search_action = order.action_search_provider()
        self.assertEqual(search_action["res_model"], "tms.carrier.search.wizard")
        wizard = self.env["tms.carrier.search.wizard"].create(
            {"service_order_id": order.id}
        )
        self.assertIn(eligible, wizard.eligible_profile_ids)
        self.assertNotIn(incompatible, wizard.eligible_profile_ids)
        wizard.carrier_profile_id = eligible

        result = wizard.action_assign_and_send()
        provider_order = order.carrier_service_order_id
        self.assertEqual(result["res_id"], provider_order.id)
        self.assertEqual(order.carrier_profile_id, eligible)
        self.assertEqual(order.tms_state, "assigned")
        self.assertEqual(provider_order.state, "sent")
        self.assertTrue(provider_order.sent_at)
        self.assertEqual(provider_order.recipient_email, eligible.partner_id.email)

    def test_manual_assignment_without_provider_is_blocked(self):
        order = self._service_order()
        with self.assertRaises(ValidationError):
            order.action_assign()

    def test_tender_award_assigns_and_sends_provider_order(self):
        order = self._service_order()
        carrier = self._carrier("Proveedor licitación")
        tender = self.env["tms.tender"].create(
            {
                "service_order_id": order.id,
                "deadline": "2026-08-09 18:00:00",
                "offer_ids": [
                    (
                        0,
                        0,
                        {
                            "carrier_profile_id": carrier.id,
                            "amount": 275,
                            "available": True,
                        },
                    )
                ],
            }
        )
        tender.action_send()
        tender.offer_ids.action_submit()
        tender.action_evaluate()
        tender.action_award()

        self.assertEqual(tender.state, "awarded")
        self.assertEqual(order.carrier_profile_id, carrier)
        self.assertEqual(order.tms_state, "assigned")
        self.assertEqual(order.carrier_service_order_id.state, "sent")
        self.assertEqual(order.carrier_service_order_id.agreed_amount, 275)

    def test_provider_accepts_and_registers_work_order(self):
        order, carrier, provider_order = self._assigned_provider_order()
        provider_order.action_mark_received()
        provider_order.write(
            {
                "provider_work_order_reference": "OT-PROV-0001",
                "provider_response_note": "Unidad disponible.",
            }
        )
        provider_order.action_accept()

        self.assertEqual(provider_order.state, "accepted")
        self.assertEqual(provider_order.provider_work_order_reference, "OT-PROV-0001")
        self.assertTrue(provider_order.received_at)
        self.assertTrue(provider_order.responded_at)
        self.assertTrue(provider_order.account_manager_notified_at)
        self.assertEqual(order.tms_state, "assigned")
        self.assertEqual(order.carrier_profile_id, carrier)
        self.assertTrue(
            provider_order.activity_ids.filtered(
                lambda activity: activity.user_id == self.env.user
            )
        )

    def test_acceptance_requires_provider_work_order(self):
        _order, _carrier, provider_order = self._assigned_provider_order(
            "Proveedor sin OT"
        )
        with self.assertRaises(ValidationError):
            provider_order.action_accept()

    def test_rejection_notifies_and_returns_service_to_provider_search(self):
        order, first_carrier, provider_order = self._assigned_provider_order(
            "Proveedor rechaza"
        )
        provider_order.rejection_reason = "Sin unidades para la fecha solicitada."
        provider_order.action_reject()

        self.assertEqual(provider_order.state, "rejected")
        self.assertTrue(provider_order.account_manager_notified_at)
        self.assertEqual(order.tms_state, "to_plan")
        self.assertFalse(order.carrier_profile_id)
        self.assertFalse(order.carrier_service_order_id)

        replacement = self._carrier("Proveedor reemplazo")
        replacement_order = order.action_assign_provider(replacement)
        self.assertEqual(replacement_order.state, "sent")
        self.assertEqual(order.carrier_profile_id, replacement)
        history = self.env["tms.carrier.service.order"].search(
            [("service_order_id", "=", order.id)]
        )
        self.assertEqual(len(history), 2)
        self.assertIn(first_carrier, history.mapped("carrier_profile_id"))

    def test_provider_assigns_resources_and_marks_no_documents_required(self):
        order, carrier, provider_order = self._accepted_provider_order()
        vehicle, driver = self._carrier_resources(carrier)

        assignment = provider_order.action_assign_resources(vehicle, driver)
        self.assertEqual(provider_order.resource_state, "assigned")
        self.assertEqual(provider_order.resource_assignment_id, assignment)
        self.assertEqual(assignment.vehicle_id, vehicle)
        self.assertEqual(assignment.driver_id, driver)
        self.assertTrue(provider_order.resources_notified_at)

        provider_order.action_mark_documentation_not_required()
        self.assertFalse(provider_order.documentation_required)
        self.assertEqual(provider_order.documentation_state, "not_required")
        self.assertEqual(order.tms_state, "assigned")

    def test_provider_uploads_and_sends_required_documents(self):
        _order, carrier, provider_order = self._accepted_provider_order(
            "Proveedor documentos"
        )
        vehicle, driver = self._carrier_resources(carrier)
        provider_order.action_assign_resources(vehicle, driver)
        provider_order.action_require_documentation()

        attachment = self.env["ir.attachment"].create(
            {
                "name": "matricula.pdf",
                "raw": b"PDF TMS-05",
                "res_model": provider_order._name,
                "res_id": provider_order.id,
            }
        )
        document = self.env["tms.carrier.service.document"].create(
            {
                "name": "Matrícula del vehículo",
                "carrier_service_order_id": provider_order.id,
                "attachment_id": attachment.id,
            }
        )
        provider_order.action_send_documents()

        self.assertEqual(provider_order.documentation_state, "complete")
        self.assertEqual(document.state, "sent")
        self.assertTrue(document.sent_at)
        self.assertTrue(provider_order.documents_sent_at)
        self.assertTrue(provider_order.documents_sent_by_id)

    def test_resource_overlap_is_blocked(self):
        _first_order, carrier, first_provider_order = (
            self._accepted_provider_order("Proveedor agenda")
        )
        vehicle, driver = self._carrier_resources(carrier)
        first_provider_order.action_assign_resources(vehicle, driver)

        second_order = self._service_order()
        second_provider_order = second_order.action_assign_provider(carrier)
        second_provider_order.provider_work_order_reference = "OT-RECURSOS-002"
        second_provider_order.action_accept()
        with self.assertRaises(ValidationError):
            second_provider_order.action_assign_resources(vehicle, driver)

    def test_pending_documents_can_be_sent_in_multiple_batches(self):
        _order, carrier, provider_order = self._accepted_provider_order(
            "Proveedor pendientes"
        )
        vehicle, driver = self._carrier_resources(carrier)
        provider_order.action_assign_resources(vehicle, driver)
        provider_order.action_require_documentation(required_count=2)

        first_attachment = self.env["ir.attachment"].create(
            {
                "name": "permiso.pdf",
                "raw": b"PERMISO",
                "res_model": provider_order._name,
                "res_id": provider_order.id,
            }
        )
        self.env["tms.carrier.service.document"].create(
            {
                "name": "Permiso",
                "carrier_service_order_id": provider_order.id,
                "attachment_id": first_attachment.id,
            }
        )
        provider_order.action_send_documents()
        self.assertEqual(provider_order.documentation_state, "pending")
        self.assertEqual(provider_order.sent_document_count, 1)
        self.assertEqual(provider_order.missing_document_count, 1)

        second_attachment = self.env["ir.attachment"].create(
            {
                "name": "seguro.pdf",
                "raw": b"SEGURO",
                "res_model": provider_order._name,
                "res_id": provider_order.id,
            }
        )
        self.env["tms.carrier.service.document"].create(
            {
                "name": "Seguro",
                "carrier_service_order_id": provider_order.id,
                "attachment_id": second_attachment.id,
            }
        )
        provider_order.action_send_documents()
        self.assertEqual(provider_order.documentation_state, "complete")
        self.assertEqual(provider_order.sent_document_count, 2)
        self.assertEqual(provider_order.missing_document_count, 0)

    def test_operations_registers_received_documents_and_completes_service(self):
        _order, carrier, provider_order = self._accepted_provider_order(
            "Proveedor recepción"
        )
        vehicle, driver = self._carrier_resources(carrier)
        provider_order.action_assign_resources(vehicle, driver)
        provider_order.action_require_documentation(required_count=2)
        documents = self.env["tms.carrier.service.document"]
        for index in (1, 2):
            attachment = self.env["ir.attachment"].create(
                {
                    "name": f"documento-{index}.pdf",
                    "raw": f"PDF-{index}".encode(),
                    "res_model": provider_order._name,
                    "res_id": provider_order.id,
                }
            )
            documents |= self.env["tms.carrier.service.document"].create(
                {
                    "name": f"Documento {index}",
                    "carrier_service_order_id": provider_order.id,
                    "attachment_id": attachment.id,
                }
            )
        provider_order.action_send_documents()
        self.assertEqual(provider_order.document_reception_state, "pending")
        self.assertTrue(provider_order.documents_activity_id)

        first_wizard = self.env["tms.document.reception.wizard"].create(
            {
                "document_id": documents[0].id,
                "document_type": "vehicle",
                "external_reference": "MATRICULA-001",
                "reception_result": "accepted",
            }
        )
        first_wizard.action_confirm()
        self.assertEqual(documents[0].state, "registered")
        with self.assertRaises(ValidationError):
            provider_order.action_mark_document_reception_complete()

        second_wizard = self.env["tms.document.reception.wizard"].create(
            {
                "document_id": documents[1].id,
                "document_type": "driver",
                "reception_result": "accepted",
            }
        )
        second_wizard.action_confirm()
        provider_order.action_mark_document_reception_complete()

        self.assertEqual(provider_order.registered_document_count, 2)
        self.assertEqual(provider_order.document_reception_state, "complete")
        self.assertTrue(provider_order.document_reception_completed_at)
        self.assertEqual(
            provider_order.document_reception_completed_by_id,
            self.env.user,
        )
        self.assertFalse(provider_order.documents_activity_id)

    def test_operations_marks_incomplete_documentation_with_rejection(self):
        _order, carrier, provider_order = self._accepted_provider_order(
            "Proveedor novedad"
        )
        vehicle, driver = self._carrier_resources(carrier)
        provider_order.action_assign_resources(vehicle, driver)
        provider_order.action_require_documentation(required_count=2)
        attachment = self.env["ir.attachment"].create(
            {
                "name": "licencia-vencida.pdf",
                "raw": b"PDF-NOVEDAD",
                "res_model": provider_order._name,
                "res_id": provider_order.id,
            }
        )
        document = self.env["tms.carrier.service.document"].create(
            {
                "name": "Licencia",
                "carrier_service_order_id": provider_order.id,
                "attachment_id": attachment.id,
            }
        )
        provider_order.action_send_documents()
        wizard = self.env["tms.document.reception.wizard"].create(
            {
                "document_id": document.id,
                "document_type": "driver",
                "reception_result": "rejected",
                "reception_notes": "La licencia se encuentra vencida.",
            }
        )
        wizard.action_confirm()
        provider_order.action_mark_document_reception_incomplete()

        self.assertEqual(document.state, "rejected")
        self.assertEqual(provider_order.rejected_document_count, 1)
        self.assertEqual(provider_order.document_reception_state, "incomplete")
        self.assertEqual(provider_order.documentation_state, "pending")
        self.assertEqual(provider_order.missing_document_count, 2)
