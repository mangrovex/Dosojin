
from odoo import _, http
from odoo.exceptions import ValidationError
from odoo.http import request


class TmsPortalController(http.Controller):
    def _commercial_partner(self):
        return request.env.user.partner_id.commercial_partner_id

    @http.route(
        "/tms/track/<string:token>", type="http", auth="public", website=True,
        sitemap=False,
    )
    def public_tracking(self, token, **kwargs):
        order = request.env["sale.order"].sudo().search([
            ("tracking_token", "=", token), ("active", "=", True)
        ], limit=1)
        if not order:
            return request.not_found()
        return request.render("tms_portal.public_tms_tracking", {
            "order": order,
            "tracking": order.tracking_payload(),
        })

    @http.route("/my/tms", type="http", auth="user", website=True)
    def portal_home(self, **kwargs):
        partner = self._commercial_partner()
        orders = request.env["sale.order"].search([
            ("partner_id.commercial_partner_id", "=", partner.id)
        ], order="planned_start desc", limit=20)
        carrier_profile = request.env["tms.carrier.profile"].search(
            [
                ("partner_id.commercial_partner_id", "=", partner.id),
                ("state", "=", "approved"),
            ],
            limit=1,
        )
        return request.render(
            "tms_portal.portal_tms_home_v2",
            {"orders": orders, "carrier_profile": carrier_profile},
        )

    @http.route("/my/tms/requests/new", type="http", auth="user", website=True, methods=["GET", "POST"], csrf=True)
    def request_new(self, **post):
        if request.httprequest.method == "POST":
            values = {
                "partner_id": self._commercial_partner().id,
                "branch_id": int(post["branch_id"]),
                "operation_type": post["operation_type"],
                "cargo_mode": post["cargo_mode"],
                "service_type": post.get("service_type", "dedicated"),
                "origin_id": int(post["origin_id"]),
                "destination_id": int(post["destination_id"]),
                "planned_start": post["planned_start"].replace("T", " "),
                "planned_end": post["planned_end"].replace("T", " "),
                "source": "portal",
            }
            record = request.env["tms.service.request"].create(values)
            return request.redirect(f"/my/tms/request/{record.id}")
        return request.render("tms_portal.portal_tms_request_form_v2", {
            "branches": request.env["tms.branch"].search([]),
            "partners": request.env["res.partner"].search([("active", "=", True)], limit=100),
        })

    @http.route("/my/tms/request/<int:request_id>", type="http", auth="user", website=True)
    def request_detail(self, request_id, **kwargs):
        partner = self._commercial_partner()
        record = request.env["tms.service.request"].search([
            ("id", "=", request_id), ("partner_id.commercial_partner_id", "=", partner.id)
        ], limit=1)
        if not record:
            return request.not_found()
        return request.render("tms_portal.portal_tms_request_detail_v2", {"record": record})

    @http.route("/my/tms/order/<int:order_id>", type="http", auth="user", website=True)
    def order_detail(self, order_id, **kwargs):
        partner = self._commercial_partner()
        order = request.env["sale.order"].search([
            ("id", "=", order_id), ("partner_id.commercial_partner_id", "=", partner.id)
        ], limit=1)
        if not order:
            return request.not_found()
        pod = request.env["tms.pod"].search([
            ("service_order_id", "=", order.id), ("state", "=", "validated")
        ], limit=1)
        return request.render("tms_portal.portal_tms_order_detail_v2", {
            "order": order, "tracking": order.tracking_payload(), "pod": pod,
        })

    @http.route("/my/tms/carrier/tenders", type="http", auth="user", website=True)
    def carrier_tenders(self, **kwargs):
        partner = self._commercial_partner()
        profiles = request.env["tms.carrier.profile"].search([
            ("partner_id.commercial_partner_id", "=", partner.id), ("state", "=", "approved")
        ])
        offers = request.env["tms.tender.offer"].search([
            ("carrier_profile_id", "in", profiles.ids)
        ], order="id desc")
        return request.render("tms_portal.portal_tms_carrier_tenders_v2", {"offers": offers})

    @http.route(
        "/my/tms/carrier/offer/<int:offer_id>/submit",
        type="http", auth="user", website=True, methods=["POST"], csrf=True,
    )
    def carrier_offer_submit(self, offer_id, **post):
        partner = self._commercial_partner()
        offer = request.env["tms.tender.offer"].search([
            ("id", "=", offer_id),
            ("carrier_profile_id.partner_id.commercial_partner_id", "=", partner.id),
        ], limit=1)
        if not offer:
            return request.not_found()
        offer.write({"amount": float(post["amount"]), "available": True})
        offer.action_submit()
        return request.redirect("/my/tms/carrier/tenders")

    def _carrier_service_order(self, provider_order_id):
        partner = self._commercial_partner()
        return request.env["tms.carrier.service.order"].search(
            [
                ("id", "=", provider_order_id),
                ("provider_id.commercial_partner_id", "=", partner.id),
            ],
            limit=1,
        )

    def _respond_carrier_service_order(self, provider_order, values, action_name):
        """Eleva solo la respuesta validada; el usuario portal conserva ACL de solo lectura."""
        actor_id = request.env.user.id
        controlled_order = provider_order.with_context(
            tms_response_user_id=actor_id
        ).sudo()
        if values:
            controlled_order.write(values)
        getattr(controlled_order, action_name)()

    @http.route(
        "/my/tms/carrier/orders",
        type="http",
        auth="user",
        website=True,
    )
    def carrier_service_orders(self, **kwargs):
        partner = self._commercial_partner()
        provider_orders = request.env["tms.carrier.service.order"].search(
            [
                ("provider_id.commercial_partner_id", "=", partner.id),
                ("state", "in", ("sent", "received", "accepted", "rejected")),
            ],
            order="sent_at desc, id desc",
        )
        return request.render(
            "tms_portal.portal_tms_carrier_service_orders_v2",
            {"provider_orders": provider_orders},
        )

    @http.route(
        "/my/tms/carrier/orders/documents-pending",
        type="http",
        auth="user",
        website=True,
    )
    def carrier_pending_documents(self, **kwargs):
        partner = self._commercial_partner()
        provider_orders = request.env["tms.carrier.service.order"].search(
            [
                ("provider_id.commercial_partner_id", "=", partner.id),
                ("state", "=", "accepted"),
                ("documentation_required", "=", True),
                ("documentation_state", "=", "pending"),
            ],
            order="planned_start, id",
        )
        return request.render(
            "tms_portal.portal_tms_carrier_pending_documents_v2",
            {"provider_orders": provider_orders},
        )

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>",
        type="http",
        auth="user",
        website=True,
    )
    def carrier_service_order_detail(self, provider_order_id, **kwargs):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        vehicles = request.env["tms.carrier.vehicle"].search(
            [
                ("carrier_profile_id", "=", provider_order.carrier_profile_id.id),
                ("enabled", "=", True),
            ]
        )
        drivers = request.env["tms.carrier.driver"].search(
            [
                ("carrier_profile_id", "=", provider_order.carrier_profile_id.id),
                ("enabled", "=", True),
            ]
        )
        return request.render(
            "tms_portal.portal_tms_carrier_service_order_detail_v2",
            {
                "provider_order": provider_order,
                "vehicles": vehicles,
                "drivers": drivers,
            },
        )

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/received",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_received(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        self._respond_carrier_service_order(
            provider_order, {}, "action_mark_received"
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/accept",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_accept(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        self._respond_carrier_service_order(
            provider_order,
            {
                "provider_work_order_reference": (
                        post.get("provider_work_order_reference") or ""
                ).strip(),
                "provider_response_note": (
                        post.get("provider_response_note") or ""
                ).strip(),
            },
            "action_accept",
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/reject",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_reject(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        self._respond_carrier_service_order(
            provider_order,
            {"rejection_reason": (post.get("rejection_reason") or "").strip()},
            "action_reject",
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/resources",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_resources(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        vehicle = request.env["tms.carrier.vehicle"].search(
            [
                ("id", "=", int(post.get("vehicle_id") or 0)),
                ("carrier_profile_id", "=", provider_order.carrier_profile_id.id),
            ],
            limit=1,
        )
        driver = request.env["tms.carrier.driver"].search(
            [
                ("id", "=", int(post.get("driver_id") or 0)),
                ("carrier_profile_id", "=", provider_order.carrier_profile_id.id),
            ],
            limit=1,
        )
        if not vehicle or not driver:
            return request.not_found()
        controlled_order = provider_order.with_context(
            tms_response_user_id=request.env.user.id
        ).sudo()
        controlled_order.action_assign_resources(vehicle, driver)
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/documents/not-required",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_documents_not_required(
            self, provider_order_id, **post
    ):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        self._respond_carrier_service_order(
            provider_order, {}, "action_mark_documentation_not_required"
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/documents/required",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_documents_required(
            self, provider_order_id, **post
    ):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        try:
            required_count = int(post.get("required_document_count") or 0)
        except (TypeError, ValueError) as error:
            raise ValidationError(
                _("La cantidad de documentos requeridos no es válida.")
            ) from error
        controlled_order = provider_order.with_context(
            tms_response_user_id=request.env.user.id
        ).sudo()
        controlled_order.action_require_documentation(required_count)
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/documents/upload",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_document_upload(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        upload = request.httprequest.files.get("document_file")
        document_name = (post.get("document_name") or "").strip()
        if not upload or not document_name:
            raise ValidationError(_("Ingrese el nombre y archivo del documento."))
        content = upload.read()
        if not content:
            raise ValidationError(_("El archivo está vacío."))
        if len(content) > 10 * 1024 * 1024:
            raise ValidationError(
                _("El archivo excede el máximo permitido de 10 MB.")
            )

        actor_context = {"tms_response_user_id": request.env.user.id}
        controlled_order = provider_order.with_context(**actor_context).sudo()
        if controlled_order.documentation_state == "undecided":
            raise ValidationError(
                _("Defina primero cuántos documentos requiere el servicio.")
            )
        elif not controlled_order.documentation_required:
            raise ValidationError(
                _("La orden fue marcada como servicio sin documentación requerida.")
            )

        # La elevación se limita al archivo de la orden ya validada por partner.
        attachment = request.env["ir.attachment"].sudo().create(
            {
                "name": upload.filename or document_name,
                "raw": content,
                "mimetype": upload.mimetype,
                "res_model": "tms.carrier.service.order",
                "res_id": provider_order.id,
            }
        )
        request.env["tms.carrier.service.document"].with_context(
            **actor_context
        ).sudo().create(
            {
                "name": document_name,
                "carrier_service_order_id": provider_order.id,
                "attachment_id": attachment.id,
            }
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/documents/send",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_order_documents_send(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        self._respond_carrier_service_order(
            provider_order, {}, "action_send_documents"
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/service/start",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_start(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        self._respond_carrier_service_order(
            provider_order, {}, "action_start_provider_service"
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")

    @http.route(
        "/my/tms/carrier/order/<int:provider_order_id>/service/complete",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
        csrf=True,
    )
    def carrier_service_complete(self, provider_order_id, **post):
        provider_order = self._carrier_service_order(provider_order_id)
        if not provider_order:
            return request.not_found()
        signature = request.httprequest.files.get("signature_file")
        if not signature:
            raise ValidationError(_("Adjunte la firma del receptor."))
        content = signature.read()
        if not content:
            raise ValidationError(_("El archivo de firma está vacío."))
        if len(content) > 10 * 1024 * 1024:
            raise ValidationError(
                _("El archivo de firma excede el máximo de 10 MB.")
            )
        # Elevación limitada al POD de la orden validada por el partner autenticado.
        attachment = request.env["ir.attachment"].sudo().create(
            {
                "name": signature.filename or "firma-entrega",
                "raw": content,
                "mimetype": signature.mimetype,
                "res_model": provider_order._name,
                "res_id": provider_order.id,
            }
        )
        try:
            pending_count = int(post.get("pending_document_count") or 0)
        except (TypeError, ValueError) as error:
            raise ValidationError(
                _("La cantidad de documentos pendientes no es válida.")
            ) from error
        controlled_order = provider_order.with_context(
            tms_response_user_id=request.env.user.id
        ).sudo()
        controlled_order.action_complete_provider_service(
            receiver_name=(post.get("receiver_name") or "").strip(),
            receiver_document=(post.get("receiver_document") or "").strip(),
            signature_attachment=attachment,
            observations=(post.get("observations") or "").strip(),
            pending_document_count=pending_count,
        )
        return request.redirect(f"/my/tms/carrier/order/{provider_order.id}")
