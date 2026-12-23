"""
Unit test suite for Coffer Python SDK core models, authentication, and client.
"""

import io
import time
import unittest
import urllib.error
from unittest.mock import patch
from coffer_sdk.models import (
    Institution,
    Party,
    Account,
    AccountCategory,
    Currency,
    PaymentRail,
    TransferRequest,
    TransferResponse,
    NettingObligation,
    NettingResult,
)
from coffer_sdk.auth import HmacAuthenticator
from coffer_sdk.client import CofferClient, CofferApiError


class TestCofferSdkModels(unittest.TestCase):

    def test_institution_serialization(self):
        inst = Institution(bic="CHASUS33XXX", name="JPMorgan Chase", country="US")
        d = inst.to_dict()
        self.assertEqual(d["bic"], "CHASUS33XXX")
        self.assertEqual(d["name"], "JPMorgan Chase")
        self.assertEqual(d["country"], "US")

        recovered = Institution.from_dict(d)
        self.assertEqual(recovered.bic, inst.bic)
        self.assertEqual(recovered.name, inst.name)
        self.assertEqual(recovered.country, inst.country)

    def test_account_serialization(self):
        acct = Account(
            id="ACT-001",
            bic="CHASUS33XXX",
            currency="USD",
            category=AccountCategory.SETTLEMENT.value,
            balance="1500000.50",
            held_balance="5000.00"
        )
        d = acct.to_dict()
        self.assertEqual(d["balance"], "1500000.50")
        recovered = Account.from_dict(d)
        self.assertEqual(recovered.id, "ACT-001")
        self.assertEqual(recovered.held_balance, "5000.00")

    def test_account_active_must_be_a_json_boolean(self):
        base = dict(id="ACT-001", bic="TEST", currency="USD", category="ASSET")
        self.assertTrue(Account.from_dict(base).is_active)
        for valid in (True, False):
            self.assertIs(Account.from_dict({**base, "is_active": valid}).is_active, valid)
        for malformed in ("false", "true", 0, 1, None, [], {}):
            with self.subTest(malformed=malformed):
                with self.assertRaisesRegex(ValueError, "is_active must be a boolean"):
                    Account.from_dict({**base, "is_active": malformed})

    def test_netting_balance_must_be_a_json_boolean(self):
        base = {"cycle_id": "test-cycle"}
        self.assertFalse(NettingResult.from_dict(base).is_balanced)
        for value in (True, False):
            self.assertIs(NettingResult.from_dict({**base, "is_balanced": value}).is_balanced, value)
        for value in ("false", "true", 0, 1, None, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "is_balanced must be a boolean"):
                NettingResult.from_dict({**base, "is_balanced": value})

    def test_transfer_request_serialization(self):
        debtor_inst = Institution(bic="CHASUS33XXX", name="JPMorgan", country="US")
        creditor_inst = Institution(bic="BOFAUS3NXXX", name="Bank of America", country="US")
        req = TransferRequest(
            idempotency_key="IDEMP-12345",
            debtor=Party(account_id="ACT-DEBTOR", institution=debtor_inst),
            creditor=Party(account_id="ACT-CREDITOR", institution=creditor_inst),
            currency=Currency.USD.value,
            amount="45000.00",
            charge_bearer="SLEV",
            memo="Treasury wire"
        )
        d = req.to_dict()
        self.assertEqual(d["idempotency_key"], "IDEMP-12345")
        self.assertEqual(d["amount"], "45000.00")

        recovered = TransferRequest.from_dict(d)
        self.assertEqual(recovered.idempotency_key, req.idempotency_key)
        self.assertEqual(recovered.debtor.account_id, "ACT-DEBTOR")
        self.assertEqual(recovered.creditor.institution.bic, "BOFAUS3NXXX")


class TestCofferClientErrors(unittest.TestCase):

    def test_health_reports_a_malformed_success_response_as_a_coffer_error(self):
        for payload in (b"", b'["ok"]', b"truncated JSON", b"\xff"):
            with self.subTest(payload=payload):
                with patch("coffer_sdk.client.urllib.request.urlopen") as urlopen:
                    response = urlopen.return_value.__enter__.return_value
                    response.status = 200
                    response.read.return_value = payload
                    with self.assertRaisesRegex(CofferApiError, "expected a UTF-8 JSON object") as caught:
                        CofferClient().health()
                self.assertEqual(caught.exception.status_code, 200)
                self.assertEqual(caught.exception.payload, {})

    def test_netting_client_does_not_turn_string_false_into_balanced(self):
        with patch("coffer_sdk.client.urllib.request.urlopen") as urlopen:
            wire = urlopen.return_value.__enter__.return_value
            wire.status = 200
            wire.read.return_value = b'{"cycle_id":"test-cycle","is_balanced":"false"}'
            with self.assertRaisesRegex(ValueError, "is_balanced must be a boolean"):
                CofferClient().execute_netting_cycle([])
            wire.read.return_value = b'{"cycle_id":"test-cycle","is_balanced":false}'
            self.assertIs(CofferClient().execute_netting_cycle([]).is_balanced, False)

    def test_http_error_response_is_closed_after_decoding(self):
        body = io.BytesIO(b'{"message":"unavailable"}')
        error = urllib.error.HTTPError(
            "http://127.0.0.1:8990/health", 503, "Unavailable", {}, body
        )
        with patch("coffer_sdk.client.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(CofferApiError) as caught:
                CofferClient().health()
        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(caught.exception.payload, {"message": "unavailable"})
        self.assertTrue(body.closed)


    def test_metrics_preserves_http_failure_and_closes_body(self):
        body = io.BytesIO(b'gateway temporarily unavailable')
        error = urllib.error.HTTPError(
            "http://127.0.0.1:8990/metrics", 503, "Unavailable", {}, body
        )
        with patch("coffer_sdk.client.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(CofferApiError) as caught:
                CofferClient().get_metrics()
        self.assertEqual(caught.exception.status_code, 503)
        self.assertTrue(body.closed)

class TestHmacAuthentication(unittest.TestCase):

    def setUp(self):
        self.auth = HmacAuthenticator(api_key="KEY-789", secret_key="SUPER-SECRET-COFFER-KEY")

    def test_sign_and_verify_valid_request(self):
        method = "POST"
        path = "/api/v1/transfers"
        body = '{"amount":"100.00"}'
        headers = self.auth.sign_request(method, path, body)

        self.assertIn("X-Coffer-Key", headers)
        self.assertIn("X-Coffer-Timestamp", headers)
        self.assertIn("X-Coffer-Signature", headers)

        is_valid = self.auth.verify_signature(
            method=method,
            path=path,
            timestamp=headers["X-Coffer-Timestamp"],
            body=body,
            signature=headers["X-Coffer-Signature"]
        )
        self.assertTrue(is_valid)

    def test_signature_tamper_detection(self):
        method = "POST"
        path = "/api/v1/transfers"
        body = '{"amount":"100.00"}'
        headers = self.auth.sign_request(method, path, body)

        tampered_body = '{"amount":"999999.00"}'
        is_valid = self.auth.verify_signature(
            method=method,
            path=path,
            timestamp=headers["X-Coffer-Timestamp"],
            body=tampered_body,
            signature=headers["X-Coffer-Signature"]
        )
        self.assertFalse(is_valid)

    def test_timestamp_drift_replay_rejection(self):
        method = "GET"
        path = "/api/v1/accounts/ACT-001"
        stale_timestamp = str(int(time.time()) - 400) # Exceeds 300s window

        is_valid = self.auth.verify_signature(
            method=method,
            path=path,
            timestamp=stale_timestamp,
            body="",
            signature="mock-sig",
            max_drift_seconds=300
        )
        self.assertFalse(is_valid)


if __name__ == "__main__":
    unittest.main()
