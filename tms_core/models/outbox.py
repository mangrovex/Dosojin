"""Modelos de outbox para el addon tms_core."""

from datetime import timedelta

from odoo import _, api, fields, models


class TmsIntegrationOutbox(models.Model):
    """TMS Integration Outbox."""
    _name = "tms.integration.outbox"
    _description = "TMS Integration Outbox"
    _order = "next_attempt_at asc, id asc"

    name = fields.Char(required=True)
    event_type = fields.Char(required=True, index=True)
    payload = fields.Json(required=True)
    record_model = fields.Char(index=True)
    record_id = fields.Integer(index=True)
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("done", "Done"),
            ("failed", "Failed"),
            ("dead", "Dead"),
        ],
        default="pending",
        required=True,
        index=True,
    )
    attempt_count = fields.Integer(default=0)
    max_attempts = fields.Integer(default=5)
    next_attempt_at = fields.Datetime(index=True)
    last_attempt_at = fields.Datetime(index=True)
    locked_until = fields.Datetime(index=True)
    last_error = fields.Text()
    last_error_code = fields.Char()
    correlation_id = fields.Char(index=True)
    idempotency_key = fields.Char(required=True, index=True)
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        index=True,
    )
    next_retry_delay = fields.Integer(
        string="Next retry delay (minutes)",
        compute="_compute_next_retry_delay",
        readonly=True,
    )

    _idempotency_key_uniq = models.Constraint(
        "UNIQUE(idempotency_key)",
        "The idempotency key must be unique.",
    )

    @api.model
    def _now(self):
        """Gestiona la operación now.

        Returns:
            object: Resultado producido por la operación.
        """
        return fields.Datetime.now()

    def _compute_next_retry_delay(self):
        """Calcula y asigna next retry delay."""
        for entry in self:
            if entry.attempt_count <= 1:
                delay = 1
            elif entry.attempt_count == 2:
                delay = 2
            elif entry.attempt_count == 3:
                delay = 5
            elif entry.attempt_count == 4:
                delay = 10
            elif entry.attempt_count == 5:
                delay = 15
            else:
                delay = 30
            entry.next_retry_delay = delay

    def _build_idempotency_key(self, event_type, record):
        """Construye idempotency key.

        Args:
            event_type: Valor de event type.
            record: Valor de record.

        Returns:
            object: Resultado producido por la operación.
        """
        if record is not None:
            record.ensure_one()
            return f"{event_type}:{record._name}:{record.id}"
        return f"{event_type}:{fields.Datetime.now()}"

    @api.model
    def enqueue(self, event_type, payload, record=None, idempotency_key=None, company_id=None):
        """Gestiona la operación enqueue.

        Args:
            event_type: Valor de event type.
            payload: Valor de payload.
            record: Valor de record.
            idempotency_key: Valor de idempotency key.
            company_id: Valor de company id.

        Returns:
            object: Resultado producido por la operación.
        """
        key = idempotency_key or self._build_idempotency_key(event_type, record)
        record_model = False
        record_id = False

        if record is not None:
            record.ensure_one()
            record_model = record._name
            record_id = record.id

        company = (
                company_id
                or (
                    record.company_id
                    if record is not None
                       and hasattr(record, "company_id")
                       and record.company_id
                    else self.env.company
                )
        )

        existing = self.search([("idempotency_key", "=", key)], limit=1)
        if existing:
            return existing

        return self.create(
            {
                "name": event_type,
                "event_type": event_type,
                "payload": payload,
                "record_model": record_model,
                "record_id": record_id,
                "idempotency_key": key,
                "company_id": company.id,
                "state": "pending",
                "next_attempt_at": self._now(),
            }
        )

    def _get_lock_expiration(self):
        """Obtiene lock expiration.

        Returns:
            object: Resultado producido por la operación.
        """
        self.ensure_one()
        base = fields.Datetime.from_string(self._now())
        return fields.Datetime.to_string(base + timedelta(minutes=5))

    def _compute_next_attempt_at(self):
        """Calcula y asigna next attempt at.

        Returns:
            object: Resultado producido por la operación.
        """
        self.ensure_one()
        delay = self.next_retry_delay or 1
        base = fields.Datetime.from_string(self._now())
        return fields.Datetime.to_string(base + timedelta(minutes=delay))

    def _mark_processing(self):
        """Marca processing."""
        self.ensure_one()
        self.write(
            {
                "state": "processing",
                "attempt_count": self.attempt_count + 1,
                "last_attempt_at": self._now(),
                "locked_until": self._get_lock_expiration(),
            }
        )

    def _mark_done(self):
        """Marca done."""
        self.ensure_one()
        self.write(
            {
                "state": "done",
                "last_error": False,
                "last_error_code": False,
                "next_attempt_at": False,
                "locked_until": False,
            }
        )

    def _mark_failed(self, message):
        """Marca failed.

        Args:
            message: Valor de message.
        """
        self.ensure_one()
        next_attempt = self._compute_next_attempt_at()
        self.write(
            {
                "state": "failed",
                "last_error": message,
                "last_error_code": "OUTBOX_ERROR",
                "next_attempt_at": next_attempt,
                "locked_until": False,
            }
        )

    def _mark_dead(self, message):
        """Marca dead.

        Args:
            message: Valor de message.
        """
        self.ensure_one()
        self.write(
            {
                "state": "dead",
                "last_error": message,
                "last_error_code": "OUTBOX_EXHAUSTED",
                "locked_until": False,
            }
        )

    def _process_record(self):
        """Procesa record.

        Raises:
            ValueError: Cuando no se cumplen las reglas de la operación.
        """
        self.ensure_one()
        if self.event_type == "api.event.received":
            # El evento fue persistido para consumo incremental del integrador.
            return

        raise ValueError(_("Unsupported outbox event type: %s") % self.event_type)

    @api.model
    def _pick_candidates(self, limit=100):
        """Gestiona la operación pick candidates.

        Args:
            limit: Valor de limit.

        Returns:
            object: Resultado producido por la operación.
        """
        now = self._now()
        return self.search(
            [
                "&",
                ("state", "in", ("pending", "failed")),
                "&",
                "|",
                ("next_attempt_at", "=", False),
                ("next_attempt_at", "<=", now),
                "|",
                ("locked_until", "=", False),
                ("locked_until", "<=", now),
            ],
            limit=limit,
            order="next_attempt_at asc, id asc",
        )

    @api.model
    def cron_process(self, limit=100):
        """Gestiona la operación cron process.

        Args:
            limit: Valor de limit.

        Returns:
            object: Resultado producido por la operación.
        """
        return self._cron_process_batch(limit=limit)

    @api.model
    def _cron_process_batch(self, limit=100):
        """Gestiona la operación cron process batch.

        Args:
            limit: Valor de limit.

        Returns:
            object: Resultado producido por la operación.
        """
        processed = 0
        for entry in self._pick_candidates(limit=limit):
            entry._cron_process_single()
            if entry.state == "done":
                processed += 1
        return processed

    def _cron_process_single(self):
        """Gestiona la operación cron process single."""
        self.ensure_one()

        if self.state == "dead":
            return
        if self.attempt_count >= self.max_attempts:
            self._mark_dead(_("Maximum outbox attempts exhausted."))
            return

        self._mark_processing()

        try:
            self._process_record()
            self._mark_done()
        except Exception as exc:
            if self.attempt_count >= self.max_attempts:
                self._mark_dead(str(exc))
            else:
                self._mark_failed(str(exc))
        finally:
            self.write({"locked_until": False})
