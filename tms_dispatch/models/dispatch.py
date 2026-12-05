from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

class TmsTrip(models.Model):
    _inherit = "tms.trip"
    service_order_ids = fields.Many2many(
        "sale.order", "tms_trip_service_order_rel", "trip_id", "service_order_id",
        string="Órdenes de servicio", tracking=True,
    )
    carrier_profile_id = fields.Many2one("tms.carrier.profile", check_company=True, tracking=True)
    vehicle_id = fields.Many2one("fleet.vehicle", tracking=True, index=True)
    trailer_id = fields.Many2one("fleet.vehicle", tracking=True)
    driver_id = fields.Many2one("tms.carrier.driver", check_company=True, tracking=True, index=True)
    resource_source = fields.Selection(
        [
            ("unassigned", "Sin asignar"),
            ("external", "Proveedor externo"),
            ("own", "Flota propia"),
        ],
        compute="_compute_resource_source",
        store=True,
        index=True,
        string="Origen de recursos",
    )
    planned_departure = fields.Datetime(related="planned_start", readonly=False, store=True, index=True)
    planned_arrival = fields.Datetime(related="planned_end", readonly=False, store=True, index=True)
    actual_departure = fields.Datetime(related="actual_start", readonly=False)
    actual_arrival = fields.Datetime(related="actual_delivery_at", readonly=False)
    origin_id = fields.Many2one("res.partner", tracking=True)
    destination_id = fields.Many2one("res.partner", tracking=True)
    distance_planned = fields.Float()
    distance_actual = fields.Float()
    weight_capacity = fields.Float()
    volume_capacity = fields.Float()
    weight_used = fields.Float(compute="_compute_capacity_used", store=True)
    volume_used = fields.Float(compute="_compute_capacity_used", store=True)
    empty_km = fields.Float()
    overcapacity_approved = fields.Boolean(tracking=True)
    overcapacity_approved_by_id = fields.Many2one("res.users", readonly=True)
    leg_ids = fields.One2many("tms.trip.leg", "trip_id")
    legacy_stop_ids = fields.One2many("tms.trip.stop", "trip_id")
    load_ids = fields.One2many("tms.load", "trip_id")
    state = fields.Selection(
        selection_add=[("planned", "Planificado"), ("ready", "Listo"), ("arrived", "Arribado")],
        ondelete={"planned": "set default", "ready": "set default", "arrived": "set default"},
    )

    @api.depends(
        "carrier_profile_id",
        "vehicle_id",
        "driver_id",
        "driver_id.employee_id",
        "driver_id.partner_id",
    )
    def _compute_resource_source(self):
        for trip in self:
            if trip.carrier_profile_id or trip.driver_id.partner_id:
                trip.resource_source = "external"
            elif trip.vehicle_id or trip.driver_id.employee_id:
                trip.resource_source = "own"
            else:
                trip.resource_source = "unassigned"

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            legacy = bool({"service_order_ids", "planned_departure", "legacy_stop_ids"} & values.keys())
            values["is_legacy_trip"] = legacy
            if not legacy:
                continue
            if "planned_departure" in values:
                values["planned_start"] = values.pop("planned_departure")
            if "planned_arrival" in values:
                values["planned_end"] = values.pop("planned_arrival")
            if not values.get("origin_id") or not values.get("destination_id") or not values.get("planned_end"):
                raise ValidationError(_("Indique origen, destino y llegada planificada del viaje histórico."))
            if values.get("name", "/") in ("/", "New"):
                values["name"] = self.env["ir.sequence"].next_by_code("tms.trip") or "/"
        return super().create(vals_list)

    @api.constrains("service_order_ids", "is_legacy_trip", "origin_id", "destination_id", "planned_end")
    def _check_legacy_trip_route(self):
        for trip in self:
            if trip.is_legacy_trip:
                if not trip.origin_id or not trip.destination_id or not trip.planned_end:
                    raise ValidationError(_("Indique origen, destino y llegada planificada del viaje histórico."))
            elif trip.service_order_ids:
                raise ValidationError(_("Use las órdenes de transporte para los viajes vigentes."))

    @api.depends("load_ids.line_ids.weight", "load_ids.line_ids.volume")
    def _compute_capacity_used(self):
        for trip in self:
            trip.weight_used = sum(trip.load_ids.line_ids.mapped("weight"))
            trip.volume_used = sum(trip.load_ids.line_ids.mapped("volume"))

    @api.constrains("weight_used", "volume_used", "weight_capacity", "volume_capacity", "overcapacity_approved")
    def _check_capacity(self):
        for trip in self:
            exceeded = (
                    (trip.weight_capacity and trip.weight_used > trip.weight_capacity)
                    or (trip.volume_capacity and trip.volume_used > trip.volume_capacity)
            )
            if exceeded and not trip.overcapacity_approved:
                raise ValidationError(_("El viaje excede su capacidad y requiere aprobación."))

    @api.constrains("vehicle_id", "driver_id", "planned_departure", "planned_arrival", "state")
    def _check_resource_overlap(self):
        for trip in self.filtered(lambda item: item.is_legacy_trip and item.state not in ("draft", "cancelled", "completed")):
            overlap_domain = [
                ("id", "!=", trip.id),
                ("company_id", "=", trip.company_id.id),
                ("is_legacy_trip", "=", True),
                ("state", "not in", ("cancelled", "completed")),
                ("planned_departure", "<", trip.planned_arrival),
                ("planned_arrival", ">", trip.planned_departure),
            ]
            if trip.vehicle_id and self.search_count(overlap_domain + [("vehicle_id", "=", trip.vehicle_id.id)]):
                raise ValidationError(_("El vehículo ya está asignado en el intervalo planificado."))
            if trip.driver_id and self.search_count(overlap_domain + [("driver_id", "=", trip.driver_id.id)]):
                raise ValidationError(_("El conductor ya está asignado en el intervalo planificado."))

    def action_approve_overcapacity(self):
        if not self.env.user.has_group("tms_core.tms_group_manager"):
            raise UserError(_("Solo un gerente puede aprobar sobrecapacidad."))
        self.write({"overcapacity_approved": True, "overcapacity_approved_by_id": self.env.user.id})

    def _check_resources(self):
        self.ensure_one()
        if not self.vehicle_id or not self.driver_id:
            raise ValidationError(_("Asigne vehículo y conductor."))
        if self.resource_source == "external" and not self.carrier_profile_id:
            raise ValidationError(_("Los recursos externos requieren un proveedor transportista."))
        if self.carrier_profile_id and not self.driver_id.partner_id:
            raise ValidationError(_("El conductor de un proveedor externo debe ser un contacto externo."))
        if self.resource_source == "own" and not self.driver_id.employee_id:
            raise ValidationError(_("El conductor de flota propia debe estar vinculado a un empleado."))
        self.driver_id.check_eligible()
        if self.carrier_profile_id:
            self.carrier_profile_id.check_eligible()
            carrier_vehicle = self.carrier_profile_id.vehicle_ids.filtered(
                lambda item: item.vehicle_id == self.vehicle_id
            )[:1]
            if not carrier_vehicle:
                raise ValidationError(_("El vehículo no pertenece al transportista asignado."))
            carrier_vehicle.check_eligible()
        return True

    def action_plan(self):
        for trip in self:
            if not trip.is_legacy_trip or not trip.service_order_ids or not trip.leg_ids or not trip.legacy_stop_ids:
                raise ValidationError(_("El viaje requiere órdenes, tramos y paradas."))
        self.write({"state": "planned"})

    def action_assign(self):
        historical = self.filtered("is_legacy_trip")
        for trip in historical:
            if trip.state != "planned":
                raise UserError(_("Solo un viaje planificado puede asignarse."))
            trip._check_resources()
        if historical:
            historical.write({"state": "assigned"})
        return super(TmsTrip, self - historical).action_assign() if self - historical else True

    def action_ready(self):
        for trip in self:
            if not trip.is_legacy_trip or trip.state != "assigned":
                raise UserError(_("Solo un viaje asignado puede quedar listo."))
            trip._check_resources()
        self.write({"state": "ready"})

    def action_dispatch(self):
        historical = self.filtered("is_legacy_trip")
        for trip in historical:
            if trip.state != "ready":
                raise UserError(_("Solo un viaje listo puede despacharse."))
            trip._check_resources()
            trip.state = "dispatched"
            for order in trip.service_order_ids.filtered(lambda item: item.tms_state == "assigned"):
                order.action_dispatch()
        return super(TmsTrip, self - historical).action_dispatch() if self - historical else True

    def action_start_transit(self):
        historical = self.filtered("is_legacy_trip")
        for trip in historical:
            if trip.state != "dispatched":
                raise UserError(_("El viaje debe estar despachado."))
            trip.write({"state": "in_transit", "actual_departure": fields.Datetime.now()})
            for order in trip.service_order_ids.filtered(lambda item: item.tms_state == "dispatched"):
                order.action_start_transit()
        return super(TmsTrip, self - historical).action_start_transit() if self - historical else True

    def action_arrive(self):
        for trip in self:
            if not trip.is_legacy_trip or trip.state != "in_transit":
                raise UserError(_("El viaje debe estar en tránsito."))
            trip.write({"state": "arrived", "actual_arrival": fields.Datetime.now()})

    def action_complete(self):
        historical = self.filtered("is_legacy_trip")
        for trip in historical:
            if trip.state != "arrived":
                raise UserError(_("El viaje debe haber arribado."))
            trip.write({"state": "completed", "actual_end": fields.Datetime.now()})
        return super(TmsTrip, self - historical).action_complete() if self - historical else True


class TmsTripLeg(models.Model):
    _name = "tms.trip.leg"
    _description = "Tramo de viaje TMS"
    _order = "trip_id, sequence, id"

    trip_id = fields.Many2one("tms.trip", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    service_order_ids = fields.Many2many("sale.order", string="Órdenes")
    origin_id = fields.Many2one("res.partner", required=True)
    destination_id = fields.Many2one("res.partner", required=True)
    planned_departure = fields.Datetime(required=True)
    planned_arrival = fields.Datetime(required=True)
    actual_departure = fields.Datetime()
    actual_arrival = fields.Datetime()
    distance = fields.Float()
    state = fields.Selection(
        [("pending", "Pendiente"), ("active", "Activo"), ("completed", "Completado"),
         ("cancelled", "Cancelado")],
        default="pending",
        required=True,
    )
    company_id = fields.Many2one(related="trip_id.company_id", store=True, index=True)


class TmsTripStop(models.Model):
    _name = "tms.trip.stop"
    _description = "Parada de viaje TMS"
    _order = "trip_id, sequence, id"

    trip_id = fields.Many2one("tms.trip", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    stop_type = fields.Selection(
        [("pickup", "Retiro"), ("delivery", "Entrega"), ("checkpoint", "Control"),
         ("rest", "Descanso"), ("return", "Retorno")],
        required=True,
    )
    partner_id = fields.Many2one("res.partner", required=True)
    service_order_ids = fields.Many2many("sale.order", string="Órdenes")
    window_start = fields.Datetime()
    window_end = fields.Datetime()
    planned_arrival = fields.Datetime()
    actual_arrival = fields.Datetime()
    actual_departure = fields.Datetime()
    state = fields.Selection(
        [("pending", "Pendiente"), ("arrived", "Arribado"), ("completed", "Completado"),
         ("skipped", "Omitido")],
        default="pending",
        required=True,
    )
    company_id = fields.Many2one(related="trip_id.company_id", store=True, index=True)


class TmsLoad(models.Model):
    _name = "tms.load"
    _description = "Carga consolidada TMS"
    _order = "trip_id, id"

    name = fields.Char(required=True)
    trip_id = fields.Many2one("tms.trip", required=True, ondelete="cascade", index=True)
    line_ids = fields.One2many("tms.load.line", "load_id")
    company_id = fields.Many2one(related="trip_id.company_id", store=True, index=True)


class TmsLoadLine(models.Model):
    _name = "tms.load.line"
    _description = "Línea de carga TMS"
    _order = "load_id, id"

    load_id = fields.Many2one("tms.load", required=True, ondelete="cascade", index=True)
    service_order_id = fields.Many2one("sale.order", required=True, ondelete="restrict", index=True)
    description = fields.Char(required=True)
    quantity = fields.Float(default=1)
    weight = fields.Float()
    volume = fields.Float()
    company_id = fields.Many2one(related="load_id.company_id", store=True, index=True)


class TmsResourceAssignment(models.Model):
    _name = "tms.resource.assignment"
    _description = "Asignación de recursos TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "planned_start desc, id desc"

    trip_id = fields.Many2one("tms.trip", required=True, ondelete="cascade", index=True)
    carrier_id = fields.Many2one("tms.carrier.profile", check_company=True, tracking=True)
    vehicle_id = fields.Many2one("fleet.vehicle", required=True, tracking=True)
    driver_id = fields.Many2one("tms.carrier.driver", required=True, check_company=True, tracking=True)
    planned_start = fields.Datetime(related="trip_id.planned_departure", store=True, index=True)
    planned_end = fields.Datetime(related="trip_id.planned_arrival", store=True, index=True)
    state = fields.Selection(
        [("draft", "Borrador"), ("validated", "Validada"), ("cancelled", "Cancelada")],
        default="draft",
        tracking=True,
    )
    company_id = fields.Many2one(related="trip_id.company_id", store=True, index=True)

    def action_validate(self):
        for assignment in self:
            assignment.trip_id._check_resources()
        self.write({"state": "validated"})


class TmsVehicleAvailability(models.Model):
    _name = "tms.vehicle.availability"
    _description = "Disponibilidad de vehículo TMS"
    _order = "date_start desc"

    vehicle_id = fields.Many2one("fleet.vehicle", required=True, index=True)
    date_start = fields.Datetime(required=True, index=True)
    date_end = fields.Datetime(required=True, index=True)
    availability_type = fields.Selection(
        [("available", "Disponible"), ("maintenance", "Mantenimiento"),
         ("blocked", "Bloqueado"), ("reserved", "Reservado")],
        required=True,
    )
    notes = fields.Text()
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )


class TmsDriverAvailability(models.Model):
    _name = "tms.driver.availability"
    _description = "Disponibilidad de conductor TMS"
    _order = "date_start desc"

    driver_id = fields.Many2one("tms.carrier.driver", required=True, index=True)
    date_start = fields.Datetime(required=True, index=True)
    date_end = fields.Datetime(required=True, index=True)
    availability_type = fields.Selection(
        [("available", "Disponible"), ("leave", "Licencia"), ("blocked", "Bloqueado"),
         ("reserved", "Reservado")],
        required=True,
    )
    notes = fields.Text()
    company_id = fields.Many2one(related="driver_id.company_id", store=True, index=True)


class TmsDispatchPlan(models.Model):
    _name = "tms.dispatch.plan"
    _description = "Plan de despacho TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "plan_date desc, id desc"

    name = fields.Char(required=True)
    plan_date = fields.Date(required=True, default=fields.Date.context_today, index=True)
    branch_id = fields.Many2one("tms.branch", required=True, check_company=True)
    trip_ids = fields.Many2many("tms.trip", string="Viajes")
    state = fields.Selection(
        [("draft", "Borrador"), ("validated", "Validado"), ("released", "Liberado"),
         ("closed", "Cerrado")],
        default="draft",
        tracking=True,
    )
    company_id = fields.Many2one(related="branch_id.company_id", store=True, index=True)

    def action_validate(self):
        for plan in self:
            if not plan.trip_ids:
                raise ValidationError(_("El plan requiere viajes."))
            for trip in plan.trip_ids:
                trip._check_resources()
        self.write({"state": "validated"})
