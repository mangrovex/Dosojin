from odoo import _, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsCarrierServiceOrder(models.Model):
    _inherit = "tms.carrier.service.order"

    execution_state = fields.Selection(
        [
            ("pending", "Pendiente"),
            ("in_progress", "En ejecución"),
            ("documentation_pending", "Documentación posterior pendiente"),
            ("completed", "Servicio finalizado"),
        ],
        default="pending",
        required=True,
        tracking=True,
        index=True,
    )
    service_started_at = fields.Datetime(readonly=True, copy=False)
    service_started_by_id = fields.Many2one(
        "res.users",
        readonly=True,
        copy=False,
    )
    service_completed_at = fields.Datetime(readonly=True, copy=False)
    service_completed_by_id = fields.Many2one(
        "res.users",
        readonly=True,
        copy=False,
    )
    completion_pod_id = fields.Many2one(
        "tms.pod",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )
    completion_notified_at = fields.Datetime(readonly=True, copy=False)

    def write(self, values):
        protected = {
            "execution_state",
            "service_started_at",
            "service_started_by_id",
            "service_completed_at",
            "service_completed_by_id",
            "completion_pod_id",
            "completion_notified_at",
        }
        if protected.intersection(values) and not self.env.context.get(
                "tms_provider_execution"
        ):
            raise UserError(
                _("Use las acciones del servicio para modificar su ejecución.")
            )
        return super().write(values)

    def action_start_provider_service(self):
        actor = self._response_actor()
        for provider_order in self:
            provider_order._check_response_actor(actor)
            provider_order._check_service_prerequisites()
            if provider_order.execution_state != "pending":
                raise UserError(_("El servicio ya fue iniciado."))
            trip = provider_order.resource_assignment_id.trip_id
            if trip.state == "assigned":
                trip.sudo().action_ready()
            if trip.state == "ready":
                trip.sudo().action_dispatch()
            if trip.state == "dispatched":
                trip.sudo().action_start_transit()
            if trip.state != "in_transit":
                raise ValidationError(
                    _("El viaje no pudo quedar en estado En tránsito.")
                )
            provider_order._create_execution_event("in_transit", actor)
            provider_order.with_context(tms_provider_execution=True).sudo().write(
                {
                    "execution_state": "in_progress",
                    "service_started_at": fields.Datetime.now(),
                    "service_started_by_id": actor.id,
                }
            )
            provider_order.sudo().message_post(
                body=_(
                    "El proveedor inició el servicio. Registrado por %s.",
                    actor.display_name,
                ),
                author_id=actor.partner_id.id,
            )
        return True

    def action_complete_provider_service(
            self,
            receiver_name,
            receiver_document,
            signature_attachment,
            observations=None,
            pending_document_count=0,
    ):
        self.ensure_one()
        actor = self._response_actor()
        self._check_response_actor(actor)
        if self.execution_state != "in_progress":
            raise UserError(_("El servicio debe estar en ejecución."))
        if not receiver_name or not receiver_document or not signature_attachment:
            raise ValidationError(
                _("La entrega requiere receptor, identificación y firma.")
            )
        try:
            pending_count = int(pending_document_count or 0)
        except (TypeError, ValueError) as error:
            raise ValidationError(
                _("La cantidad de documentos pendientes no es válida.")
            ) from error
        if pending_count < 0:
            raise ValidationError(
                _("La cantidad de documentos pendientes no puede ser negativa.")
            )
        trip = self.resource_assignment_id.trip_id.sudo()
        if trip.state not in ("in_transit", "arrived"):
            raise ValidationError(_("El viaje debe estar en tránsito o haber arribado."))

        if trip.state == "in_transit":
            trip.action_arrive()
        service_order = self.service_order_id
        service_order.sudo().action_deliver()
        pod = self.env["tms.pod"].sudo().create(
            {
                "name": _("POD %s") % service_order.name,
                "trip_id": trip.id,
                "service_order_id": service_order.id,
                "receiver_name": receiver_name,
                "receiver_document": receiver_document,
                "signature_attachment_id": signature_attachment.id,
                "observations": observations,
                "delivery_result": "complete",
                "state": "submitted",
            }
        )
        pod.sudo().action_validate()
        if not trip.service_order_ids - trip._validated_provider_pods().service_order_id:
            trip.action_complete()
        self._create_execution_event(
            "delivered", actor, attachment_ids=signature_attachment.ids
        )
        self._create_execution_event(
            "pod_received", actor, attachment_ids=signature_attachment.ids
        )

        values = {
            "service_completed_at": fields.Datetime.now(),
            "service_completed_by_id": actor.id,
            "completion_pod_id": pod.id,
        }
        if pending_count:
            values["execution_state"] = "documentation_pending"
            self._open_completion_documentation(pending_count)
        else:
            values["execution_state"] = "completed"
        self.with_context(tms_provider_execution=True).sudo().write(values)
        self._notify_service_completed(actor, pending_count)
        if not pending_count:
            self._finalize_provider_service()
        return pod

    def _check_service_prerequisites(self):
        self.ensure_one()
        if self.state != "accepted":
            raise ValidationError(_("La orden del proveedor no está aceptada."))
        assignment = self.resource_assignment_id
        if (
                self.resource_state != "assigned"
                or not assignment
                or assignment.operations_state != "registered"
                or not assignment.trip_id
        ):
            raise ValidationError(
                _("Los recursos todavía no fueron registrados por Operaciones.")
            )
        documentation_ready = (
                self.documentation_state == "not_required"
                or self.document_reception_state == "complete"
        )
        if not documentation_ready:
            raise ValidationError(
                _("La documentación previa del servicio no está validada.")
            )
        return True

    def _open_completion_documentation(self, pending_count):
        self.ensure_one()
        new_required = self.registered_document_count + pending_count
        self.with_context(tms_document_reception=True).sudo().write(
            {
                "documentation_required": True,
                "documentation_state": "pending",
                "document_reception_state": "incomplete",
                "required_document_count": new_required,
            }
        )

    def _create_execution_event(self, event_code, actor, attachment_ids=None):
        self.ensure_one()
        event_type = self.env["tms.event.type"].sudo().search(
            [("code", "=", event_code), ("company_id", "in", [False, self.company_id.id])],
            order="company_id", limit=1,
        )
        if not event_type:
            raise UserError(
                _("No está configurado el evento de ejecución %s.") % event_code
            )
        return self.env["tms.event"].sudo().create(
            {
                "trip_id": self.resource_assignment_id.trip_id.id,
                "service_order_id": self.service_order_id.id,
                "event_type_id": event_type.id,
                "source": "portal",
                "user_id": actor.id,
                "attachment_ids": [(6, 0, attachment_ids or [])],
            }
        )

    def _notify_service_completed(self, actor, pending_count):
        self.ensure_one()
        manager = self.service_order_id.account_manager_id
        if not manager or not manager.email:
            raise ValidationError(
                _("La orden requiere un responsable de cuenta con correo.")
            )
        template = self.env.ref(
            "tms_execution.mail_template_provider_service_completed",
            raise_if_not_found=False,
        )
        if not template:
            raise UserError(_("No está configurada la notificación de finalización."))
        template.send_mail(self.id, force_send=False)
        self.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=manager.id,
            summary=_("Servicio finalizado por el proveedor"),
            note=_(
                "%(order)s finalizó. Documentos posteriores pendientes: %(count)s.",
                order=self.name,
                count=pending_count,
            ),
        )
        self.sudo().message_post(
            body=_(
                "Servicio finalizado por %(provider)s. Documentos pendientes: %(count)s.",
                provider=self.provider_id.display_name,
                count=pending_count,
            ),
            author_id=actor.partner_id.id,
            partner_ids=manager.partner_id.ids,
        )
        self.with_context(tms_provider_execution=True).sudo().write(
            {"completion_notified_at": fields.Datetime.now()}
        )

    def _after_document_reception_complete(self):
        result = super()._after_document_reception_complete()
        pending_execution = self.filtered(
            lambda order: order.execution_state == "documentation_pending"
        )
        if pending_execution:
            pending_execution.with_context(
                tms_provider_execution=True
            ).sudo().write({"execution_state": "completed"})
            pending_execution._finalize_provider_service()
        return result

    def _finalize_provider_service(self):
        for provider_order in self:
            if provider_order.execution_state != "completed":
                continue
            provider_order._create_execution_event(
                "completed",
                provider_order.service_completed_by_id or self.env.user,
            )
            provider_order._after_provider_service_completed()
        return True

    def _after_provider_service_completed(self):
        """Hook for freight audit, settlement and customer pre-billing modules."""
        return True
