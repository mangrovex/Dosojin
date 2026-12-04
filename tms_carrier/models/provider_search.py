from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class TmsServiceOrder(models.Model):
    _inherit = "sale.order"

    account_manager_id = fields.Many2one(
        "res.users",
        related="request_id.account_manager_id",
        store=True,
        index=True,
    )
    carrier_profile_id = fields.Many2one(
        "tms.carrier.profile",
        string="Proveedor asignado",
        readonly=True,
        copy=False,
        check_company=True,
        tracking=True,
        index=True,
    )
    carrier_service_order_id = fields.Many2one(
        "tms.carrier.service.order",
        string="Orden al proveedor",
        readonly=True,
        copy=False,
    )
    provider_search_started_at = fields.Datetime(readonly=True, copy=False)
    provider_assigned_at = fields.Datetime(readonly=True, copy=False)

    def action_search_provider(self):
        self.ensure_one()
        if self.tms_state not in ("to_plan", "tendering"):
            raise UserError(
                _("La búsqueda de proveedor requiere una orden por planificar o en licitación.")
            )
        if self.carrier_profile_id:
            raise UserError(_("La orden ya tiene un proveedor asignado."))
        if not self.provider_search_started_at:
            self.provider_search_started_at = fields.Datetime.now()
        return {
            "type": "ir.actions.act_window",
            "name": _("Buscar proveedor"),
            "res_model": "tms.carrier.search.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_service_order_id": self.id},
        }

    def action_assign_provider(self, carrier_profile, agreed_amount=0.0):
        self.ensure_one()
        carrier_profile.ensure_one()
        if self.tms_state not in ("to_plan", "tendering"):
            raise UserError(
                _("Solo puede asignarse proveedor a una orden por planificar o en licitación.")
            )
        if self.carrier_profile_id:
            raise UserError(_("La orden ya tiene un proveedor asignado."))
        if carrier_profile.company_id != self.company_id:
            raise ValidationError(_("El proveedor pertenece a otra compañía."))
        carrier_profile.check_eligible(self.cargo_mode)
        if not carrier_profile.partner_id.email:
            raise ValidationError(
                _("El proveedor %s no tiene correo electrónico.")
                % carrier_profile.partner_id.display_name
            )
        if not self.env.ref(
                "tms_carrier.mail_template_carrier_service_order",
                raise_if_not_found=False,
        ):
            raise UserError(_("No está configurada la plantilla de orden al proveedor."))

        provider_order = self.env["tms.carrier.service.order"].create(
            {
                "service_order_id": self.id,
                "carrier_profile_id": carrier_profile.id,
                "agreed_amount": agreed_amount,
            }
        )
        self.write(
            {
                "carrier_profile_id": carrier_profile.id,
                "carrier_service_order_id": provider_order.id,
                "provider_assigned_at": fields.Datetime.now(),
            }
        )
        self.action_assign()
        provider_order.action_send()
        self.message_post(
            body=_(
                "Proveedor %(provider)s asignado y orden %(provider_order)s enviada.",
                provider=carrier_profile.partner_id.display_name,
                provider_order=provider_order.name,
            )
        )
        return provider_order

    def action_assign(self):
        if self.filtered(lambda order: not order.carrier_profile_id):
            raise ValidationError(
                _("Seleccione y valide un proveedor antes de asignar la orden.")
            )
        return super().action_assign()

    def action_open_carrier_service_order(self):
        self.ensure_one()
        if not self.carrier_service_order_id:
            raise UserError(_("La orden todavía no fue enviada a un proveedor."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Orden al proveedor"),
            "res_model": "tms.carrier.service.order",
            "view_mode": "form",
            "res_id": self.carrier_service_order_id.id,
        }


class TmsCarrierSearchWizard(models.TransientModel):
    _name = "tms.carrier.search.wizard"
    _description = "Búsqueda de proveedor para servicio TMS"

    service_order_id = fields.Many2one(
        "sale.order",
        required=True,
        readonly=True,
    )
    eligible_profile_ids = fields.Many2many(
        "tms.carrier.profile",
        compute="_compute_eligible_profiles",
    )
    carrier_profile_id = fields.Many2one(
        "tms.carrier.profile",
        string="Proveedor",
        domain="[('id', 'in', eligible_profile_ids)]",
    )
    candidate_count = fields.Integer(compute="_compute_eligible_profiles")
    cargo_mode = fields.Selection(
        related="service_order_id.cargo_mode",
        readonly=True,
    )
    origin_id = fields.Many2one(
        related="service_order_id.origin_id",
        readonly=True,
    )
    destination_id = fields.Many2one(
        related="service_order_id.destination_id",
        readonly=True,
    )

    @api.depends("service_order_id", "service_order_id.cargo_mode")
    def _compute_eligible_profiles(self):
        Profile = self.env["tms.carrier.profile"]
        for wizard in self:
            candidates = Profile.search(
                [
                    ("company_id", "=", wizard.service_order_id.company_id.id),
                    ("state", "=", "approved"),
                    ("tax_id_verified", "=", True),
                    ("active", "=", True),
                ]
            )
            eligible = Profile
            for profile in candidates:
                try:
                    profile.check_eligible(wizard.service_order_id.cargo_mode)
                except ValidationError:
                    continue
                eligible |= profile
            wizard.eligible_profile_ids = eligible
            wizard.candidate_count = len(eligible)

    def action_assign_and_send(self):
        self.ensure_one()
        if not self.carrier_profile_id:
            raise ValidationError(_("Seleccione un proveedor elegible."))
        provider_order = self.service_order_id.action_assign_provider(
            self.carrier_profile_id
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Orden enviada al proveedor"),
            "res_model": "tms.carrier.service.order",
            "view_mode": "form",
            "res_id": provider_order.id,
        }


class TmsCarrierServiceOrder(models.Model):
    _name = "tms.carrier.service.order"
    _description = "Orden de servicio enviada al proveedor"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "sent_at desc, id desc"

    name = fields.Char(default="/", required=True, readonly=True, copy=False, index=True)
    service_order_id = fields.Many2one(
        "sale.order",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    carrier_profile_id = fields.Many2one(
        "tms.carrier.profile",
        required=True,
        ondelete="restrict",
        check_company=True,
        index=True,
        tracking=True,
    )
    provider_id = fields.Many2one(
        related="carrier_profile_id.partner_id",
        store=True,
        index=True,
    )
    service_order_name = fields.Char(
        related="service_order_id.name",
        string="Orden de servicio",
        store=True,
    )
    operation_type = fields.Selection(
        related="service_order_id.operation_type",
        store=True,
    )
    cargo_mode = fields.Selection(
        related="service_order_id.cargo_mode",
        store=True,
    )
    origin_name = fields.Char(
        compute="_compute_portal_route",
        store=True,
    )
    destination_name = fields.Char(
        compute="_compute_portal_route",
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
    company_id = fields.Many2one(
        related="service_order_id.company_id",
        store=True,
        index=True,
    )
    currency_id = fields.Many2one(
        related="service_order_id.currency_id",
        store=True,
    )
    agreed_amount = fields.Monetary(
        currency_field="currency_id",
        tracking=True,
    )
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("sent", "Enviada"),
            ("received", "Recibida"),
            ("accepted", "Aceptada"),
            ("rejected", "Rechazada"),
            ("cancelled", "Cancelada"),
        ],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    sent_at = fields.Datetime(readonly=True, copy=False, index=True)
    sent_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    recipient_email = fields.Char(readonly=True, copy=False)
    received_at = fields.Datetime(readonly=True, copy=False)
    received_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    provider_work_order_reference = fields.Char(
        string="Orden de trabajo del proveedor",
        copy=False,
        tracking=True,
    )
    provider_response_note = fields.Text(
        string="Observación del proveedor",
        copy=False,
        tracking=True,
    )
    rejection_reason = fields.Text(
        string="Motivo de rechazo",
        copy=False,
        tracking=True,
    )
    responded_at = fields.Datetime(readonly=True, copy=False, index=True)
    responded_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    account_manager_notified_at = fields.Datetime(readonly=True, copy=False)

    @api.depends(
        "service_order_id.origin_id.name",
        "service_order_id.destination_id.name",
    )
    def _compute_portal_route(self):
        for provider_order in self:
            provider_order.origin_name = (
                provider_order.service_order_id.origin_id.display_name
            )
            provider_order.destination_name = (
                provider_order.service_order_id.destination_id.display_name
            )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = (
                        self.env["ir.sequence"].next_by_code(
                            "tms.carrier.service.order"
                        )
                        or "/"
                )
        return super().create(vals_list)

    def write(self, values):
        if "state" in values and not self.env.context.get(
                "tms_carrier_order_transition"
        ):
            changed = self.filtered(
                lambda provider_order: provider_order.state != values["state"]
            )
            if changed:
                raise UserError(
                    _("El estado solo puede cambiarse mediante las acciones de la orden.")
                )
        return super().write(values)

    def action_send(self):
        template = self.env.ref(
            "tms_carrier.mail_template_carrier_service_order",
            raise_if_not_found=False,
        )
        for provider_order in self:
            if provider_order.state != "draft":
                raise UserError(_("Solo puede enviarse una orden en borrador."))
            email = provider_order.provider_id.email
            if not email:
                raise ValidationError(
                    _("El proveedor %s no tiene correo electrónico.")
                    % provider_order.provider_id.display_name
                )
            provider_order.carrier_profile_id.check_eligible(
                provider_order.service_order_id.cargo_mode
            )
            if not template:
                raise UserError(_("No está configurada la plantilla de orden al proveedor."))
            template.send_mail(provider_order.id, force_send=False)
            provider_order.with_context(tms_carrier_order_transition=True).write(
                {
                    "state": "sent",
                    "sent_at": fields.Datetime.now(),
                    "sent_by_id": self.env.user.id,
                    "recipient_email": email,
                }
            )
            provider_order.message_post(
                body=_("Orden enviada al correo %s.") % email
            )
        return True

    def action_mark_received(self):
        actor = self._response_actor()
        for provider_order in self:
            if provider_order.state != "sent":
                raise UserError(_("Solo una orden enviada puede marcarse como recibida."))
            provider_order._check_response_actor(actor)
        self.with_context(tms_carrier_order_transition=True).write(
            {
                "state": "received",
                "received_at": fields.Datetime.now(),
                "received_by_id": actor.id,
            }
        )
        for provider_order in self:
            provider_order.message_post(
                body=_("El proveedor confirmó la recepción de la orden."),
                author_id=actor.partner_id.id,
            )
        return True

    def action_accept(self):
        actor = self._response_actor()
        for provider_order in self:
            if provider_order.state not in ("sent", "received"):
                raise UserError(_("Solo una orden enviada o recibida puede aceptarse."))
            provider_order._check_response_actor(actor)
            if not provider_order.provider_work_order_reference:
                raise ValidationError(
                    _("Registre el número de orden de trabajo del proveedor.")
                )
            provider_order._notification_requirements("accepted")
            values = {
                "state": "accepted",
                "responded_at": fields.Datetime.now(),
                "responded_by_id": actor.id,
                "rejection_reason": False,
            }
            if not provider_order.received_at:
                values.update(
                    {
                        "received_at": fields.Datetime.now(),
                        "received_by_id": actor.id,
                    }
                )
            provider_order.with_context(tms_carrier_order_transition=True).write(
                values
            )
            provider_order.message_post(
                body=_(
                    "El proveedor aceptó la orden y registró la orden de trabajo %(reference)s.",
                    reference=provider_order.provider_work_order_reference,
                ),
                author_id=actor.partner_id.id,
            )
            provider_order._notify_account_manager("accepted")
        return True

    def action_reject(self):
        actor = self._response_actor()
        for provider_order in self:
            if provider_order.state not in ("sent", "received"):
                raise UserError(_("Solo una orden enviada o recibida puede rechazarse."))
            provider_order._check_response_actor(actor)
            if not provider_order.rejection_reason:
                raise ValidationError(_("Ingrese el motivo por el que no acepta la orden."))
            provider_order._notification_requirements("rejected")
            values = {
                "state": "rejected",
                "responded_at": fields.Datetime.now(),
                "responded_by_id": actor.id,
            }
            if not provider_order.received_at:
                values.update(
                    {
                        "received_at": fields.Datetime.now(),
                        "received_by_id": actor.id,
                    }
                )
            provider_order.with_context(tms_carrier_order_transition=True).write(
                values
            )
            service_order = provider_order.service_order_id
            service_order.with_context(tms_state_transition=True).write(
                {
                    "tms_state": "to_plan",
                    "previous_tms_state": service_order.tms_state,
                    "carrier_profile_id": False,
                    "carrier_service_order_id": False,
                }
            )
            provider_order.message_post(
                body=_(
                    "El proveedor rechazó la orden. Motivo: %s",
                    provider_order.rejection_reason,
                ),
                author_id=actor.partner_id.id,
            )
            provider_order._notify_account_manager("rejected")
        return True

    def _response_actor(self):
        actor_id = self.env.context.get("tms_response_user_id")
        return self.env["res.users"].browse(actor_id).exists() if actor_id else self.env.user

    def _check_response_actor(self, actor):
        self.ensure_one()
        if not actor:
            raise AccessError(_("No se pudo identificar al usuario que responde la orden."))
        if actor.has_group("base.group_portal"):
            if (
                    actor.partner_id.commercial_partner_id
                    != self.provider_id.commercial_partner_id
            ):
                raise AccessError(
                    _("No puede responder una orden asignada a otro proveedor.")
                )
        elif not (
                actor.has_group("tms_core.tms_group_carrier_manager")
                or actor.has_group("tms_core.tms_group_manager")
                or actor.has_group("base.group_system")
        ):
            raise AccessError(
                _("Solo el proveedor o un responsable autorizado puede responder la orden.")
            )
        return True

    def _notify_account_manager(self, response):
        self.ensure_one()
        manager, template = self._notification_requirements(response)
        template.send_mail(self.id, force_send=False)
        self.message_post(
            body=_(
                "Se notificó la respuesta %(response)s al responsable %(manager)s.",
                response=_("aceptada") if response == "accepted" else _("rechazada"),
                manager=manager.display_name,
            ),
            partner_ids=manager.partner_id.ids,
        )
        self.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=manager.id,
            summary=(
                _("Orden de proveedor aceptada")
                if response == "accepted"
                else _("Orden de proveedor rechazada")
            ),
            note=_(
                "Revise la respuesta del proveedor %(provider)s para la orden %(order)s.",
                provider=self.provider_id.display_name,
                order=self.name,
            ),
        )
        self.account_manager_notified_at = fields.Datetime.now()
        return True

    def _notification_requirements(self, response):
        self.ensure_one()
        manager = self.service_order_id.account_manager_id
        if not manager:
            raise ValidationError(
                _("La orden no tiene un responsable de cuenta para notificar.")
            )
        if not manager.email:
            raise ValidationError(
                _("El responsable de cuenta %s no tiene correo electrónico.")
                % manager.display_name
            )
        template_xmlid = (
            "tms_carrier.mail_template_carrier_order_accepted"
            if response == "accepted"
            else "tms_carrier.mail_template_carrier_order_rejected"
        )
        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template:
            raise UserError(_("No está configurada la plantilla de notificación."))
        return manager, template

    def unlink(self):
        if self.filtered(lambda provider_order: provider_order.state != "draft"):
            raise UserError(_("No puede eliminarse una orden que ya fue enviada."))
        return super().unlink()
