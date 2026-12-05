from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class TmsServiceOrder(models.Model):
    _inherit = "sale.order"

    is_transport_service = fields.Boolean(
        string="Es servicio de transporte",
        default=True,
        tracking=True,
    )


class TmsCarrierServiceOrder(models.Model):
    _inherit = "tms.carrier.service.order"

    resource_registration_state = fields.Selection(
        related="resource_assignment_id.operations_state",
        store=True,
        index=True,
    )
    operational_trip_id = fields.Many2one(
        related="resource_assignment_id.trip_id",
        store=True,
    )
    transport_guide_id = fields.Many2one(
        related="resource_assignment_id.transport_guide_id",
        store=True,
    )


class TmsCarrierResourceAssignment(models.Model):
    _inherit = "tms.carrier.resource.assignment"

    operations_state = fields.Selection(
        [
            ("pending", "Pendiente de registro"),
            ("registered", "Registrada en TMS"),
        ],
        default="pending",
        required=True,
        tracking=True,
        index=True,
    )
    registered_at = fields.Datetime(readonly=True, copy=False, index=True)
    registered_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    trip_id = fields.Many2one(
        "tms.trip",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )
    operational_assignment_id = fields.Many2one(
        "tms.resource.assignment",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )
    transport_guide_id = fields.Many2one(
        "tms.transport.guide",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    def write(self, values):
        protected_fields = {
            "operations_state",
            "registered_at",
            "registered_by_id",
            "trip_id",
            "operational_assignment_id",
            "transport_guide_id",
        }
        if protected_fields.intersection(values) and not self.env.context.get(
                "tms_operations_registration"
        ):
            raise UserError(
                _("La confirmación operativa solo puede realizarse mediante su acción.")
            )
        return super().write(values)

    def action_register_in_tms(self):
        actor = self.env.user
        self._check_operations_authorization(actor)
        for provider_assignment in self:
            provider_order = provider_assignment.carrier_service_order_id
            if provider_assignment.operations_state != "pending":
                raise UserError(_("Los recursos ya fueron registrados en el TMS."))
            if provider_assignment.state != "assigned":
                raise ValidationError(_("La asignación del proveedor no está activa."))
            if (
                    provider_order.state != "accepted"
                    or provider_order.resource_state != "assigned"
            ):
                raise ValidationError(
                    _("La orden no está aceptada con recursos asignados.")
                )
            provider_assignment.vehicle_id.check_eligible()
            provider_assignment.driver_id.check_eligible()
            provider_assignment.carrier_profile_id.check_eligible(
                provider_order.cargo_mode
            )

            # La elevación está acotada a crear los registros operativos validados
            # porque Comercial/Operaciones no reciben permisos CRUD generales de planificación.
            trip = self.env["tms.trip"].sudo().create(
                provider_assignment._trip_values()
            )
            trip.sudo().action_plan()
            trip.sudo().action_assign()
            operational_assignment = self.env["tms.resource.assignment"].sudo().create(
                {
                    "trip_id": trip.id,
                    "carrier_id": provider_assignment.carrier_profile_id.id,
                    "vehicle_id": provider_assignment.vehicle_id.vehicle_id.id,
                    "driver_id": provider_assignment.driver_id.id,
                }
            )
            operational_assignment.sudo().action_validate()
            provider_assignment.with_context(
                tms_operations_registration=True
            ).sudo().write(
                {
                    "operations_state": "registered",
                    "registered_at": fields.Datetime.now(),
                    "registered_by_id": actor.id,
                    "trip_id": trip.id,
                    "operational_assignment_id": operational_assignment.id,
                }
            )
            provider_order.sudo().message_post(
                body=_(
                    "Recursos registrados en TMS por %(user)s. Viaje: %(trip)s.",
                    user=actor.display_name,
                    trip=trip.name,
                )
            )
            if provider_order.resources_activity_id.exists():
                provider_order.resources_activity_id.sudo().action_done()
                provider_order.sudo().write({"resources_activity_id": False})
            provider_assignment._generate_guides_when_order_complete()
        return True

    def _check_operations_authorization(self, actor):
        allowed = (
                actor.has_group("tms_core.tms_group_operations")
                or actor.has_group("tms_core.tms_group_planner")
                or actor.has_group("tms_core.tms_group_manager")
                or actor.has_group("base.group_system")
                or actor.has_group("tms_core.tms_group_commercial")
        )
        if not allowed:
            raise AccessError(
                _("No tiene permisos para registrar recursos operativos.")
            )
        if not (
                actor.has_group("tms_core.tms_group_operations")
                or actor.has_group("tms_core.tms_group_planner")
                or actor.has_group("tms_core.tms_group_manager")
                or actor.has_group("base.group_system")
        ):
            foreign = self.filtered(
                lambda assignment: (
                        assignment.carrier_service_order_id.service_order_id.account_manager_id
                        != actor
                )
            )
            if foreign:
                raise AccessError(
                    _("Solo puede registrar recursos de sus propias cuentas.")
                )
        return True

    def _trip_values(self):
        self.ensure_one()
        provider_order = self.carrier_service_order_id
        service_order = provider_order.service_order_id
        return {
            "company_id": provider_order.company_id.id,
            "service_order_ids": [(6, 0, service_order.ids)],
            "carrier_profile_id": self.carrier_profile_id.id,
            "vehicle_id": self.vehicle_id.vehicle_id.id,
            "driver_id": self.driver_id.id,
            "planned_departure": provider_order.planned_start,
            "planned_arrival": provider_order.planned_end,
            "origin_id": service_order.origin_id.id,
            "destination_id": service_order.destination_id.id,
            "weight_capacity": self.vehicle_id.weight_capacity,
            "volume_capacity": self.vehicle_id.volume_capacity,
            "leg_ids": [
                (
                    0,
                    0,
                    {
                        "service_order_ids": [(6, 0, service_order.ids)],
                        "origin_id": service_order.origin_id.id,
                        "destination_id": service_order.destination_id.id,
                        "planned_departure": provider_order.planned_start,
                        "planned_arrival": provider_order.planned_end,
                    },
                )
            ],
            "legacy_stop_ids": [
                (
                    0,
                    0,
                    {
                        "sequence": 10,
                        "stop_type": "pickup",
                        "partner_id": service_order.origin_id.id,
                        "service_order_ids": [(6, 0, service_order.ids)],
                        "window_start": provider_order.planned_start,
                        "window_end": provider_order.planned_start,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "sequence": 20,
                        "stop_type": "delivery",
                        "partner_id": service_order.destination_id.id,
                        "service_order_ids": [(6, 0, service_order.ids)],
                        "window_start": provider_order.planned_end,
                        "window_end": provider_order.planned_end,
                    },
                ),
            ],
        }

    def _generate_guides_when_order_complete(self):
        for assignment in self:
            service_order = assignment.carrier_service_order_id.service_order_id
            request_record = service_order.request_id
            request_domain = (
                [("carrier_service_order_id.service_order_id.request_id", "=", request_record.id)]
                if request_record
                else [("id", "=", assignment.id)]
            )
            pending = self.sudo().search_count(
                request_domain
                + [
                    ("state", "=", "assigned"),
                    ("operations_state", "=", "pending"),
                ]
            )
            if pending:
                continue
            registered = self.sudo().search(
                request_domain + [("operations_state", "=", "registered")]
            )
            registered.filtered(
                lambda item: (
                        item.carrier_service_order_id.service_order_id.is_transport_service
                        and not item.transport_guide_id
                )
            )._generate_transport_guide()

    def _generate_transport_guide(self):
        Guide = self.env["tms.transport.guide"].sudo()
        for assignment in self:
            guide = Guide.create(
                {
                    "service_order_id": (
                        assignment.carrier_service_order_id.service_order_id.id
                    ),
                    "carrier_service_order_id": (
                        assignment.carrier_service_order_id.id
                    ),
                    "trip_id": assignment.trip_id.id,
                    "generated_by_id": self.env.user.id,
                    "generated_at": fields.Datetime.now(),
                }
            )
            assignment.with_context(tms_operations_registration=True).sudo().write(
                {"transport_guide_id": guide.id}
            )
            assignment.carrier_service_order_id.sudo().message_post(
                body=_("Guía de transporte %s generada.", guide.name)
            )
        return True


class TmsTransportGuide(models.Model):
    _name = "tms.transport.guide"
    _description = "Guía de transporte TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "generated_at desc, id desc"

    name = fields.Char(default="/", required=True, readonly=True, copy=False, index=True)
    service_order_id = fields.Many2one(
        "sale.order",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    carrier_service_order_id = fields.Many2one(
        "tms.carrier.service.order",
        required=True,
        ondelete="restrict",
        index=True,
    )
    trip_id = fields.Many2one(
        "tms.trip",
        required=True,
        ondelete="restrict",
        index=True,
    )
    provider_id = fields.Many2one(
        related="carrier_service_order_id.provider_id",
        store=True,
        index=True,
    )
    vehicle_id = fields.Many2one(
        related="trip_id.vehicle_id",
        store=True,
    )
    driver_id = fields.Many2one(
        related="trip_id.driver_id",
        store=True,
    )
    origin_id = fields.Many2one(
        related="service_order_id.origin_id",
        store=True,
    )
    destination_id = fields.Many2one(
        related="service_order_id.destination_id",
        store=True,
    )
    planned_start = fields.Datetime(
        related="service_order_id.planned_start",
        store=True,
    )
    planned_end = fields.Datetime(
        related="service_order_id.planned_end",
        store=True,
    )
    generated_at = fields.Datetime(required=True, readonly=True)
    generated_by_id = fields.Many2one("res.users", required=True, readonly=True)
    state = fields.Selection(
        [("generated", "Generada"), ("cancelled", "Cancelada")],
        default="generated",
        required=True,
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        related="service_order_id.company_id",
        store=True,
        index=True,
    )

    _service_order_unique = models.Constraint(
        "UNIQUE(service_order_id)",
        "Ya existe una guía para este servicio de transporte.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = (
                        self.env["ir.sequence"].next_by_code("tms.transport.guide")
                        or "/"
                )
        return super().create(vals_list)

    def action_print(self):
        return self.env.ref("tms_dispatch.action_report_transport_guide").with_context(
            discard_logo_check=True
        ).report_action(self)

    def unlink(self):
        raise UserError(_("Cancele la guía; no elimine su trazabilidad."))
