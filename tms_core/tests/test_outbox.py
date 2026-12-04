from odoo.tests.common import TransactionCase


class TestTmsOutbox(TransactionCase):
    def test_processing_cron_is_installed_and_active(self):
        cron = self.env.ref("tms_core.ir_cron_tms_process_integration_outbox")
        self.assertTrue(cron.active)
        self.assertEqual(cron.model_id.model, "tms.integration.outbox")

    def test_enqueue_is_idempotent(self):
        outbox = self.env["tms.integration.outbox"]
        first = outbox.enqueue(
            "api.event.received",
            {"type": "test"},
            idempotency_key="dup-key",
            company_id=self.env.company,
        )
        second = outbox.enqueue(
            "api.event.received",
            {"type": "test-2"},
            idempotency_key="dup-key",
            company_id=self.env.company,
        )
        self.assertEqual(first.id, second.id)

    def test_supported_event_transitions_to_done(self):
        outbox = self.env["tms.integration.outbox"].create(
            {
                "name": "api.event.received",
                "event_type": "api.event.received",
                "payload": {"order_id": 123},
                "idempotency_key": "supported-event",
                "company_id": self.env.company.id,
            }
        )

        self.env["tms.integration.outbox"].cron_process()
        outbox.invalidate_recordset(["state", "attempt_count"])

        self.assertEqual(outbox.state, "done")
        self.assertEqual(outbox.attempt_count, 1)

    def test_unsupported_event_reaches_dead_after_retries(self):
        outbox = self.env["tms.integration.outbox"].create(
            {
                "name": "unsupported.event",
                "event_type": "unsupported.event",
                "payload": {"order_id": 123},
                "idempotency_key": "unsupported-event",
                "max_attempts": 3,
                "company_id": self.env.company.id,
            }
        )

        for _ in range(3):
            outbox._cron_process_single()
            outbox.invalidate_recordset(["state", "attempt_count"])

        self.assertEqual(outbox.state, "dead")
        self.assertEqual(outbox.attempt_count, 3)
        self.assertEqual(outbox.last_error_code, "OUTBOX_EXHAUSTED")
