from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTmsApi(TransactionCase):
    def test_token_is_hashed_and_scoped(self):
        credential = self.env["tms.api.credential"].create({
            "name": "Mobile driver integration",
            "user_id": self.env.user.id,
            "scope_codes": "tms:read\nevent:write",
        })
        token = "secret-not-persisted"
        credential.token_hash = credential.hash_token(token)
        self.assertNotEqual(credential.token_hash, token)
        self.assertEqual(
            self.env["tms.api.credential"].authenticate(token),
            credential,
        )
        self.assertTrue(credential.has_scope("event:write"))
        self.assertFalse(credential.has_scope("pod:write"))

    def test_idempotency_unique_per_endpoint(self):
        credential = self.env["tms.api.credential"].create({
            "name": "ERP integration", "user_id": self.env.user.id,
        })
        values = {
            "credential_id": credential.id, "key": "operation-001",
            "endpoint": "/api/tms/v1/events", "method": "POST", "request_hash": "abc",
        }
        self.env["tms.api.idempotency"].create(values)
        with self.assertRaises(ValidationError):
            self.env["tms.api.idempotency"].create(values)

    def test_incomplete_idempotency_record_has_no_replay_payload(self):
        credential = self.env["tms.api.credential"].create({
            "name": "Concurrent integration", "user_id": self.env.user.id,
        })
        record = self.env["tms.api.idempotency"].create({
            "credential_id": credential.id,
            "key": "operation-in-progress",
            "endpoint": "/api/tms/v1/events",
            "method": "POST",
            "request_hash": "abc",
        })
        self.assertFalse(record.response_payload)
        self.assertFalse(record.status_code)
