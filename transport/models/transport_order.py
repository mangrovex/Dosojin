from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


OPERATION_KINDS = [
    ("local", "Local / National"),
    ("import", "Import"),
    ("export", "Export"),
    ("other", "Other"),
]

TRANSPORT_MODES = [("fcl", "FCL / Container"), ("lcl", "LCL / Loose cargo")]
INTERNATIONAL_TRANSPORT_MODES = [("maritime", "Maritime"), ("air", "Air")]
OPERATION_ORIGINS = [
    ("direct", "Direct request"), ("routing_order", "Routing Order (RO)"),
    ("quotation", "Quotation"), ("contract", "Legacy contract / rate"),
]
MOVEMENT_TYPES = [
    ("empty_pickup", "Empty pickup"), ("positioning", "Positioning"),
    ("loaded_transport", "Loaded transport"), ("empty_return", "Empty return"),
    ("cargo_pickup", "Cargo pickup"), ("delivery", "Delivery"),
    ("transfer", "Transfer"), ("other", "Other"),
]
STOP_KINDS = [
    ("loading", "Loading"), ("unloading", "Unloading"), ("port", "Port"),
    ("depot", "Depot"), ("plant", "Plant / warehouse"), ("terminal", "Terminal"),
    ("yard", "Yard"), ("other", "Other"),
]
APPOINTMENT_KINDS = [("port", "Port"), ("depot", "Depot"), ("plant", "Plant"), ("other", "Other")]
LOCATION_TYPES = [
    ("port", "Port"), ("airport", "Airport"), ("terminal", "Terminal"),
    ("depot", "Depot"), ("yard", "Yard"), ("warehouse", "Warehouse"),
    ("customer_site", "Customer site"), ("supplier_site", "Supplier site"),
    ("pickup", "Pickup address"), ("delivery", "Delivery address"),
    ("other", "Other logistic location"),
]


class TransportLocation(models.Model):
    """A physical place used by transport operations, independent of contacts."""

    _name = "tms.location"
    _table = "transport_location"
    _description = "Transport Location"
    _order = "name, id"
    _check_company_auto = True

    name = fields.Char(required=True, index=True)
    code = fields.Char(index=True)
    location_type = fields.Selection(LOCATION_TYPES, default="other", required=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    partner_id = fields.Many2one(
        "res.partner", string="Related contact", check_company=True,
        help="Optional commercial contact associated with this physical location.",
    )
    street = fields.Char()
    street2 = fields.Char()
    zip = fields.Char()
    city = fields.Char()
    state_id = fields.Many2one("res.country.state")
    country_id = fields.Many2one("res.country")
    instructions = fields.Text(string="Access instructions")
    operating_hours = fields.Char(string="Warehouse / site hours")
    google_maps_url = fields.Char(string="Google Maps link")
    circulation_restrictions = fields.Text(string="Circulation restrictions")
    route_restrictions = fields.Text(string="Access and route restrictions")
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)", "The location code must be unique per company."
    )

    def _address_text(self):
        self.ensure_one()
        parts = [self.street, self.street2, self.zip, self.city, self.state_id.name, self.country_id.name]
        return ", ".join(part for part in parts if part) or self.name

    @api.model
    def _get_or_create_from_partner(self, partner, company):
        """Bridge records created by the former partner-based route API."""
        if not partner:
            return self.browse()
        location = self.with_context(active_test=False).search([
            ("company_id", "=", company.id), ("partner_id", "=", partner.id),
        ], limit=1)
        if location:
            return location
        return self.create({
            "name": partner.display_name,
            "company_id": company.id,
            "partner_id": partner.id,
            "street": partner.street,
            "street2": partner.street2,
            "zip": partner.zip,
            "city": partner.city,
            "state_id": partner.state_id.id,
            "country_id": partner.country_id.id,
        })


class TransportServiceType(models.Model):
    _name = "tms.service.type"
    _table = "transport_service_type"
    _description = "Transport Service Type"
    _order = "sequence, name"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    operation_kind = fields.Selection(OPERATION_KINDS, default="local", required=True)
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)", "The service type code must be unique per company."
    )


class TransportStopType(models.Model):
    _name = "tms.stop.type"
    _table = "transport_stop_type"
    _description = "Transport Stop Type"
    _order = "sequence, name"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)", "The stop type code must be unique per company."
    )


class TransportDocumentType(models.Model):
    _name = "tms.document.type"
    _table = "transport_document_type"
    _description = "Transport Document Type"
    _order = "sequence, name"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)", "The document type code must be unique per company."
    )


class TransportDocumentRequirement(models.Model):
    _name = "tms.document.requirement"
    _table = "transport_document_requirement"
    _description = "Transport Document Requirement"
    _order = "sequence, id"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    document_type_id = fields.Many2one(
        "tms.document.type", required=True, ondelete="restrict", check_company=True
    )
    operation_kind = fields.Selection(
        [("all", "All operations")] + OPERATION_KINDS, default="all", required=True
    )
    execution_mode = fields.Selection(
        [("all", "All execution modes"), ("own", "Own Fleet"), ("subcontracted", "Subcontracted")],
        default="all",
        required=True,
    )
    blocking_stage = fields.Selection(
        [
            ("none", "Warning only"), ("ready", "Before ready"),
            ("dispatch", "Before dispatch"), ("analysis", "Before analyst review"),
            ("financial", "Before financial closure"),
        ],
        default="none",
        required=True,
    )
    active = fields.Boolean(default=True)


class TransportOrder(models.Model):
    _name = "tms.order"
    _table = "transport_order"
    _description = "Transport Order"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "planned_start desc, id desc"
    _check_company_auto = True

    name = fields.Char(default="New", readonly=True, copy=False, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    customer_id = fields.Many2one(
        "res.partner", string="Customer", required=True, check_company=True, tracking=True, index=True
    )
    contact_id = fields.Many2one("res.partner", string="Operational Contact", check_company=True)
    coordinator_id = fields.Many2one(
        "res.users", string="Coordinator", default=lambda self: self.env.user, tracking=True
    )
    customer_reference = fields.Char(index=True, tracking=True)
    external_reference = fields.Char(index=True)
    operation_kind = fields.Selection(
        OPERATION_KINDS, default="local", required=True, tracking=True, index=True
    )
    international_transport_mode = fields.Selection(
        INTERNATIONAL_TRANSPORT_MODES, string="International mode", tracking=True, index=True,
    )
    transport_mode = fields.Selection(TRANSPORT_MODES, string="Cargo mode", tracking=True, index=True)
    operation_origin = fields.Selection(
        OPERATION_ORIGINS, string="Operation origin", required=True, default="direct", tracking=True, index=True,
    )
    movement_type = fields.Selection(MOVEMENT_TYPES, string="Movement type", tracking=True, index=True)
    service_type_id = fields.Many2one("tms.service.type", check_company=True, tracking=True)
    execution_mode = fields.Selection(
        [("own", "Own Fleet"), ("subcontracted", "Subcontracted")],
        default="own",
        required=True,
        tracking=True,
        index=True,
    )
    carrier_id = fields.Many2one(
        "res.partner", string="Carrier", check_company=True, tracking=True, index=True
    )
    external_driver_id = fields.Many2one(
        "res.partner", string="External Driver", check_company=True, tracking=True
    )
    external_driver_identification = fields.Char(
        related="external_driver_id.vat", string="Driver identification", readonly=True,
    )
    external_vehicle_plate = fields.Char(string="External Vehicle Plate", tracking=True)
    # A request must be recordable before Operations knows the exact slot.  The
    # default keeps the database constraint and old integrations happy without
    # making the date another obstacle in the initial capture.
    planned_start = fields.Datetime(default=fields.Datetime.now, required=True, tracking=True, index=True)
    planned_end = fields.Datetime(tracking=True)
    actual_start = fields.Datetime(readonly=True, tracking=True)
    actual_end = fields.Datetime(readonly=True, tracking=True)
    stop_ids = fields.One2many("tms.stop", "order_id", string="Stops", copy=True)
    cargo_ids = fields.One2many("tms.cargo", "order_id", string="Cargo", copy=True)
    service_line_ids = fields.One2many(
        "tms.order.service", "order_id", string="Servicios", copy=True,
    )
    trip_ids = fields.Many2many("tms.trip", "transport_trip_order_rel", "order_id", "trip_id")
    event_ids = fields.One2many("transport.event", "order_id", string="Events")
    incident_ids = fields.One2many("transport.incident", "order_id", string="Incidents")
    document_ids = fields.One2many("tms.document", "order_id", string="Documents")
    pod_ids = fields.One2many("transport.pod", "order_id", string="Proofs of Delivery")
    # Endpoints belong to the order.  Stops are execution records and must not
    # be the only way to know the route of an unplanned request.
    origin_location_id = fields.Many2one(
        "tms.location", string="Origin", check_company=True, tracking=True, index=True
    )
    destination_location_id = fields.Many2one(
        "tms.location", string="Destination", check_company=True, tracking=True, index=True
    )
    # Kept for imports and integrations written against the initial release.
    # New screens and operational logic use tms.location.
    origin_partner_id = fields.Many2one("res.partner", string="Legacy origin contact", check_company=True, tracking=True, index=True)
    destination_partner_id = fields.Many2one("res.partner", string="Legacy destination contact", check_company=True, tracking=True, index=True)
    weight_total = fields.Float(compute="_compute_cargo_totals", store=True, string="Weight (kg)")
    volume_total = fields.Float(compute="_compute_cargo_totals", store=True, string="Volume (m³)")
    package_total = fields.Float(compute="_compute_cargo_totals", store=True, string="Packages")
    trip_count = fields.Integer(compute="_compute_counts")
    incident_count = fields.Integer(compute="_compute_counts")
    document_missing_count = fields.Integer(compute="_compute_document_status")
    document_status = fields.Selection(
        [("not_required", "Not required"), ("complete", "Complete"), ("missing", "Missing")],
        compute="_compute_document_status",
        string="Document Status",
    )
    review_state = fields.Selection(
        [
            ("none", "Not ready for review"),
            ("pending", "Pending analyst review"),
            ("returned", "Returned to coordinator"),
            ("analyst_approved", "Approved by analyst"),
            ("financial_closed", "Financially closed"),
        ],
        default="none", required=True, readonly=True, tracking=True, index=True,
    )
    analyst_id = fields.Many2one("res.users", string="Analyst", readonly=True, tracking=True)
    analyst_reviewed_at = fields.Datetime(readonly=True, tracking=True)
    analyst_note = fields.Text(readonly=True)
    financial_reviewer_id = fields.Many2one("res.users", string="Financial reviewer", readonly=True, tracking=True)
    financial_reviewed_at = fields.Datetime(readonly=True, tracking=True)
    financial_note = fields.Text(readonly=True)
    planned_duration_hours = fields.Float(compute="_compute_duration_metrics", string="Planned duration (h)")
    actual_duration_hours = fields.Float(compute="_compute_duration_metrics", string="Actual duration (h)")
    duration_deviation_hours = fields.Float(compute="_compute_duration_metrics", string="Duration deviation (h)")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            # Kept only so existing records and external integrations can be
            # upgraded safely.  New UI/actions never make an order "ready".
            ("ready", "Legacy: ready to plan"),
            ("planned", "Planned"),
            ("in_progress", "In progress"),
            ("delivered", "Delivered"),
            ("completed", "Closed"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        index=True,
    )
    notes = fields.Text()
    active = fields.Boolean(default=True)

    _planned_dates_check = models.Constraint(
        "CHECK(planned_end IS NULL OR planned_end >= planned_start)",
        "The planned end cannot be before the planned start.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            company = self.env["res.company"].browse(values.get("company_id")) or self.env.company
            for location_field, partner_field in (
                ("origin_location_id", "origin_partner_id"),
                ("destination_location_id", "destination_partner_id"),
            ):
                if not values.get(location_field) and values.get(partner_field):
                    partner = self.env["res.partner"].browse(values[partner_field])
                    values[location_field] = self.env["tms.location"]._get_or_create_from_partner(partner, company).id
                if values.get(location_field) and not values.get(partner_field):
                    values[partner_field] = self.env["tms.location"].browse(values[location_field]).partner_id.id
            if values.get("name", "New") == "New":
                values["name"] = self.env["ir.sequence"].next_by_code("transport.order") or "New"
            # State changes are always made by explicit workflow actions.
            values["state"] = "draft"
            values.setdefault("review_state", "none")
        orders = super().create(vals_list)
        # Preserve imports that still submit stops while establishing the order
        # endpoint as the single operational source of truth.
        for order in orders:
            stops = order.stop_ids.sorted("sequence")
            values = {}
            if not order.origin_location_id and stops:
                values["origin_location_id"] = stops[:1].location_id.id
                values["origin_partner_id"] = stops[:1].partner_id.id
            if not order.destination_location_id and stops:
                values["destination_location_id"] = stops[-1:].location_id.id
                values["destination_partner_id"] = stops[-1:].partner_id.id
            if values:
                order.with_context(transport_syncing_route=True).write(values)
        return orders

    @api.depends("planned_start", "planned_end", "actual_start", "actual_end")
    def _compute_duration_metrics(self):
        for order in self:
            order.planned_duration_hours = (
                (order.planned_end - order.planned_start).total_seconds() / 3600
                if order.planned_start and order.planned_end else 0.0
            )
            order.actual_duration_hours = (
                (order.actual_end - order.actual_start).total_seconds() / 3600
                if order.actual_start and order.actual_end else 0.0
            )
            order.duration_deviation_hours = order.actual_duration_hours - order.planned_duration_hours

    def _require_group(self, group_xmlid, message):
        if not self.env.is_superuser() and not self.env.user.has_group(group_xmlid):
            raise UserError(message)

    def _accepted_pod_missing(self):
        return self.filtered(lambda order: not order.pod_ids.filtered(lambda pod: pod.state == "accepted"))

    @api.onchange("origin_location_id", "destination_location_id")
    def _onchange_endpoints(self):
        """Mirror an edited route only into stops that have not happened yet."""
        for order in self:
            order._sync_pending_route_stops()

    @api.depends("cargo_ids.weight", "cargo_ids.volume", "cargo_ids.package_qty")
    def _compute_cargo_totals(self):
        for order in self:
            order.weight_total = sum(order.cargo_ids.mapped("weight"))
            order.volume_total = sum(order.cargo_ids.mapped("volume"))
            order.package_total = sum(order.cargo_ids.mapped("package_qty"))

    @api.depends("trip_ids", "incident_ids")
    def _compute_counts(self):
        for order in self:
            order.trip_count = len(order.trip_ids)
            order.incident_count = len(order.incident_ids)

    def _get_document_requirements(self, stage=None):
        self.ensure_one()
        domain = [
            ("company_id", "=", self.company_id.id),
            ("active", "=", True),
            ("operation_kind", "in", ("all", self.operation_kind)),
            ("execution_mode", "in", ("all", self.execution_mode)),
        ]
        if stage:
            domain.append(("blocking_stage", "=", stage))
        return self.env["tms.document.requirement"].search(domain)

    def _missing_document_requirements(self, stage=None):
        self.ensure_one()
        accepted_type_ids = set(
            self.document_ids.filtered(lambda document: document.state == "accepted").mapped("document_type_id").ids
        )
        return self._get_document_requirements(stage).filtered(
            lambda requirement: requirement.document_type_id.id not in accepted_type_ids
        )

    @api.depends("document_ids.state", "document_ids.document_type_id")
    def _compute_document_status(self):
        for order in self:
            requirements = order._get_document_requirements()
            missing = order._missing_document_requirements()
            order.document_missing_count = len(missing)
            order.document_status = "not_required" if not requirements else ("missing" if missing else "complete")

    @api.constrains("stop_ids", "state")
    def _check_stops_for_active_order(self):
        for order in self.filtered(lambda record: record.state not in ("draft", "cancelled")):
            if len(order.stop_ids) < 2:
                raise ValidationError(_("A transport order needs at least an origin and a destination."))

    @api.constrains("execution_mode", "carrier_id")
    def _check_subcontracted_carrier(self):
        # Carrier selection is an assignment decision, not a requirement to
        # capture a customer request or create its plan.  It is enforced by
        # tms.trip.action_assign immediately before execution.
        return True

    @api.onchange("execution_mode")
    def _onchange_execution_mode(self):
        """Keep mutually exclusive subcontractor data out of own-fleet orders."""
        for order in self:
            if order.execution_mode == "own":
                order.carrier_id = False
                order.external_driver_id = False
                order.external_vehicle_plate = False

    def write(self, vals):
        if "state" in vals and not self.env.context.get("transport_state_transition"):
            raise UserError(_("Use the transport workflow actions to change the operational state."))
        if "review_state" in vals and not self.env.context.get("transport_review_transition"):
            raise UserError(_("Use the review actions to change the review state."))
        if not self.env.is_superuser() and self.env.user.has_group("transport.group_transport_analyst") and not self.env.user.has_group("transport.group_transport_operations"):
            allowed = {"analyst_note", "analyst_id", "analyst_reviewed_at", "review_state"}
            if set(vals) - allowed:
                raise UserError(_("An Analyst can only record the analyst review on a transport order."))
        if not self.env.is_superuser() and self.env.user.has_group("transport.group_transport_finance") and not self.env.user.has_group("transport.group_transport_operations"):
            allowed = {"financial_note", "financial_reviewer_id", "financial_reviewed_at", "review_state"}
            if set(vals) - allowed:
                raise UserError(_("Financial can only record the financial review on a transport order."))
        if vals.get("execution_mode") == "own":
            vals = dict(vals, carrier_id=False, external_driver_id=False, external_vehicle_plate=False)
        vals = dict(vals)
        for location_field, partner_field in (
            ("origin_location_id", "origin_partner_id"),
            ("destination_location_id", "destination_partner_id"),
        ):
            if vals.get(location_field) and partner_field not in vals:
                vals[partner_field] = self.env["tms.location"].browse(vals[location_field]).partner_id.id
            elif vals.get(partner_field) and location_field not in vals:
                vals[location_field] = self.env["tms.location"]._get_or_create_from_partner(
                    self.env["res.partner"].browse(vals[partner_field]), self[:1].company_id
                ).id
        result = super().write(vals)
        if (
            not self.env.context.get("transport_syncing_route")
            and {"origin_location_id", "destination_location_id", "origin_partner_id", "destination_partner_id"} & set(vals)
        ):
            self._sync_pending_route_stops()
        return result

    def _sync_pending_route_stops(self):
        """Update only the two route endpoints while they are still plans.

        Stops with real execution data are historical evidence and are never
        overwritten.  Extra stops keep their sequence and their location.
        """
        for order in self:
            stops = order.stop_ids.sorted("sequence")
            if len(stops) < 2:
                continue
            candidates = ((stops[:1], order._endpoint_location("origin")), (stops[-1:], order._endpoint_location("destination")))
            for stop, location in candidates:
                if not location or stop.actual_arrival or stop.actual_service_start or stop.actual_departure:
                    continue
                if stop.location_id != location:
                    values = {"location_id": location.id, "partner_id": location.partner_id.id, "name": location.name}
                    if stop.id:
                        stop.with_context(transport_syncing_route=True).write(values)
                    else:
                        stop.update(values)

    def _route_stop_values(self, trip=False):
        self.ensure_one()
        origin = self._endpoint_location("origin")
        destination = self._endpoint_location("destination")
        values = [
            {
                "order_id": self.id, "sequence": 10,
                "name": origin.name, "location_id": origin.id, "partner_id": origin.partner_id.id,
                "stop_kind": "other",
            },
            {
                "order_id": self.id, "sequence": 20,
                "name": destination.name, "location_id": destination.id, "partner_id": destination.partner_id.id,
                "stop_kind": "other",
            },
        ]
        if trip:
            for value in values:
                value["trip_id"] = trip.id
        return values

    def _endpoint_location(self, endpoint):
        self.ensure_one()
        location = getattr(self, "%s_location_id" % endpoint)
        if location:
            return location
        partner = getattr(self, "%s_partner_id" % endpoint)
        if not partner:
            return self.env["tms.location"].browse()
        location = self.env["tms.location"]._get_or_create_from_partner(partner, self.company_id)
        self.with_context(transport_syncing_route=True).write({"%s_location_id" % endpoint: location.id})
        return location

    def _ensure_trip_stops(self, trip):
        """Attach a draft route to a trip or create the two default stops."""
        self.ensure_one()
        pending_stops = self.stop_ids.filtered(lambda stop: not stop.trip_id).sorted("sequence")
        if pending_stops:
            pending_stops.write({"trip_id": trip.id})
            self._sync_pending_route_stops()
        elif not trip.stop_ids:
            self.env["tms.stop"].create(self._route_stop_values(trip))

    def _validate_planning_data(self):
        for order in self:
            missing = []
            if not order.customer_id:
                missing.append(_("customer"))
            if not order.operation_kind:
                missing.append(_("operation type"))
            if not order.transport_mode:
                missing.append(_("FCL/LCL mode"))
            if not order._endpoint_location("origin"):
                missing.append(_("origin"))
            if not order._endpoint_location("destination"):
                missing.append(_("destination"))
            # The commercial service capture is completed by transport_finance.
            # Keep the standalone operational core installable without Account.
            if "tax_ids" in order.service_line_ids._fields and not order.service_line_ids:
                missing.append(_("at least one customer service"))
            if missing:
                raise ValidationError(_("Complete the following before planning: %s") % ", ".join(missing))

    def action_plan(self):
        """Plan the normal operation in one action and keep the user on Order."""
        self._require_group("transport.group_transport_operations", _("Only a Coordinator can plan a transport order."))
        for order in self:
            if order.state not in ("draft", "ready", "planned"):
                raise UserError(_("Only a draft or planned order can be planned."))
            order._validate_planning_data()
            active_trips = order.trip_ids.filtered(lambda trip: trip.state != "cancelled")
            # The legacy active-order constraint still protects data loaded by
            # integrations.  Seed its two execution stops before changing the
            # visible state, then attach them to the generated trip below.
            if not active_trips and len(order.stop_ids) < 2:
                self.env["tms.stop"].create(order._route_stop_values())
            # Trip creation accepts planned/legacy-ready orders.  Promote the
            # order first so the new one-step flow remains compatible with the
            # existing trip integrity constraint.
            if order.state != "planned":
                order.with_context(transport_state_transition=True).write({"state": "planned"})
            if not active_trips:
                trip = order._create_trip_from_order()
                order._ensure_trip_stops(trip)
                order.message_post(body=_("Trip %s was created automatically during planning.") % trip.name)
            order.message_post(body=_("Transport order planned."))
        return True

    def _check_documents(self, stage):
        for order in self:
            missing = order._missing_document_requirements(stage)
            if missing:
                raise ValidationError(
                    _("Missing required documents: %s") % ", ".join(missing.mapped("document_type_id.name"))
                )

    def action_mark_ready(self):
        """Legacy entry point kept for integrations installed before the UX flow."""
        self._require_group(
            "transport.group_transport_operations",
            _("Only a Coordinator can make a transport order ready for planning."),
        )
        for order in self:
            if order.state != "draft":
                raise UserError(_("Only draft transport orders can be marked ready."))
            if len(order.stop_ids) < 2:
                raise ValidationError(_("Add at least an origin and a destination before planning."))
            order._check_documents("ready")
            order.with_context(transport_state_transition=True).write({"state": "ready"})
            order.message_post(body=_("Transport order is ready for planning."))
        return True

    def action_create_trip(self):
        """Compatibility entry point that never creates a second active trip.

        Older integrations call this method after planning.  The confirmed
        Farletza rule is now one transport order to one operational trip, so an
        existing trip is returned instead of duplicating execution records.
        """
        self._require_group("transport.group_transport_operations", _("Only a Coordinator can create a trip."))
        self.ensure_one()
        active_trips = self.trip_ids.filtered(lambda trip: trip.state != "cancelled")
        if active_trips:
            trip = active_trips[:1]
            return {
                "type": "ir.actions.act_window", "res_model": "tms.trip",
                "res_id": trip.id, "view_mode": "form",
            }
        if self.state not in ("ready", "planned"):
            raise UserError(_("A trip can only be created for a planned order."))
        trip = self._create_trip_from_order()
        self._ensure_trip_stops(trip)
        self.with_context(transport_state_transition=True).write({"state": "planned"})
        self.message_post(body=_("Trip %s was created for the transport order.") % trip.name)
        return {
            "type": "ir.actions.act_window",
            "res_model": "tms.trip",
            "res_id": trip.id,
            "view_mode": "form",
        }

    def _create_trip_from_order(self):
        self.ensure_one()
        return self.env["tms.trip"].create({
            "company_id": self.company_id.id,
            "order_ids": [(6, 0, self.ids)],
            "execution_mode": self.execution_mode,
            "carrier_id": self.carrier_id.id,
            "external_driver_id": self.external_driver_id.id,
            "external_vehicle_plate": self.external_vehicle_plate,
            "planned_start": self.planned_start,
            "planned_end": self.planned_end,
        })

    def action_view_trips(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Trips"),
            "res_model": "tms.trip",
            "view_mode": "list,form",
            "domain": [("id", "in", self.trip_ids.ids)],
            "context": {"default_order_ids": [(6, 0, self.ids)]},
        }

    def action_view_incidents(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Incidents"),
            "res_model": "transport.incident",
            "view_mode": "list,form",
            "domain": [("order_id", "=", self.id)],
            "context": {"default_order_id": self.id},
        }

    def action_cancel(self):
        self._require_group("transport.group_transport_operations", _("Only a Coordinator can cancel an order."))
        for order in self:
            if order.state in ("in_progress", "delivered", "completed"):
                raise UserError(_("An order already in execution cannot be cancelled."))
            if order.trip_ids.filtered(lambda trip: trip.state not in ("draft", "assigned", "cancelled")):
                raise UserError(_("Cancel the active trip before cancelling the order."))
            order.with_context(transport_state_transition=True).write({"state": "cancelled"})
            order.message_post(body=_("Transport order cancelled."))
        return True

    def _sync_from_trips(self):
        for order in self.filtered(lambda record: record.state not in ("cancelled", "completed")):
            active_trips = order.trip_ids.filtered(lambda trip: trip.state != "cancelled")
            if not active_trips:
                continue
            states = set(active_trips.mapped("state"))
            values = {}
            if states & {"dispatched", "in_transit"}:
                values["state"] = "in_progress"
                if not order.actual_start:
                    values["actual_start"] = min(active_trips.filtered("actual_start").mapped("actual_start"), default=False)
            elif states & {"delivered", "completed"} and states <= {"delivered", "completed"}:
                values["state"] = "completed" if states == {"completed"} else "delivered"
                if states == {"completed"}:
                    values["actual_end"] = max(active_trips.mapped("actual_end"), default=False)
            elif states & {"assigned", "draft"}:
                values["state"] = "planned"
            if values and any(order[field] != value for field, value in values.items()):
                order.with_context(transport_state_transition=True).write(values)

    def action_submit_for_analysis(self):
        self._require_group(
            "transport.group_transport_operations",
            _("Only a Coordinator can submit an operation for analyst review."),
        )
        for order in self:
            if order.state != "completed":
                raise ValidationError(_("Only an operationally completed order can be sent to the Analyst."))
            if not order.actual_start or not order.actual_end:
                raise ValidationError(_("Record the real departure and arrival before analyst review."))
            if order._accepted_pod_missing():
                raise ValidationError(_("Accept a proof of delivery before analyst review."))
            order._check_documents("analysis")
            order.with_context(transport_review_transition=True).write({
                "review_state": "pending", "analyst_id": False,
                "analyst_reviewed_at": False, "analyst_note": False,
            })
            order.message_post(body=_("Operation submitted for analyst review."))
        return True

    def action_approve_analysis(self):
        self._require_group("transport.group_transport_analyst", _("Only an Analyst can approve this review."))
        for order in self:
            if order.review_state != "pending":
                raise UserError(_("Only an operation pending analyst review can be approved."))
            if order.incident_ids.filtered(lambda incident: incident.state == "open"):
                raise ValidationError(_("Resolve open operational incidents before analyst approval."))
            if order._accepted_pod_missing():
                raise ValidationError(_("An accepted proof of delivery is required for analyst approval."))
            order._check_documents("analysis")
            order.with_context(transport_review_transition=True).write({
                "review_state": "analyst_approved", "analyst_id": self.env.user.id,
                "analyst_reviewed_at": fields.Datetime.now(),
            })
            order.message_post(body=_("Analyst review approved; operation is ready for Financial."))
        return True

    def action_return_to_coordinator(self):
        self._require_group("transport.group_transport_analyst", _("Only an Analyst can return an operation."))
        for order in self:
            if order.review_state != "pending":
                raise UserError(_("Only an operation pending analyst review can be returned."))
            if not order.analyst_note:
                raise ValidationError(_("Enter the reason for returning the operation to the Coordinator."))
            order.with_context(transport_review_transition=True).write({
                "review_state": "returned", "analyst_id": self.env.user.id,
                "analyst_reviewed_at": fields.Datetime.now(),
            })
            order.message_post(body=_("Analyst returned the operation to the Coordinator: %s") % order.analyst_note)
        return True


class TransportStop(models.Model):
    _name = "tms.stop"
    _table = "transport_stop"
    _description = "Transport Stop"
    _order = "order_id, sequence, id"
    _check_company_auto = True

    order_id = fields.Many2one("tms.order", required=True, ondelete="cascade", check_company=True, index=True)
    trip_id = fields.Many2one("tms.trip", string="Execution trip", ondelete="set null", check_company=True, index=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    sequence = fields.Integer(default=10)
    stop_type_id = fields.Many2one("tms.stop.type", check_company=True)
    stop_kind = fields.Selection(STOP_KINDS, string="Stop type", default="other", required=True, index=True)
    name = fields.Char(required=True)
    location_id = fields.Many2one("tms.location", string="Location", check_company=True, index=True)
    # Legacy bridge: a stop can retain its old contact while it is migrated to
    # a physical location.  It is never required for new operational records.
    partner_id = fields.Many2one("res.partner", string="Related contact", check_company=True)
    contact_id = fields.Many2one("res.partner", string="Contact", check_company=True)
    planned_arrival = fields.Datetime()
    planned_departure = fields.Datetime()
    actual_arrival = fields.Datetime(readonly=True)
    actual_service_start = fields.Datetime(string="Actual service start")
    actual_service_end = fields.Datetime(string="Actual service end")
    actual_departure = fields.Datetime(readonly=True)
    appointment_kind = fields.Selection(APPOINTMENT_KINDS, string="Appointment type")
    appointment_datetime = fields.Datetime(string="Appointment")
    appointment_reference = fields.Char(string="Appointment reference")
    free_time_hours = fields.Float(string="Included free time (h)", default=0.0)
    standby_actual_hours = fields.Float(compute="_compute_standby", store=True, string="Actual service time (h)")
    standby_excess_hours = fields.Float(compute="_compute_standby", store=True, string="Billable Stand By (h)")
    standby_manual_override = fields.Boolean(string="Manual Stand By adjustment")
    standby_manual_hours = fields.Float(string="Adjusted Stand By (h)")
    standby_adjustment_reason = fields.Text(string="Stand By adjustment reason")
    instructions = fields.Text()

    _dates_check = models.Constraint(
        "CHECK(planned_departure IS NULL OR planned_arrival IS NULL OR planned_departure >= planned_arrival)",
        "The planned departure cannot be before the planned arrival.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            company = self.env["res.company"].browse(values.get("company_id"))
            if not company and values.get("order_id"):
                company = self.env["tms.order"].browse(values["order_id"]).company_id
            company = company or self.env.company
            if not values.get("location_id") and values.get("partner_id"):
                values["location_id"] = self.env["tms.location"]._get_or_create_from_partner(
                    self.env["res.partner"].browse(values["partner_id"]), company
                ).id
            if values.get("location_id"):
                location = self.env["tms.location"].browse(values["location_id"])
                values.setdefault("partner_id", location.partner_id.id)
                values.setdefault("name", location.name)
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        if vals.get("location_id") and "partner_id" not in vals:
            location = self.env["tms.location"].browse(vals["location_id"])
            vals.setdefault("partner_id", location.partner_id.id)
            vals.setdefault("name", location.name)
        elif vals.get("partner_id") and "location_id" not in vals:
            vals["location_id"] = self.env["tms.location"]._get_or_create_from_partner(
                self.env["res.partner"].browse(vals["partner_id"]), self[:1].company_id
            ).id
        return super().write(vals)

    @api.onchange("location_id")
    def _onchange_location_id(self):
        for stop in self:
            if stop.location_id:
                stop.name = stop.location_id.name
                stop.partner_id = stop.location_id.partner_id

    @api.constrains("location_id", "partner_id")
    def _check_location(self):
        for stop in self:
            if not stop.location_id and not stop.partner_id:
                raise ValidationError(_("A transport stop needs a physical location."))

    @api.depends("actual_service_start", "actual_service_end", "free_time_hours", "standby_manual_override", "standby_manual_hours")
    def _compute_standby(self):
        for stop in self:
            actual = 0.0
            if stop.actual_service_start and stop.actual_service_end:
                actual = max((stop.actual_service_end - stop.actual_service_start).total_seconds() / 3600, 0.0)
            stop.standby_actual_hours = actual
            calculated = max(actual - stop.free_time_hours, 0.0)
            stop.standby_excess_hours = stop.standby_manual_hours if stop.standby_manual_override else calculated

    @api.constrains("trip_id", "order_id")
    def _check_trip_order(self):
        for stop in self.filtered("trip_id"):
            if stop.order_id not in stop.trip_id.order_ids:
                raise ValidationError(_("The execution trip must execute this transport order."))

    @api.constrains("actual_service_start", "actual_service_end", "free_time_hours", "standby_manual_hours", "standby_manual_override", "standby_adjustment_reason")
    def _check_standby(self):
        for stop in self:
            if stop.actual_service_end and stop.actual_service_start and stop.actual_service_end < stop.actual_service_start:
                raise ValidationError(_("Actual service end cannot be before service start."))
            if stop.free_time_hours < 0 or stop.standby_manual_hours < 0:
                raise ValidationError(_("Stand By hours cannot be negative."))
            if stop.standby_manual_override and not stop.standby_adjustment_reason:
                raise ValidationError(_("Explain every manual Stand By adjustment."))


class TransportCargo(models.Model):
    _name = "tms.cargo"
    _table = "transport_cargo"
    _description = "Transport Cargo"
    _order = "order_id, sequence, id"
    _check_company_auto = True

    order_id = fields.Many2one("tms.order", required=True, ondelete="cascade", check_company=True, index=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one("product.product", check_company=True)
    description = fields.Char(required=True)
    package_qty = fields.Float(string="Packages")
    package_uom = fields.Char(string="Package Unit")
    weight = fields.Float(string="Weight (kg)")
    reference = fields.Char(string="Reference")
    volume = fields.Float(string="Volume (m³)")
    cargo_type = fields.Selection(
        [
            ("loose", "Loose cargo"), ("pallet", "Pallet"), ("container", "Container"),
            ("refrigerated", "Refrigerated"), ("dangerous", "Dangerous"),
            ("oversized", "Oversized"), ("other", "Other"),
        ],
        default="loose",
        required=True,
    )
    notes = fields.Text()

    _quantities_check = models.Constraint(
        "CHECK(package_qty >= 0 AND weight >= 0 AND volume >= 0)", "Cargo quantities cannot be negative."
    )


class TransportTrip(models.Model):
    _name = "tms.trip"
    _table = "transport_trip"
    _description = "Transport Trip"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "planned_start desc, id desc"
    _check_company_auto = True

    name = fields.Char(default="New", readonly=True, copy=False, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    order_ids = fields.Many2many("tms.order", "transport_trip_order_rel", "trip_id", "order_id")
    is_legacy_trip = fields.Boolean(readonly=True, copy=False, index=True)
    stop_ids = fields.One2many("tms.stop", "trip_id", string="Execution stops")
    primary_order_id = fields.Many2one("tms.order", compute="_compute_primary_order", store=True, index=True, string="Dispatch order")
    dispatch_customer_id = fields.Many2one(related="primary_order_id.customer_id", string="Customer", readonly=True)
    dispatch_operation_kind = fields.Selection(related="primary_order_id.operation_kind", string="Operation", readonly=True)
    dispatch_transport_mode = fields.Selection(related="primary_order_id.transport_mode", string="Mode", readonly=True)
    dispatch_movement_type = fields.Selection(related="primary_order_id.movement_type", string="Movement", readonly=True)
    dispatch_origin_location_id = fields.Many2one(
        related="primary_order_id.origin_location_id", string="Origin", readonly=True
    )
    dispatch_destination_location_id = fields.Many2one(
        related="primary_order_id.destination_location_id", string="Destination", readonly=True
    )
    execution_mode = fields.Selection(
        [("own", "Own Fleet"), ("subcontracted", "Subcontracted")], default="own", required=True, tracking=True
    )
    carrier_id = fields.Many2one("res.partner", string="Carrier", check_company=True, tracking=True)
    external_driver_id = fields.Many2one("res.partner", string="External Driver", check_company=True, tracking=True)
    external_driver_identification = fields.Char(
        related="external_driver_id.vat", string="Driver identification", readonly=True,
    )
    external_vehicle_plate = fields.Char(string="External Vehicle Plate", tracking=True)
    chassis_reference = fields.Char(string="Chassis", tracking=True)
    planned_start = fields.Datetime(required=True, tracking=True, index=True)
    planned_end = fields.Datetime(tracking=True)
    actual_start = fields.Datetime(readonly=True, tracking=True)
    actual_end = fields.Datetime(readonly=True, tracking=True)
    actual_delivery_at = fields.Datetime(string="Actual delivery", readonly=True, copy=False, tracking=True)
    delivery_performance = fields.Selection(
        [("on_time", "On time"), ("late", "Late")],
        string="Delivery punctuality", compute="_compute_delivery_performance", store=True, index=True,
    )
    pending_pod_count = fields.Integer(compute="_compute_pending_pod_count", string="Pending proofs of delivery")
    is_delayed = fields.Boolean(compute="_compute_operational_indicators", string="Delayed")
    has_open_incident = fields.Boolean(compute="_compute_operational_indicators", string="Open incident")
    state = fields.Selection(
        [
            ("draft", "Draft"), ("assigned", "Resources assigned"), ("dispatched", "Dispatched"),
            ("in_transit", "In transit"), ("delivered", "Delivered"),
            ("completed", "Completed"), ("cancelled", "Cancelled"),
        ],
        default="draft", required=True, readonly=True, tracking=True, index=True,
    )
    notes = fields.Text()

    @api.depends("order_ids")
    def _compute_primary_order(self):
        for trip in self:
            trip.primary_order_id = trip.order_ids[:1]

    @api.depends("actual_delivery_at", "planned_end")
    def _compute_delivery_performance(self):
        for trip in self:
            trip.delivery_performance = (
                ("late" if trip.actual_delivery_at > trip.planned_end else "on_time")
                if trip.actual_delivery_at and trip.planned_end else False
            )

    @api.depends("state", "order_ids.pod_ids.state")
    def _compute_pending_pod_count(self):
        for trip in self:
            trip.pending_pod_count = len(trip.order_ids._accepted_pod_missing()) if trip.state == "delivered" else 0

    @api.depends("planned_end", "state", "order_ids.incident_ids.state")
    def _compute_operational_indicators(self):
        now = fields.Datetime.now()
        for trip in self:
            trip.is_delayed = bool(
                trip.planned_end and trip.planned_end < now
                and trip.state not in ("delivered", "completed", "cancelled")
            )
            trip.has_open_incident = bool(trip.order_ids.mapped("incident_ids").filtered(
                lambda incident: incident.state == "open"
            ))

    _planned_dates_check = models.Constraint(
        "CHECK(planned_end IS NULL OR planned_end >= planned_start)",
        "The planned end cannot be before the planned start.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if "service_order_ids" not in self._fields:
                values["is_legacy_trip"] = False
            if values.get("name", "New") == "New":
                values["name"] = self.env["ir.sequence"].next_by_code("transport.trip") or "New"
            if not values.get("is_legacy_trip"):
                values["state"] = "draft"
        trips = super().create(vals_list)
        for trip in trips.filtered(lambda item: not item.is_legacy_trip):
            if not trip.order_ids:
                raise ValidationError(_("A transport trip requires at least one order."))
            invalid_orders = trip.order_ids.filtered(lambda order: order.state not in ("ready", "planned", "in_progress"))
            if invalid_orders:
                raise ValidationError(_("A trip can only be created for orders ready or in planning: %s") % ", ".join(invalid_orders.mapped("name")))
        return trips

    def write(self, vals):
        if "is_legacy_trip" in vals:
            raise UserError(_("The trip workflow cannot be changed after creation."))
        if ("state" in vals and not self.env.context.get("transport_state_transition")
                and self.filtered(lambda trip: not trip.is_legacy_trip)):
            raise UserError(_("Use the trip workflow actions to change the trip state."))
        if vals.get("execution_mode") == "own":
            vals = dict(vals, carrier_id=False, external_driver_id=False, external_vehicle_plate=False)
        return super().write(vals)

    @api.constrains("execution_mode", "carrier_id")
    def _check_subcontracted_carrier(self):
        # A planned subcontracted trip can wait for carrier confirmation.
        # action_assign keeps the execution boundary strict.
        return True

    @api.constrains("order_ids", "execution_mode", "company_id", "is_legacy_trip")
    def _check_orders_match_execution(self):
        for trip in self:
            if trip.is_legacy_trip:
                if trip.order_ids:
                    raise ValidationError(_("A historical trip cannot be linked to current transport orders."))
                continue
            if not trip.order_ids:
                raise ValidationError(_("A transport trip requires at least one order."))
            if trip.order_ids.filtered(lambda order: order.company_id != trip.company_id):
                raise ValidationError(_("All orders on a trip must belong to the trip company."))
            if trip.order_ids.filtered(lambda order: order.execution_mode != trip.execution_mode):
                raise ValidationError(_("All orders on a trip must use the same execution mode as the trip."))

    @api.constrains("order_ids", "state")
    def _check_one_active_trip_per_order(self):
        """Protect new writes while leaving pre-existing historical links intact."""
        for trip in self.filtered(lambda record: record.state != "cancelled"):
            for order in trip.order_ids:
                duplicate = self.search_count([
                    ("id", "!=", trip.id), ("order_ids", "in", order.id),
                    ("state", "!=", "cancelled"),
                ])
                if duplicate:
                    raise ValidationError(_(
                        "Transport order %s already has an active trip. "
                        "A transport order can contain only one trip."
                    ) % order.display_name)

    @api.onchange("execution_mode")
    def _onchange_execution_mode(self):
        for trip in self:
            if trip.execution_mode == "own":
                trip.carrier_id = False
                trip.external_driver_id = False
                trip.external_vehicle_plate = False

    def _transition(self, allowed_states, target_state, message):
        self.env["tms.order"]._require_group(
            "transport.group_transport_operations", _("Only a Coordinator can execute a transport trip.")
        )
        for trip in self:
            if trip.is_legacy_trip or trip.state not in allowed_states:
                raise UserError(_("This action is not available from the current trip state."))
            values = {"state": target_state}
            if target_state == "dispatched" and not trip.actual_start:
                values["actual_start"] = fields.Datetime.now()
            if target_state == "delivered":
                values["actual_delivery_at"] = fields.Datetime.now()
            if target_state == "completed":
                values["actual_end"] = fields.Datetime.now()
            trip.with_context(transport_state_transition=True).write(values)
            trip.message_post(body=message)
        self.mapped("order_ids")._sync_from_trips()
        return True

    def action_assign(self):
        for trip in self:
            if trip.execution_mode == "subcontracted" and not trip.carrier_id:
                raise ValidationError(_("Select a carrier before assigning a subcontracted trip."))
        return self._transition(("draft",), "assigned", _("Resources assigned."))

    def action_open_assignment(self):
        """Small board action: open only the resource assignment form."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "res_model": "tms.trip",
            "res_id": self.id, "view_mode": "form",
            "context": {"transport_assignment": True},
        }

    def action_dispatch(self):
        self.mapped("order_ids")._check_documents("dispatch")
        return self._transition(("assigned",), "dispatched", _("Trip dispatched."))

    def action_start_transit(self):
        return self._transition(("dispatched",), "in_transit", _("Trip started transit."))

    def action_start_execution(self):
        """Start execution from the board without exposing two technical states."""
        for trip in self:
            if trip.state == "assigned":
                trip.action_dispatch()
            if trip.state == "dispatched":
                trip.action_start_transit()
        return True

    def action_deliver(self):
        return self._transition(("dispatched", "in_transit"), "delivered", _("Trip delivery recorded."))

    def action_complete(self):
        missing_pod = self.mapped("order_ids")._accepted_pod_missing()
        if missing_pod:
            raise ValidationError(_("Accept a proof of delivery before completing the trip: %s") % ", ".join(missing_pod.mapped("name")))
        return self._transition(("delivered",), "completed", _("Trip operationally completed."))

    def action_cancel(self):
        return self._transition(("draft", "assigned"), "cancelled", _("Trip cancelled."))


class TransportEvent(models.Model):
    _name = "transport.event"
    _description = "Transport Event"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "event_datetime desc, id desc"
    _check_company_auto = True

    order_id = fields.Many2one("tms.order", required=True, ondelete="cascade", check_company=True, index=True)
    trip_id = fields.Many2one("tms.trip", ondelete="set null", check_company=True, index=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    event_type_id = fields.Many2one("tms.event.type", required=True, check_company=True, index=True)
    stop_id = fields.Many2one("tms.stop", check_company=True)
    event_datetime = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    user_id = fields.Many2one("res.users", required=True, default=lambda self: self.env.user)
    location = fields.Char()
    reference = fields.Char()
    notes = fields.Text()
    attachment_ids = fields.Many2many("ir.attachment", string="Evidence")

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        for event in events.filtered(lambda record: record.stop_id and record.event_type_id.stop_effect != "none"):
            field_name = "actual_arrival" if event.event_type_id.stop_effect == "arrival" else "actual_departure"
            if not event.stop_id[field_name] or event.event_datetime < event.stop_id[field_name]:
                event.stop_id[field_name] = event.event_datetime
        return events

    @api.constrains("stop_id", "order_id", "trip_id")
    def _check_event_relations(self):
        for event in self:
            if event.stop_id and event.stop_id.order_id != event.order_id:
                raise ValidationError(_("The event stop must belong to its transport order."))
            if event.trip_id and event.order_id not in event.trip_id.order_ids:
                raise ValidationError(_("The event order must belong to its trip."))


class TransportIncident(models.Model):
    _name = "transport.incident"
    _description = "Transport Incident"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "incident_datetime desc, id desc"
    _check_company_auto = True

    order_id = fields.Many2one("tms.order", required=True, ondelete="cascade", check_company=True, index=True)
    trip_id = fields.Many2one("tms.trip", ondelete="set null", check_company=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    incident_type_id = fields.Many2one("tms.incident.type", required=True, check_company=True)
    incident_datetime = fields.Datetime(required=True, default=fields.Datetime.now)
    responsible_id = fields.Many2one("res.users", default=lambda self: self.env.user)
    description = fields.Text(required=True)
    estimated_cost = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="order_id.company_id.currency_id")
    state = fields.Selection(
        [("open", "Open"), ("resolved", "Resolved")], default="open", required=True, tracking=True
    )
    attachment_ids = fields.Many2many("ir.attachment", string="Evidence")

    _cost_check = models.Constraint("CHECK(estimated_cost >= 0)", "The estimated cost cannot be negative.")

    @api.constrains("trip_id", "order_id")
    def _check_trip_order(self):
        for incident in self:
            if incident.trip_id and incident.order_id not in incident.trip_id.order_ids:
                raise ValidationError(_("The incident order must belong to its trip."))


class TransportDocument(models.Model):
    _name = "tms.document"
    _table = "transport_document"
    _description = "Transport Document"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "document_date desc, id desc"
    _check_company_auto = True

    order_id = fields.Many2one("tms.order", required=True, ondelete="cascade", check_company=True, index=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    document_type_id = fields.Many2one("tms.document.type", required=True, check_company=True)
    reference = fields.Char()
    document_date = fields.Date(default=fields.Date.context_today)
    expiry_date = fields.Date()
    state = fields.Selection(
        [("draft", "Draft"), ("accepted", "Accepted"), ("rejected", "Rejected")],
        default="draft", required=True, tracking=True,
    )
    attachment_ids = fields.Many2many("ir.attachment", string="Files", required=True)
    notes = fields.Text()

    @api.constrains("expiry_date", "document_date")
    def _check_expiry(self):
        for document in self:
            if document.expiry_date and document.document_date and document.expiry_date < document.document_date:
                raise ValidationError(_("The expiry date cannot be before the document date."))


class TransportPOD(models.Model):
    _name = "transport.pod"
    _description = "Proof of Delivery"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "delivered_at desc, id desc"
    _check_company_auto = True

    order_id = fields.Many2one("tms.order", required=True, ondelete="cascade", check_company=True, index=True)
    trip_id = fields.Many2one("tms.trip", ondelete="set null", check_company=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    received_by = fields.Char(required=True, tracking=True)
    delivered_at = fields.Datetime(required=True, default=fields.Datetime.now, tracking=True)
    exception_notes = fields.Text()
    attachment_ids = fields.Many2many("ir.attachment", string="Evidence", required=True)
    state = fields.Selection(
        [("draft", "Draft"), ("accepted", "Accepted"), ("rejected", "Rejected")],
        default="draft", required=True, tracking=True,
    )

    @api.constrains("trip_id", "order_id")
    def _check_trip_order(self):
        for pod in self:
            if pod.trip_id and pod.order_id not in pod.trip_id.order_ids:
                raise ValidationError(_("The proof of delivery order must belong to its trip."))
