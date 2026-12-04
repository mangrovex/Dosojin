from datetime import timedelta
from lxml import etree

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes
from odoo.tools.xml_utils import cleanup_xml_node


class ResCompany(models.Model):
    _inherit = "res.company"

    transport_delivery_guide_required = fields.Boolean(string="Transport delivery guides required")
    transport_delivery_guide_entity = fields.Char(string="Transport guide establishment", size=3)
    transport_delivery_guide_emission = fields.Char(string="Transport guide emission point", size=3)


class TransportDeliveryGuide(models.Model):
    _name = "transport.delivery.guide"
    _description = "Ecuador Transport Delivery Guide"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(default="New", readonly=True, copy=False, index=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, index=True)
    order_id = fields.Many2one("transport.order", required=True, ondelete="restrict", check_company=True, index=True)
    trip_id = fields.Many2one("transport.trip", required=True, ondelete="restrict", check_company=True, index=True)
    recipient_id = fields.Many2one("res.partner", required=True, check_company=True)
    departure_stop_id = fields.Many2one("transport.stop", check_company=True)
    arrival_stop_id = fields.Many2one("transport.stop", check_company=True)
    departure_location_id = fields.Many2one("transport.location", check_company=True)
    arrival_location_id = fields.Many2one("transport.location", check_company=True)
    departure_address = fields.Char(required=True)
    arrival_address = fields.Char(required=True)
    transfer_reason = fields.Char(required=True, default="Transporte de bienes")
    start_date = fields.Date(required=True, default=fields.Date.context_today)
    end_date = fields.Date(required=True)
    carrier_id = fields.Many2one("res.partner", required=True, check_company=True)
    driver_name = fields.Char()
    # Draft guides are allowed to expose precisely what is missing.  Legal
    # validation below remains the hard gate before an XML is signed/sent.
    plate_number = fields.Char()
    establishment = fields.Char(size=3)
    emission_point = fields.Char(size=3)
    sequence_number = fields.Char(readonly=True, copy=False, size=9)
    document_number = fields.Char(readonly=True, copy=False, index=True)
    access_key = fields.Char(readonly=True, copy=False, size=49, index=True)
    authorization_date = fields.Datetime(readonly=True, copy=False)
    authorization_number = fields.Char(readonly=True, copy=False, size=49)
    sri_error = fields.Text(readonly=True, copy=False)
    xml_content = fields.Binary(readonly=True, copy=False)
    state = fields.Selection([
        ("draft", "Draft"), ("validated", "Validated"), ("signed", "Signed"),
        ("to_send", "Pending SRI"), ("authorized", "Authorized"),
        ("rejected", "Rejected"), ("cancelled", "Cancelled"),
    ], default="draft", required=True, readonly=True, tracking=True, index=True)
    line_ids = fields.One2many("transport.delivery.guide.line", "guide_id", string="Goods")

    _trip_order_unique = models.Constraint(
        "UNIQUE(trip_id, order_id)", "A trip can only have one delivery guide per transport order."
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("transport.delivery.guide") or "New"
            vals.setdefault("state", "draft")
        return super().create(vals_list)

    @api.constrains("trip_id", "order_id", "departure_stop_id", "arrival_stop_id", "departure_location_id", "arrival_location_id", "start_date", "end_date")
    def _check_relations(self):
        for guide in self:
            if guide.order_id not in guide.trip_id.order_ids:
                raise ValidationError(_("The selected trip does not execute this transport order."))
            for stop in guide.departure_stop_id | guide.arrival_stop_id:
                if stop.order_id != guide.order_id or (stop.trip_id and stop.trip_id != guide.trip_id):
                    raise ValidationError(_("Guide stops must belong to its order and execution trip."))
            if guide.departure_stop_id and guide.departure_location_id and guide.departure_stop_id.location_id != guide.departure_location_id:
                raise ValidationError(_("The departure location must match the departure stop."))
            if guide.arrival_stop_id and guide.arrival_location_id and guide.arrival_stop_id.location_id != guide.arrival_location_id:
                raise ValidationError(_("The arrival location must match the arrival stop."))
            if guide.end_date and guide.start_date and guide.end_date < guide.start_date:
                raise ValidationError(_("Delivery-guide end date cannot be before start date."))

    def _check_legal_data(self):
        for guide in self:
            missing = []
            if not guide.carrier_id._l10n_ec_get_identification_type()[1]:
                missing.append(_("carrier identification"))
            if not guide.carrier_id._get_sri_code_for_partner():
                missing.append(_("carrier identification type"))
            if not guide.recipient_id._l10n_ec_get_identification_type()[1]:
                missing.append(_("recipient identification"))
            if not guide.line_ids:
                missing.append(_("goods transported"))
            if not guide.company_id.vat:
                missing.append(_("company VAT"))
            if not guide.plate_number:
                missing.append(_("vehicle plate"))
            if not guide.establishment or not guide.emission_point:
                missing.append(_("establishment and emission point"))
            if missing:
                raise ValidationError(_("Missing delivery-guide data: %s") % ", ".join(missing))

    def _check_digit(self, key):
        total = sum(int(key[-index - 1]) * (index % 6 + 2) for index in range(len(key)))
        result = 11 - total % 11
        return 11 - result if result >= 10 else result

    def _ensure_identifiers(self):
        for guide in self:
            if not guide.sequence_number:
                guide.sequence_number = self.env["ir.sequence"].next_by_code("transport.delivery.guide")
            if not guide.document_number:
                guide.document_number = "%s-%s-%s" % (guide.establishment, guide.emission_point, guide.sequence_number)
            if not guide.access_key:
                environment = "2" if guide.company_id.l10n_ec_production_env else "1"
                base = (
                    f"{guide.start_date:%d%m%Y}06{guide.company_id.vat}{environment}"
                    f"{guide.establishment}{guide.emission_point}{guide.sequence_number}312152141"
                )
                if len(base) != 48 or not base.isascii() or not base.isdecimal():
                    raise ValidationError(_("Check the issuer RUC, establishment, emission point and guide sequence."))
                guide.access_key = base + str(guide._check_digit(base))

    def _xml_values(self):
        self.ensure_one()
        return {
            "guide": self,
            "environment": "2" if self.company_id.l10n_ec_production_env else "1",
            "issuer_address": " ".join(
                (self.company_id.partner_id.contact_address or self.company_id.name).split()
            ),
            "departure_address": " ".join(self.departure_address.split()),
            "arrival_address": " ".join(self.arrival_address.split()),
            "carrier_sri_code": self.carrier_id._get_sri_code_for_partner(),
            "carrier_identification": self.carrier_id._l10n_ec_get_identification_type()[1],
            "recipient_identification": self.recipient_id._l10n_ec_get_identification_type()[1],
        }

    def _generate_xml(self):
        self.ensure_one()
        xml = self.env["ir.qweb"]._render("l10n_ec_transport.transport_delivery_guide_xml", self._xml_values())
        return cleanup_xml_node(xml)

    def action_validate(self):
        for guide in self:
            if guide.state != "draft":
                raise UserError(_("Only draft delivery guides can be validated."))
            guide._check_legal_data()
            guide._ensure_identifiers()
            guide.write({"state": "validated", "sri_error": False})
        return True

    def action_sign(self):
        self.check_access("write")
        format_model = self.env["account.edi.format"]
        for guide in self:
            if not guide.company_id.sudo().l10n_ec_edi_certificate_id.is_valid:
                raise UserError(_("Configure a valid SRI signing certificate for the guide's company."))
            if guide.state == "draft":
                guide.action_validate()
            if guide.state != "validated":
                raise UserError(_("Only validated delivery guides can be signed."))
            unsigned_xml = guide._generate_xml()
            signed_xml = format_model.sudo()._l10n_ec_generate_signed_xml(guide.company_id, unsigned_xml)
            if isinstance(signed_xml, str):
                signed_xml = signed_xml.encode()
            guide.write({"xml_content": BinaryBytes(signed_xml), "state": "signed", "sri_error": False})
        return True

    def action_send_to_sri(self):
        self.check_access("write")
        format_model = self.env["account.edi.format"]
        for guide in self:
            if guide.state in ("draft", "validated"):
                guide.action_sign()
            if guide.state not in ("signed", "to_send") or not guide.xml_content:
                raise UserError(_("Only signed delivery guides can be sent to SRI."))
            xml_string = guide.xml_content.decode()
            errors, error_type, authorization_date, authorization_number = format_model._l10n_ec_send_document(
                guide.company_id, guide.access_key, xml_string, already_sent=guide.state == "to_send",
            )
            if authorization_number and authorization_date:
                authorized = format_model._l10n_ec_create_authorization_file(
                    guide.company_id, xml_string, authorization_number, authorization_date,
                )
                if isinstance(authorized, str):
                    authorized = authorized.encode()
                guide.write({
                    "state": "authorized", "authorization_number": authorization_number,
                    "authorization_date": authorization_date.replace(tzinfo=None),
                    "xml_content": BinaryBytes(authorized), "sri_error": False,
                })
            else:
                guide.write({"state": "rejected" if error_type == "error" else "to_send", "sri_error": "\n".join(errors or [])})
        return True

    def action_issue(self):
        """The single operational action; technical steps remain available for support."""
        for guide in self:
            if guide.state in ("draft", "validated", "signed", "to_send"):
                guide.action_send_to_sri()
            elif guide.state == "rejected":
                raise UserError(_("Correct the rejected delivery guide before issuing it again."))
        return True


class TransportDeliveryGuideLine(models.Model):
    _name = "transport.delivery.guide.line"
    _description = "Transport Delivery Guide Goods"
    _order = "guide_id, id"
    _check_company_auto = True

    guide_id = fields.Many2one("transport.delivery.guide", required=True, ondelete="cascade", check_company=True)
    company_id = fields.Many2one(related="guide_id.company_id", store=True, index=True)
    cargo_id = fields.Many2one("transport.cargo", ondelete="set null", check_company=True)
    product_id = fields.Many2one("product.product", check_company=True)
    code = fields.Char()
    description = fields.Char(required=True)
    quantity = fields.Float(required=True, default=1.0)
    uom_name = fields.Char(string="Unit", default="Unit")
    package_information = fields.Char()

    _quantity_check = models.Constraint("CHECK(quantity > 0)", "Goods quantity must be positive.")


class TransportTrip(models.Model):
    _inherit = "transport.trip"

    # Keep the legal requirement explicit per trip.  A company default can be
    # applied by an operational action after module installation; accessing a
    # newly-added company column from a schema default breaks upgrades.
    requires_delivery_guide = fields.Boolean(default=False)
    delivery_guide_ids = fields.One2many("transport.delivery.guide", "trip_id", string="Delivery guides")
    delivery_guide_count = fields.Integer(compute="_compute_delivery_guide_status")
    delivery_guide_state = fields.Selection([
        ("none", "Pending"), ("pending", "Processing"), ("authorized", "Authorized"), ("rejected", "Rejected"),
    ], compute="_compute_delivery_guide_status")

    @api.model_create_multi
    def create(self, vals_list):
        trips = super().create(vals_list)
        for trip, values in zip(trips, vals_list):
            if "requires_delivery_guide" not in values:
                trip.requires_delivery_guide = trip.company_id.transport_delivery_guide_required
        return trips

    @api.depends("delivery_guide_ids.state")
    def _compute_delivery_guide_status(self):
        for trip in self:
            guides = trip.delivery_guide_ids
            trip.delivery_guide_count = len(guides)
            trip.delivery_guide_state = "none" if not guides else (
                "authorized" if guides and all(guide.state == "authorized" for guide in guides) else
                "rejected" if guides.filtered(lambda guide: guide.state == "rejected") else "pending"
            )

    def _prepare_delivery_guide_values(self, order):
        self.ensure_one()
        stops = order.stop_ids.filtered(lambda stop: not stop.trip_id or stop.trip_id == self).sorted("sequence")
        departure, arrival = stops[:1], stops[-1:]
        if not departure or not arrival:
            raise ValidationError(_("Add an origin and destination stop before creating the delivery guide."))
        departure_location = departure.location_id
        arrival_location = arrival.location_id
        if not departure_location or not arrival_location:
            raise ValidationError(_("Every delivery-guide stop must have a physical location."))
        vehicle = getattr(self, "fleet_vehicle_id", False)
        plate = self.external_vehicle_plate or (vehicle and vehicle.license_plate)
        carrier = self.carrier_id or self.company_id.partner_id
        return {
            "company_id": self.company_id.id, "trip_id": self.id, "order_id": order.id,
            "recipient_id": (arrival_location.partner_id or order.customer_id).id,
            "departure_stop_id": departure.id, "arrival_stop_id": arrival.id,
            "departure_location_id": departure_location.id, "arrival_location_id": arrival_location.id,
            "departure_address": departure_location._address_text(),
            "arrival_address": arrival_location._address_text(),
            "start_date": fields.Date.to_date(self.planned_start) or fields.Date.context_today(self),
            "end_date": fields.Date.to_date(self.planned_end) or fields.Date.to_date(self.planned_start) or fields.Date.context_today(self),
            "carrier_id": carrier.id, "driver_name": (self.external_driver_id.name or "") if self.external_driver_id else "",
            "plate_number": plate or False, "establishment": self.company_id.transport_delivery_guide_entity or False,
            "emission_point": self.company_id.transport_delivery_guide_emission or False,
            "line_ids": [(0, 0, {
                "cargo_id": cargo.id, "product_id": cargo.product_id.id, "code": cargo.reference or (cargo.product_id.default_code if cargo.product_id else ""),
                "description": cargo.description, "quantity": cargo.package_qty or 1.0,
                "uom_name": cargo.package_uom or "Unit",
            }) for cargo in order.cargo_ids],
        }

    def _get_or_create_delivery_guides(self):
        guides = self.env["transport.delivery.guide"]
        for trip in self:
            for order in trip.order_ids:
                existing = trip.delivery_guide_ids.filtered(lambda guide: guide.order_id == order)
                if existing:
                    guides |= existing
                    continue
                guides |= self.env["transport.delivery.guide"].create(trip._prepare_delivery_guide_values(order))
        return guides

    def action_create_delivery_guide(self):
        guides = self._get_or_create_delivery_guides()
        if len(guides) == 1:
            return {"type": "ir.actions.act_window", "res_model": "transport.delivery.guide", "res_id": guides.id, "view_mode": "form"}
        return {"type": "ir.actions.act_window", "name": _("Delivery guides"), "res_model": "transport.delivery.guide", "view_mode": "list,form", "domain": [("id", "in", guides.ids)]}

    def action_issue_delivery_guide(self):
        guides = self._get_or_create_delivery_guides()
        guides.action_issue()
        return True

    def action_view_delivery_guides(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Delivery guides"), "res_model": "transport.delivery.guide", "view_mode": "list,form", "domain": [("trip_id", "=", self.id)]}

    def action_dispatch(self):
        for trip in self:
            if trip.requires_delivery_guide and trip.delivery_guide_state != "authorized":
                raise ValidationError(_("An authorized delivery guide is required before dispatch."))
        return super().action_dispatch()


class TransportOrder(models.Model):
    _inherit = "transport.order"

    delivery_guide_ids = fields.One2many("transport.delivery.guide", "order_id", string="Delivery guides")
    delivery_guide_count = fields.Integer(compute="_compute_delivery_guide_count")
    delivery_guide_state = fields.Selection([
        ("none", "Pending"), ("pending", "Processing"), ("authorized", "Authorized"), ("rejected", "Rejected"),
    ], compute="_compute_delivery_guide_count", string="Delivery guide status")

    @api.depends("delivery_guide_ids.state")
    def _compute_delivery_guide_count(self):
        for order in self:
            guides = order.delivery_guide_ids
            order.delivery_guide_count = len(guides)
            order.delivery_guide_state = "none" if not guides else (
                "authorized" if all(guide.state == "authorized" for guide in guides) else
                "rejected" if guides.filtered(lambda guide: guide.state == "rejected") else "pending"
            )

    def action_view_delivery_guides(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Delivery guides"), "res_model": "transport.delivery.guide", "view_mode": "list,form", "domain": [("order_id", "=", self.id)]}

    def action_issue_delivery_guides(self):
        trips = self.trip_ids.filtered(lambda trip: trip.requires_delivery_guide and trip.state != "cancelled")
        if not trips:
            raise ValidationError(_("Mark a trip as requiring a delivery guide before issuing it."))
        trips.action_issue_delivery_guide()
        return True
