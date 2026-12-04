from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .service_order import CARGO_MODES, OPERATION_TYPES

SERVICE_DATA_FIELDS = (
    "operation_type",
    "cargo_mode",
    "service_type",
    "origin_id",
    "destination_id",
    "planned_start",
    "planned_end",
)


class TmsServiceRequest(models.Model):
    _inherit = "tms.service.request"

    service_ids = fields.One2many(
        "tms.service.request.service",
        "request_id",
        string="Servicios solicitados",
    )
    service_count = fields.Integer(compute="_compute_service_progress", store=True)
    pending_service_count = fields.Integer(compute="_compute_service_progress", store=True)
    complete_service_count = fields.Integer(compute="_compute_service_progress", store=True)
    service_registration_state = fields.Selection(
        [
            ("empty", "Sin servicios"),
            ("incomplete", "Información incompleta"),
            ("complete", "Registro completo"),
        ],
        compute="_compute_service_progress",
        store=True,
        index=True,
    )
    services_registration_completed_at = fields.Datetime(readonly=True, copy=False)
    registration_activity_id = fields.Many2one("mail.activity", readonly=True, copy=False)
    service_order_ids = fields.One2many(
        "sale.order",
        "request_id",
        string="Órdenes generadas",
    )

    @api.depends("service_ids.state")
    def _compute_service_progress(self):
        grouped = self.env["tms.service.request.service"]._read_group(
            [("request_id", "in", self.ids)],
            ["request_id", "state"],
            ["__count"],
        )
        counts = {}
        for request_record, state, count in grouped:
            counts.setdefault(request_record.id, {})[state] = count
        for request_record in self:
            request_counts = counts.get(request_record.id, {})
            complete = request_counts.get("complete", 0)
            incomplete = request_counts.get("incomplete", 0)
            total = complete + incomplete
            request_record.service_count = total
            request_record.complete_service_count = complete
            request_record.pending_service_count = incomplete
            request_record.service_registration_state = (
                "empty" if not total else "incomplete" if incomplete else "complete"
            )

    def action_add_service(self):
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Solo pueden registrarse servicios en solicitudes registradas."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Registrar servicio"),
            "res_model": "tms.service.request.service",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_request_id": self.id,
                "default_operation_type": self.operation_type,
                "default_cargo_mode": self.cargo_mode,
                "default_service_type": self.service_type,
                "default_origin_id": self.origin_id.id,
                "default_destination_id": self.destination_id.id,
                "default_planned_start": self.planned_start,
                "default_planned_end": self.planned_end,
                "default_weight": self.weight,
                "default_volume": self.volume,
                "default_cargo_description": self.cargo_description,
            },
        }

    def action_open_pending_services(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Servicios pendientes"),
            "res_model": "tms.service.request.service",
            "view_mode": "list,form",
            "domain": [("request_id", "=", self.id), ("state", "=", "incomplete")],
            "context": {"default_request_id": self.id},
        }

    def _ensure_service_lines(self):
        """Convierte los campos legacy de cabecera en un primer servicio sin duplicarlos."""
        for request_record in self.filtered(lambda item: not item.service_ids):
            values = {
                "request_id": request_record.id,
                "operation_type": request_record.operation_type,
                "cargo_mode": request_record.cargo_mode,
                "service_type": request_record.service_type,
                "origin_id": request_record.origin_id.id,
                "destination_id": request_record.destination_id.id,
                "planned_start": request_record.planned_start,
                "planned_end": request_record.planned_end,
                "weight": request_record.weight,
                "volume": request_record.volume,
                "cargo_description": request_record.cargo_description,
            }
            self.env["tms.service.request.service"].with_context(
                tms_legacy_service_migration=True
            ).create(values)

    def action_qualify(self):
        for request_record in self:
            if request_record.state != "draft":
                raise UserError(_("Solo una solicitud registrada puede calificarse."))
        self._ensure_service_lines()
        for request_record in self:
            incomplete = request_record.service_ids.filtered(lambda service: service.state != "complete")
            if incomplete:
                raise ValidationError(
                    _("Complete todos los servicios antes de calificar la solicitud: %s")
                    % ", ".join(incomplete.mapped("display_name"))
                )
            request_record.state = "qualified"
        return True

    def action_create_order(self):
        self.ensure_one()
        if self.state not in ("qualified", "quoted"):
            raise UserError(_("La solicitud debe estar calificada o cotizada."))
        self._ensure_service_lines()
        incomplete = self.service_ids.filtered(lambda service: service.state != "complete")
        if incomplete:
            raise ValidationError(_("No se pueden generar órdenes con servicios incompletos."))
        orders = self.env["sale.order"]
        for service in self.service_ids.filtered(lambda item: not item.service_order_id):
            order = self.env["sale.order"].create(service._service_order_values())
            service.service_order_id = order
            orders |= order
        all_orders = self.service_ids.service_order_id
        self.write({
            "state": "converted",
            "service_order_id": all_orders[:1].id,
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Órdenes de la solicitud"),
            "res_model": "sale.order",
            "view_mode": "list,form",
            "domain": [("id", "in", all_orders.ids)],
        }

    def _complete_service_registration(self):
        for request_record in self:
            if (
                    request_record.service_ids
                    and not request_record.service_ids.filtered(lambda service: service.state != "complete")
            ):
                values = {}
                if not request_record.services_registration_completed_at:
                    values["services_registration_completed_at"] = fields.Datetime.now()
                if values:
                    request_record.write(values)
                    request_record.message_post(
                        body=_("Se completó el registro de todos los servicios solicitados.")
                    )
                if request_record.registration_activity_id.exists():
                    request_record.registration_activity_id.action_done()
                    request_record.registration_activity_id = False
        return True


class TmsServiceRequestService(models.Model):
    _name = "tms.service.request.service"
    _description = "Servicio solicitado TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "request_id, sequence, id"

    name = fields.Char(default="/", required=True, readonly=True, copy=False, index=True)
    request_id = fields.Many2one(
        "tms.service.request",
        required=True,
        ondelete="cascade",
        index=True,
        tracking=True,
    )
    sequence = fields.Integer(default=10)
    operation_type = fields.Selection(OPERATION_TYPES, tracking=True)
    cargo_mode = fields.Selection(CARGO_MODES, tracking=True)
    service_type = fields.Selection(
        [("dedicated", "Dedicado"), ("consolidated", "Consolidado"), ("express", "Express")],
        default="dedicated",
        tracking=True,
    )
    origin_id = fields.Many2one("res.partner", tracking=True)
    destination_id = fields.Many2one("res.partner", tracking=True)
    planned_start = fields.Datetime(tracking=True)
    planned_end = fields.Datetime(tracking=True)
    weight = fields.Float(tracking=True)
    volume = fields.Float(tracking=True)
    cargo_description = fields.Text(tracking=True)
    state = fields.Selection(
        [("incomplete", "Información incompleta"), ("complete", "Completo"), ("cancelled", "Cancelado")],
        default="incomplete",
        required=True,
        tracking=True,
        index=True,
    )
    completion_percentage = fields.Float(compute="_compute_completeness", store=True)
    missing_information = fields.Char(compute="_compute_completeness", store=True)
    registered_at = fields.Datetime(readonly=True, copy=False)
    registered_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    service_order_id = fields.Many2one("sale.order", readonly=True, copy=False)
    company_id = fields.Many2one(related="request_id.company_id", store=True, index=True)

    _planned_dates_check = models.Constraint(
        "CHECK(planned_start IS NULL OR planned_end IS NULL OR planned_end >= planned_start)",
        "La fecha final planificada no puede ser anterior a la inicial.",
    )

    @api.depends(*SERVICE_DATA_FIELDS)
    def _compute_completeness(self):
        labels = {
            "operation_type": _("Tipo de operación"),
            "cargo_mode": _("Modalidad de carga"),
            "service_type": _("Tipo de servicio"),
            "origin_id": _("Origen"),
            "destination_id": _("Destino"),
            "planned_start": _("Inicio planificado"),
            "planned_end": _("Fin planificado"),
        }
        for service in self:
            missing = [labels[field_name] for field_name in SERVICE_DATA_FIELDS if not service[field_name]]
            service.missing_information = ", ".join(missing)
            service.completion_percentage = (
                    (len(SERVICE_DATA_FIELDS) - len(missing)) / len(SERVICE_DATA_FIELDS) * 100
            )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            request_record = self.env["tms.service.request"].browse(
                values.get("request_id")
            ).exists()
            if (
                    request_record
                    and request_record.state != "draft"
                    and not self.env.context.get("tms_legacy_service_migration")
            ):
                raise UserError(
                    _("Solo pueden agregarse servicios a solicitudes registradas.")
                )
            if values.get("name", "/") == "/":
                number = len(request_record.service_ids) + 1 if request_record else 1
                values["name"] = _(
                    "%(request)s / Servicio %(number)s",
                    request=request_record.name or _("Solicitud"),
                    number=number,
                )
        return super().create(vals_list)

    def write(self, values):
        operational_fields = set(values).intersection(
            (*SERVICE_DATA_FIELDS, "weight", "volume", "cargo_description", "state")
        )
        if operational_fields and self.filtered(
                lambda service: service.request_id.state != "draft"
        ):
            raise UserError(
                _("La información del servicio solo puede modificarse durante su registro.")
            )
        if (
                set(values).intersection(SERVICE_DATA_FIELDS)
                and "state" not in values
                and self.filtered(lambda service: service.state == "complete")
        ):
            values = dict(values, state="incomplete", registered_at=False, registered_by_id=False)
        return super().write(values)

    def unlink(self):
        if any(self.filtered(lambda service: service.state == "complete" or service.service_order_id)):
            raise UserError(_("No elimine servicios completos o con orden; márquelos como cancelados."))
        return super().unlink()

    def action_mark_complete(self):
        for service in self:
            if service.missing_information:
                raise ValidationError(
                    _("Complete la información pendiente: %s") % service.missing_information
                )
            service.write({
                "state": "complete",
                "registered_at": fields.Datetime.now(),
                "registered_by_id": self.env.user.id,
            })
            service.request_id.message_post(
                body=_(
                    "Servicio %(service)s registrado por %(user)s.",
                    service=service.display_name,
                    user=self.env.user.display_name,
                )
            )
            service.request_id._complete_service_registration()
        return True

    def action_mark_incomplete(self):
        self.write({"state": "incomplete", "registered_at": False, "registered_by_id": False})
        return True

    def _service_order_values(self):
        self.ensure_one()
        request_record = self.request_id
        return {
            "request_id": request_record.id,
            "company_id": request_record.company_id.id,
            "branch_id": request_record.branch_id.id,
            "partner_id": request_record.partner_id.id,
            "contact_id": request_record.contact_id.id,
            "operation_type": self.operation_type,
            "cargo_mode": self.cargo_mode,
            "service_type": self.service_type,
            "origin_id": self.origin_id.id,
            "destination_id": self.destination_id.id,
            "planned_start": self.planned_start,
            "planned_end": self.planned_end,
        }
