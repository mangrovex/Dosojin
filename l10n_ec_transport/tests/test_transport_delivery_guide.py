from datetime import datetime
from unittest.mock import patch

from lxml import etree

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes


class TestTransportDeliveryGuide(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        country = cls.env.ref("base.ec")
        cls.env.company.write({
            "country_id": country.id, "vat": "1792366836001", "street": "Av. Machala 42",
            "transport_delivery_guide_entity": "001", "transport_delivery_guide_emission": "002",
        })
        cls.customer = cls.env["res.partner"].create({
            "name": "Destinatario de prueba", "country_id": country.id,
            "additional_identifiers": {"EC_DNI": "0453661050"},
        })
        with file_open("certificate/tests/data/cert.pfx", "rb") as fixture:
            cls.certificate = cls.env["certificate.certificate"].create({
                "name": "SRI temporary test certificate",
                "content": BinaryBytes(fixture.read()),
                "pkcs12_password": "example",
            })
        cls.origin = cls.env["transport.location"].create({"name": "Port terminal", "location_type": "port", "street": "Port access"})
        cls.destination = cls.env["transport.location"].create({"name": "Delivery yard", "location_type": "delivery", "street": "Delivery avenue"})
        cls.service = cls.env["product.product"].search([("type", "=", "service")], limit=1) or cls.env["product.product"].create({"name": "Servicio guía de remisión", "type": "service"})

    def _make_guide(self):
        order = self.env["transport.order"].create({
            "customer_id": self.customer.id, "operation_kind": "import", "transport_mode": "fcl",
            "planned_start": fields.Datetime.now(),
            "service_line_ids": [(0, 0, {"product_id": self.service.id, "description": self.service.name, "quantity": 1.0, "product_uom_id": self.service.uom_id.id, "price_unit": 1.0})],
            "stop_ids": [
                (0, 0, {"name": "Port", "location_id": self.origin.id, "stop_kind": "port", "sequence": 10}),
                (0, 0, {"name": "Plant", "location_id": self.destination.id, "stop_kind": "plant", "sequence": 20}),
            ],
            "cargo_ids": [(0, 0, {"description": "500 cajas producto XYZ", "package_qty": 500, "package_uom": "Caja"})],
        })
        order.action_mark_ready()
        trip = self.env["transport.trip"].create({
            "company_id": order.company_id.id, "order_ids": [(6, 0, order.ids)],
            "planned_start": order.planned_start, "external_vehicle_plate": "ABC-1234",
        })
        trip.write({"requires_delivery_guide": True})
        trip.action_create_delivery_guide()
        return trip.delivery_guide_ids

    def test_tms_guide_is_created_without_stock_documents(self):
        guide = self._make_guide()
        order = guide.trip_id.order_ids
        self.assertEqual(guide.order_id, order)
        self.assertEqual(guide.departure_stop_id, order.stop_ids.sorted("sequence")[:1])
        self.assertEqual(guide.arrival_stop_id, order.stop_ids.sorted("sequence")[-1:])
        self.assertEqual(guide.departure_location_id, self.origin)
        self.assertEqual(guide.arrival_location_id, self.destination)
        self.assertEqual(guide.recipient_id, self.customer)
        self.assertEqual(guide.plate_number, "ABC-1234")
        self.assertEqual(guide.line_ids.quantity, 500)

    def test_issue_signs_and_receives_mock_authorization(self):
        guide = self._make_guide()
        guide.line_ids.quantity = 0.000001
        guide.departure_address = "Port access\nGate 1"
        guide.company_id.l10n_ec_edi_certificate_id = self.certificate
        edi_model = type(self.env["account.edi.format"])
        received = {"estado": "RECIBIDA", "comprobantes": None}

        def sri_response(company, mode, **values):
            self.assertEqual(company, guide.company_id)
            if mode == "reception":
                xml = etree.fromstring(values["xml"])
                self.assertEqual(xml.tag, "guiaRemision")
                self.assertEqual(xml.get("version"), "1.1.0")
                self.assertEqual(xml.findtext("infoTributaria/codDoc"), "06")
                self.assertEqual(xml.findtext("infoTributaria/dirMatriz"), "Av. Machala 42 Ecuador")
                self.assertEqual(xml.findtext("infoGuiaRemision/dirEstablecimiento"), "Av. Machala 42 Ecuador")
                self.assertEqual(xml.findtext("infoGuiaRemision/dirPartida"), "Port access Gate 1")
                self.assertEqual(xml.findtext(".//cantidad"), "0.000001")
                self.assertEqual(xml.findtext("infoGuiaRemision/tipoIdentificacionTransportista"), "04")
                self.assertEqual(xml.findtext(".//identificacionDestinatario"), "0453661050")
                self.assertEqual(xml.findtext("infoTributaria/claveAcceso"), guide.access_key)
                self.assertRegex(guide.access_key, r"^[0-9]{49}$")
                self.assertIsNotNone(xml.find("{http://www.w3.org/2000/09/xmldsig#}Signature"))
                return received, [], []
            self.assertEqual(mode, "authorization")
            self.assertEqual(values["claveAccesoComprobante"], guide.access_key)
            return {"autorizaciones": {"autorizacion": [{
                "estado": "AUTORIZADO", "numeroAutorizacion": guide.access_key,
                "fechaAutorizacion": datetime(2026, 12, 4, 12),
            }]}}, [], []

        with patch.object(edi_model, "_l10n_ec_get_client_service_response_new", side_effect=sri_response) as soap:
            guide.trip_id.action_issue_delivery_guide()
            guide.action_issue()
        self.assertEqual(soap.call_count, 2)
        self.assertEqual(guide.state, "authorized")
        self.assertEqual(guide.authorization_number, guide.access_key)
        self.assertEqual(guide.trip_id.delivery_guide_state, "authorized")
        self.assertEqual(guide.order_id.delivery_guide_state, "authorized")
        self.assertEqual(etree.fromstring(bytes(guide.xml_content)).findtext("estado"), "AUTORIZADO")

    def test_signed_guides_match_official_sri_xsd(self):
        parser = etree.XMLParser(no_network=True, resolve_entities=False)
        with file_open("l10n_ec_transport/tests/fixtures/GuiaRemision_V1.1.0.xsd", "rb") as fixture:
            schema = etree.XMLSchema(etree.parse(fixture, parser))

        self.env.company.l10n_ec_edi_certificate_id = self.certificate
        edi_model = type(self.env["account.edi.format"])
        with patch.object(
            edi_model,
            "_l10n_ec_get_client_service_response_new",
            side_effect=AssertionError("The XSD test must never contact the SRI"),
        ) as soap:
            for quantity, expected in ((5, "5.000000"), (0.000001, "0.000001")):
                with self.subTest(quantity=quantity):
                    guide = self._make_guide()
                    guide.line_ids.quantity = quantity
                    guide.departure_address = "Port access\nGate 1"
                    guide.action_sign()

                    self.assertEqual(guide.state, "signed")
                    xml = etree.fromstring(bytes(guide.xml_content), parser)
                    schema.assertValid(xml)
                    self.assertEqual(xml.get("version"), "1.1.0")
                    self.assertEqual(xml.findtext(".//cantidad"), expected)
                    signature = xml.findtext(".//{http://www.w3.org/2000/09/xmldsig#}SignatureValue")
                    self.assertTrue(signature and signature.strip())
            soap.assert_not_called()

    def test_pending_authorization_retries_without_resending(self):
        guide = self._make_guide()
        guide.company_id.l10n_ec_edi_certificate_id = self.certificate
        guide.action_sign()
        edi_model = type(self.env["account.edi.format"])
        with patch.object(edi_model, "_l10n_ec_send_document", return_value=(["Pendiente"], "warning", None, None)) as send:
            guide.action_issue()
            self.assertEqual(guide.state, "to_send")
            self.assertFalse(send.call_args.kwargs["already_sent"])
            send.return_value = (["Rechazada"], "error", None, None)
            guide.action_issue()
            self.assertTrue(send.call_args.kwargs["already_sent"])
        self.assertEqual(guide.state, "rejected")
        self.assertEqual(guide.sri_error, "Rechazada")

    def test_required_guide_blocks_dispatch_and_missing_certificate_blocks_signing(self):
        guide = self._make_guide()
        with self.assertRaises(ValidationError):
            guide.trip_id.action_dispatch()
        with self.assertRaises(UserError):
            guide.action_issue()
        self.assertEqual(guide.state, "draft")
