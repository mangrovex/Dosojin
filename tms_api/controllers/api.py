import hashlib
import json
import secrets
import time
import uuid

from odoo import _, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request


class TmsApiController(http.Controller):
    _MAX_LIMIT = 100

    def _response(self, data, status=200, correlation_id=None):
        headers = [("Content-Type", "application/json"), ("X-API-Version", "v1")]
        if correlation_id:
            headers.append(("X-Correlation-ID", correlation_id))
        return request.make_response(
            json.dumps(data, ensure_ascii=False, default=str), headers=headers, status=status
        )

    def _error(self, code, message, status, correlation_id):
        return self._response({
            "error": {"code": code, "message": message},
            "meta": {"correlation_id": correlation_id},
        }, status, correlation_id)

    def _authenticate(self, scope):
        correlation_id = request.httprequest.headers.get("Correlation-ID") or str(uuid.uuid4())
        authorization = request.httprequest.headers.get("Authorization", "")
        token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
        credential = request.env["tms.api.credential"].authenticate(token)
        if not credential:
            return None, correlation_id, self._error("UNAUTHORIZED", "Invalid Bearer token.", 401, correlation_id)
        if not credential.has_scope(scope):
            return credential, correlation_id, self._error("FORBIDDEN", "Insufficient scope.", 403, correlation_id)
        try:
            credential.check_rate_limit()
        except UserError:
            return credential, correlation_id, self._error("RATE_LIMITED", "Rate limit exceeded.", 429, correlation_id)
        request.update_env(
            user=credential.user_id.id,
            context={"allowed_company_ids": [credential.company_id.id]},
        )
        return credential, correlation_id, None

    def _payload(self):
        try:
            return json.loads(request.httprequest.get_data(as_text=True) or "{}")
        except json.JSONDecodeError:
            return None

    def _pagination(self):
        try:
            limit = min(max(int(request.params.get("limit", 50)), 1), self._MAX_LIMIT)
            offset = max(int(request.params.get("offset", 0)), 0)
        except (TypeError, ValueError):
            limit, offset = 50, 0
        return limit, offset

    def _request_hash(self, payload):
        normalized = json.dumps(payload or {}, sort_keys=True, default=str)
        return hashlib.sha256(normalized.encode()).hexdigest()

    def _idempotency(self, credential, correlation_id, payload):
        key = request.httprequest.headers.get("Idempotency-Key")
        if not key:
            return None, self._error(
                "IDEMPOTENCY_REQUIRED", "Idempotency-Key is required.", 400, correlation_id
            )
        endpoint = request.httprequest.path
        payload_hash = self._request_hash(payload)
        existing = request.env["tms.api.idempotency"].sudo().search([
            ("credential_id", "=", credential.id), ("key", "=", key),
            ("endpoint", "=", endpoint), ("method", "=", request.httprequest.method),
        ], limit=1)
        if existing and existing.request_hash != payload_hash:
            return None, self._error(
                "IDEMPOTENCY_CONFLICT", "Key reused with a different payload.", 409, correlation_id
            )
        if existing:
            if not existing.response_payload:
                return None, self._error(
                    "IDEMPOTENCY_IN_PROGRESS",
                    "A request with this key is still being processed.",
                    409,
                    correlation_id,
                )
            return existing, self._response(
                json.loads(existing.response_payload), existing.status_code, correlation_id
            )
        record = request.env["tms.api.idempotency"].sudo().create({
            "credential_id": credential.id, "key": key, "endpoint": endpoint,
            "method": request.httprequest.method, "request_hash": payload_hash,
        })
        return record, None

    def _finish(self, credential, correlation_id, started, data, status=200, idempotency=None):
        if idempotency:
            idempotency.sudo().write({
                "status_code": status,
                "response_payload": json.dumps(data, ensure_ascii=False, default=str),
            })
        request.env["tms.api.log"].sudo().create({
            "credential_id": credential.id,
            "endpoint": request.httprequest.path,
            "method": request.httprequest.method,
            "correlation_id": correlation_id,
            "idempotency_key": request.httprequest.headers.get("Idempotency-Key"),
            "status_code": status,
            "request_hash": self._request_hash(self._payload()),
            "duration_ms": int((time.monotonic() - started) * 1000),
            "company_id": credential.company_id.id,
        })
        return self._response(data, status, correlation_id)

    def _collection(self, model_name, serializer, scope="tms:read", domain=()):
        started = time.monotonic()
        credential, correlation_id, error = self._authenticate(scope)
        if error:
            return error
        limit, offset = self._pagination()
        Model = request.env[model_name]
        domain = [("company_id", "=", credential.company_id.id), *domain]
        records = Model.search(domain, limit=limit, offset=offset, order="id desc")
        data = {
            "data": [serializer(record) for record in records],
            "pagination": {"limit": limit, "offset": offset, "total": Model.search_count(domain)},
            "meta": {"correlation_id": correlation_id},
        }
        return self._finish(credential, correlation_id, started, data)

    @http.route("/api/tms/v1/requests", type="http", auth="none", methods=["GET", "POST"], csrf=False)
    def service_requests(self, **kwargs):
        if request.httprequest.method == "GET":
            return self._collection("tms.service.request", lambda item: {
                "id": item.id, "name": item.name, "state": item.state,
                "partner_id": item.partner_id.id,
            })
        started = time.monotonic()
        credential, correlation_id, error = self._authenticate("request:write")
        if error:
            return error
        payload = self._payload()
        if payload is None:
            return self._error("INVALID_JSON", "Malformed JSON.", 400, correlation_id)
        idem, replay = self._idempotency(credential, correlation_id, payload)
        if replay:
            return replay
        try:
            record = request.env["tms.service.request"].create(payload)
            data = {"data": {"id": record.id, "name": record.name, "state": record.state}}
            return self._finish(credential, correlation_id, started, data, 201, idem)
        except (UserError, ValidationError, ValueError) as exc:
            data = {
                "error": {"code": "VALIDATION_ERROR", "message": str(exc)},
                "meta": {"correlation_id": correlation_id},
            }
            return self._finish(credential, correlation_id, started, data, 422, idem)

    @http.route("/api/tms/v1/quotes", type="http", auth="none", methods=["GET"], csrf=False)
    def quotes(self, **kwargs):
        return self._collection("tms.quote", lambda item: {
            "id": item.id, "name": item.name, "order_id": item.service_order_id.id,
            "state": item.state, "selected_option_id": item.selected_option_id.id,
        })

    @http.route("/api/tms/v1/orders", type="http", auth="none", methods=["GET"], csrf=False)
    def orders(self, **kwargs):
        return self._collection("sale.order", lambda item: {
            "id": item.id, "name": item.name, "state": item.state,
            "partner_id": item.partner_id.id, "planned_start": item.planned_start,
        })

    @http.route("/api/tms/v1/trips", type="http", auth="none", methods=["GET"], csrf=False)
    def trips(self, **kwargs):
        return self._collection("tms.trip", lambda item: {
            "id": item.id, "name": item.name, "state": item.state,
            "service_order_ids": item.service_order_ids.ids,
        }, domain=[("is_legacy_trip", "=", True)])

    @http.route("/api/tms/v1/events", type="http", auth="none", methods=["GET", "POST"], csrf=False)
    def events(self, **kwargs):
        if request.httprequest.method == "GET":
            return self._collection("tms.event", lambda item: {
                "id": item.id, "trip_id": item.trip_id.id, "order_id": item.service_order_id.id,
                "event_code": item.event_type_id.code, "actual_datetime": item.actual_datetime,
            }, domain=[("service_order_id", "!=", False)])
        return self._create_domain_record("tms.event", "event:write")

    @http.route("/api/tms/v1/incidents", type="http", auth="none", methods=["GET", "POST"], csrf=False)
    def incidents(self, **kwargs):
        if request.httprequest.method == "GET":
            return self._collection("tms.incident", lambda item: {
                "id": item.id, "name": item.name, "state": item.state,
                "trip_id": item.trip_id.id, "order_id": item.service_order_id.id,
            }, domain=[("service_order_id", "!=", False)])
        return self._create_domain_record("tms.incident", "incident:write")

    @http.route("/api/tms/v1/pod", type="http", auth="none", methods=["GET", "POST"], csrf=False)
    def pod(self, **kwargs):
        if request.httprequest.method == "GET":
            return self._collection("tms.pod", lambda item: {
                "id": item.id, "name": item.name, "state": item.state,
                "delivery_result": item.delivery_result, "order_id": item.service_order_id.id,
            }, domain=[("service_order_id", "!=", False)])
        return self._create_domain_record("tms.pod", "pod:write")

    def _create_domain_record(self, model_name, scope):
        started = time.monotonic()
        credential, correlation_id, error = self._authenticate(scope)
        if error:
            return error
        payload = self._payload()
        if payload is None:
            return self._error("INVALID_JSON", "Malformed JSON.", 400, correlation_id)
        idem, replay = self._idempotency(credential, correlation_id, payload)
        if replay:
            return replay
        try:
            if payload.get("order_id") or not payload.get("service_order_id"):
                raise ValidationError(_("A provider order is required for this endpoint."))
            with request.env.cr.savepoint():
                record = request.env[model_name].create(payload)
            return self._finish(
                credential, correlation_id, started,
                {"data": {"id": record.id, "display_name": record.display_name}}, 201, idem,
            )
        except (UserError, ValidationError, ValueError) as exc:
            data = {
                "error": {"code": "VALIDATION_ERROR", "message": str(exc)},
                "meta": {"correlation_id": correlation_id},
            }
            return self._finish(credential, correlation_id, started, data, 422, idem)

    @http.route("/api/tms/v1/tracking/<int:order_id>", type="http", auth="none", methods=["GET"], csrf=False)
    def tracking(self, order_id, **kwargs):
        started = time.monotonic()
        credential, correlation_id, error = self._authenticate("tracking:read")
        if error:
            return error
        order = request.env["sale.order"].search([
            ("id", "=", order_id), ("company_id", "=", credential.company_id.id)
        ], limit=1)
        if not order:
            return self._error("NOT_FOUND", "Order not found.", 404, correlation_id)
        return self._finish(
            credential, correlation_id, started, {"data": order.tracking_payload()}
        )

    @http.route("/api/tms/v1/webhooks", type="http", auth="none", methods=["POST"], csrf=False)
    def webhooks(self, **kwargs):
        started = time.monotonic()
        credential, correlation_id, error = self._authenticate("webhook:write")
        if error:
            return error
        payload = self._payload()
        if payload is None:
            return self._error("INVALID_JSON", "Malformed JSON.", 400, correlation_id)
        idem, replay = self._idempotency(credential, correlation_id, payload)
        if replay:
            return replay
        secret = secrets.token_urlsafe(32)
        try:
            subscription = request.env["tms.webhook.subscription"].create({
                "name": payload["name"],
                "credential_id": credential.id,
                "target_url": payload["target_url"],
                "event_codes": payload["event_codes"],
                "secret_hash": hashlib.sha256(secret.encode()).hexdigest(),
            })
        except (KeyError, UserError, ValidationError, ValueError) as exc:
            data = {
                "error": {"code": "VALIDATION_ERROR", "message": str(exc)},
                "meta": {"correlation_id": correlation_id},
            }
            return self._finish(credential, correlation_id, started, data, 422, idem)
        return self._finish(
            credential, correlation_id, started,
            {"data": {"id": subscription.id, "signing_secret": secret}}, 201, idem,
        )

    @http.route("/api/tms/v1/openapi.json", type="http", auth="none", methods=["GET"], csrf=False)
    def openapi(self, **kwargs):
        return self._response({
            "openapi": "3.1.0",
            "info": {"title": "Farletza TMS API", "version": "1.0.0"},
            "servers": [{"url": "/api/tms/v1"}],
            "components": {"securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer"}
            }},
            "security": [{"bearerAuth": []}],
            "paths": {
                         f"/{resource}": {"get": {"responses": {"200": {"description": "OK"}}}}
                         for resource in ("requests", "quotes", "orders", "trips", "events", "incidents", "pod")
                     } | {
                         "/tracking/{order_id}": {"get": {"responses": {"200": {"description": "OK"}}}},
                         "/webhooks": {"post": {"responses": {"201": {"description": "Created"}}}},
                     },
        })
