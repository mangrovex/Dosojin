import hashlib
import secrets
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsApiCredential(models.Model):
    _name = "tms.api.credential"
    _description = "Credencial API TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    user_id = fields.Many2one("res.users", required=True, tracking=True)
    token_hash = fields.Char(readonly=True, copy=False, index=True)
    token_hint = fields.Char(readonly=True, copy=False)
    scope_codes = fields.Text(default="tms:read", required=True)
    rate_limit_per_minute = fields.Integer(default=120)
    active = fields.Boolean(default=True, tracking=True)
    last_request_at = fields.Datetime(readonly=True)

    _token_hash_unique = models.Constraint("UNIQUE(token_hash)", "El hash del token debe ser único.")

    @api.model
    def hash_token(self, token):
        return hashlib.sha256((token or "").encode()).hexdigest()

    @api.model
    def authenticate(self, token):
        credential = self.sudo().search([
            ("token_hash", "=", self.hash_token(token)), ("active", "=", True)
        ], limit=1)
        if credential:
            credential.sudo().write({"last_request_at": fields.Datetime.now()})
        return credential

    def issue_token(self):
        self.ensure_one()
        token = secrets.token_urlsafe(40)
        self.write({"token_hash": self.hash_token(token), "token_hint": token[-8:]})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Token API generado"),
                "message": token,
                "sticky": True,
                "type": "warning",
            },
        }

    def has_scope(self, required_scope):
        self.ensure_one()
        scopes = {
            item.strip() for item in (self.scope_codes or "").replace(",", "\n").splitlines()
            if item.strip()
        }
        return not required_scope or "*" in scopes or required_scope in scopes

    def check_rate_limit(self):
        self.ensure_one()
        if not self.rate_limit_per_minute:
            return True
        since = fields.Datetime.now() - timedelta(minutes=1)
        used = self.env["tms.api.log"].sudo().search_count([
            ("credential_id", "=", self.id), ("request_at", ">=", since)
        ])
        if used >= self.rate_limit_per_minute:
            raise UserError(_("Rate limit exceeded."))
        return True


class TmsApiIdempotency(models.Model):
    _name = "tms.api.idempotency"
    _description = "Idempotencia API TMS"
    _order = "create_date desc"

    credential_id = fields.Many2one("tms.api.credential", required=True, ondelete="cascade", index=True)
    key = fields.Char(required=True, index=True)
    endpoint = fields.Char(required=True)
    method = fields.Char(required=True)
    request_hash = fields.Char(required=True)
    status_code = fields.Integer()
    response_payload = fields.Text()
    company_id = fields.Many2one(related="credential_id.company_id", store=True, index=True)

    _key_unique = models.Constraint(
        "UNIQUE(credential_id, key, endpoint, method)",
        "La clave de idempotencia ya fue utilizada en este endpoint.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            duplicate = self.search_count(
                [
                    ("credential_id", "=", values.get("credential_id")),
                    ("key", "=", values.get("key")),
                    ("endpoint", "=", values.get("endpoint")),
                    ("method", "=", values.get("method")),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(
                    _("La clave de idempotencia ya fue utilizada en este endpoint.")
                )
        return super().create(vals_list)


class TmsApiLog(models.Model):
    _name = "tms.api.log"
    _description = "Log API TMS"
    _order = "request_at desc, id desc"

    credential_id = fields.Many2one("tms.api.credential", ondelete="set null", index=True)
    endpoint = fields.Char(required=True, index=True)
    method = fields.Char(required=True)
    correlation_id = fields.Char(required=True, index=True)
    idempotency_key = fields.Char(index=True)
    status_code = fields.Integer(index=True)
    request_hash = fields.Char(index=True)
    duration_ms = fields.Integer()
    error_code = fields.Char(index=True)
    request_at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    company_id = fields.Many2one("res.company", index=True)

    _credential_date_index = models.Index("(credential_id, request_at)")


class TmsWebhookSubscription(models.Model):
    _name = "tms.webhook.subscription"
    _description = "Suscripción webhook TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name"

    name = fields.Char(required=True)
    credential_id = fields.Many2one("tms.api.credential", required=True, ondelete="cascade")
    target_url = fields.Char(required=True)
    event_codes = fields.Text(required=True)
    secret_hash = fields.Char(required=True, readonly=True, copy=False)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(related="credential_id.company_id", store=True, index=True)

    @api.constrains("target_url")
    def _check_target_url(self):
        for subscription in self:
            if not (subscription.target_url or "").lower().startswith("https://"):
                raise ValidationError(_("El webhook debe usar HTTPS."))

    def rotate_secret(self):
        self.ensure_one()
        secret = secrets.token_urlsafe(32)
        self.secret_hash = hashlib.sha256(secret.encode()).hexdigest()
        return secret
