"""CoDi push (POST /codi/pn) en CoDi Gateway para WooCommerce.

Sin llamadas reales a Pey: `requests` se sustituye solo dentro de estas pruebas, para verificar lo que
se envía y cómo se interpreta la respuesta. Las pruebas de integración usan DynamoDB Local
(`AWS_ENDPOINT_URL`) y firman los avisos con la librería real `standardwebhooks`.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import secrets
import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

LAMBDAS = Path(__file__).resolve().parents[1] / "lambdas"
sys.path.insert(0, str(LAMBDAS))
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("CHARGES_TABLE", "codi-wp-charges")

from shared import pey_client, reconcile  # noqa: E402
from shared.auth import KEY_RE, hash_key  # noqa: E402
from shared.validation import ValidationError, amounts_match, validate_method, validate_phone  # noqa: E402

INTEGRATION = bool(os.environ.get("AWS_ENDPOINT_URL"))


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._data = status, data

    def json(self):
        if self._data is None:
            raise ValueError("sin JSON")
        return self._data


def _load_handler(folder: str):
    spec = importlib.util.spec_from_file_location(f"wp_push_{folder}", LAMBDAS / folder / "handler.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handler


class ValidationTests(unittest.TestCase):
    def test_method_defaults_to_qr(self):
        self.assertEqual(validate_method(None), "qr")
        self.assertEqual(validate_method(""), "qr")
        self.assertEqual(validate_method("PUSH"), "push")

    def test_method_rejects_unknown(self):
        for bad in ("link", "card", 1, ["push"]):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                validate_method(bad)

    def test_phone_needs_exactly_ten_digits(self):
        self.assertEqual(validate_phone("5512345678"), "5512345678")
        for bad in (None, "", True, "551234567", "55123456789", "55 1234 5678", "+525512345678", "55123abc78"):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                validate_phone(bad)

    def test_amount_must_be_exact_to_the_cent(self):
        self.assertTrue(amounts_match(Decimal("150.00"), Decimal("150.00")))
        self.assertTrue(amounts_match(Decimal("150"), Decimal("150.00")))
        self.assertFalse(amounts_match(Decimal("150.01"), Decimal("150.00")))
        self.assertFalse(amounts_match(Decimal("149.99"), Decimal("150.00")))
        self.assertFalse(amounts_match(Decimal("150.001"), Decimal("150.00")))


class PeyPushClientTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(pey_client, "_api_key", return_value="clave-de-prueba")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _create(self, response):
        with mock.patch("requests.post", return_value=response) as post:
            result = pey_client.create_codi_push(
                amount=0.01, concept="Pedido 1", num_ref="123456", phone_number="5512345678",
                metadata={"chargeId": "c1", "product": "codi-gateway-woo"},
            )
        return result, post

    def test_posts_to_codi_pn_with_the_exact_fields(self):
        result, post = self._create(Resp(200, {"transactionId": "01M3QR5E7XHXMNZDEPFH3JAWS0", "codiId": "123"}))
        self.assertEqual(result, {"peyPushId": "01M3QR5E7XHXMNZDEPFH3JAWS0", "codiId": "123"})
        args, kwargs = post.call_args
        self.assertTrue(args[0].endswith("/codi/pn"))
        self.assertEqual(kwargs["json"]["phoneNumber"], "5512345678")
        self.assertEqual(kwargs["json"]["amount"], 0.01)
        self.assertEqual(kwargs["json"]["metadata"]["chargeId"], "c1")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertGreaterEqual(kwargs["json"]["expiration"], 360)  # mínimo que acepta Pey

    def test_pey_error_is_upstream_error(self):
        for status in (400, 429, 500, 503):
            with self.subTest(status=status), self.assertRaises(pey_client.PeyUpstreamError):
                self._create(Resp(status, {}))

    def test_response_without_valid_transaction_id_is_rejected(self):
        for data in ({}, {"codiId": "1"}, {"transactionId": "../x"}, None):
            with self.subTest(data=data), self.assertRaises(pey_client.PeyUpstreamError):
                self._create(Resp(200, data))

    def test_error_message_never_includes_the_phone(self):
        with self.assertRaises(pey_client.PeyUpstreamError) as ctx:
            self._create(Resp(400, {"error": "5512345678"}))
        self.assertNotIn("5512345678", str(ctx.exception))

    def test_get_transaction_returns_only_safe_fields(self):
        data = {"id": "01ABC", "status": "PAID", "amount": 0.01, "payableType": "API_CODI_PN",
                "metadata": {"clabe": "000000000000000000"}}
        with mock.patch("requests.get", return_value=Resp(200, data)) as get:
            tx = pey_client.get_transaction("01ABC")
        self.assertTrue(get.call_args[0][0].endswith("/transaction/01ABC"))
        self.assertEqual(set(tx), {"id", "status", "amount", "payableType"})

    def test_get_transaction_rejects_unsafe_ids_without_calling_pey(self):
        with mock.patch("requests.get") as get:
            for bad in ("", "../x", "a/b", "x" * 65):
                with self.subTest(bad=bad), self.assertRaises(pey_client.PeyUpstreamError):
                    pey_client.get_transaction(bad)
            get.assert_not_called()


PUSH = {"chargeId": "c1", "status": "pending", "method": "push", "peyPushId": "01ABC", "amount": 0.01}


class ReconcilePushTests(unittest.TestCase):
    def test_paid_push_must_match_status_type_and_exact_amount(self):
        ok = {"id": "t", "status": "PAID", "amount": 0.01, "payableType": "API_CODI_PN"}
        self.assertIsNotNone(reconcile.paid_push(ok, 0.01))
        for change in ({"status": "PENDING"}, {"amount": 0.02}, {"payableType": "API_CODI_QR"}, {"payableType": ""}, {"id": ""}):
            with self.subTest(change=change):
                self.assertIsNone(reconcile.paid_push({**ok, **change}, 0.01))

    def _run(self, charge, tx):
        with mock.patch.object(reconcile, "claim_reconcile", return_value=True), \
             mock.patch.object(reconcile, "get_transaction", return_value=tx) as get, \
             mock.patch.object(reconcile, "list_qr_transactions") as qr, \
             mock.patch.object(reconcile, "mark_charge_paid") as mark, \
             mock.patch.object(reconcile, "record_webhook"), \
             mock.patch.object(reconcile, "get_charge", return_value={**charge, "status": "paid"}):
            return reconcile.reconcile_charge(dict(charge)), get, qr, mark

    def test_push_charge_is_reconciled_with_its_transaction_not_a_qr(self):
        tx = {"id": "01ABC", "status": "PAID", "amount": 0.01, "payableType": "API_CODI_PN"}
        result, get, qr, mark = self._run(PUSH, tx)
        get.assert_called_once_with("01ABC")
        qr.assert_not_called()
        mark.assert_called_once_with("c1", "01ABC", 0.01)
        self.assertEqual(result["status"], "paid")

    def test_unpaid_push_stays_pending(self):
        tx = {"id": "01ABC", "status": "PENDING", "amount": 0.01, "payableType": "API_CODI_PN"}
        result, _, _, mark = self._run(PUSH, tx)
        mark.assert_not_called()
        self.assertEqual(result["status"], "pending")

    def test_push_charge_without_push_id_is_left_alone(self):
        charge = {k: v for k, v in PUSH.items() if k != "peyPushId"}
        result, get, _, mark = self._run(charge, {})
        get.assert_not_called()
        mark.assert_not_called()
        self.assertEqual(result["status"], "pending")


@unittest.skipUnless(INTEGRATION, "requiere AWS_ENDPOINT_URL (DynamoDB Local)")
class PushIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from shared import db

        cls.secret = "whsec_" + base64.b64encode(b"clave-prueba-woo-0123456789abcd").decode()
        cls._env = mock.patch.dict(os.environ, {"PEY_WEBHOOK_SECRET": cls.secret})
        cls._env.start()
        cls.db = db
        cls.create = staticmethod(_load_handler("create_charge"))
        cls.status = staticmethod(_load_handler("get_status"))
        cls.webhook = staticmethod(_load_handler("webhook_pey"))
        cls.key = "cgwp_live_" + secrets.token_urlsafe(32)
        assert KEY_RE.match(cls.key)
        cls.tenant = f"tenant-push-{secrets.token_hex(4)}"
        db.put_key_record(hash_key(cls.key), cls.tenant, "prueba push")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._env.stop()

    def _event(self, body, key=None, path=None):
        return {"headers": {"Authorization": f"Bearer {key or self.key}"}, "body": json.dumps(body), "pathParameters": path or {}}

    def _seed(self, method="push", amount=150.0):
        charge_id = self.db.new_charge_id()
        extra = {"pey_push_id": f"01{secrets.token_hex(12).upper()}"} if method == "push" else {"pey_qr_id": f"qr{secrets.token_hex(6)}", "qr_string": "qr"}
        self.db.create_charge(
            charge_id=charge_id, tenant_id=self.tenant, order_id=f"o-{secrets.token_hex(3)}", amount=amount,
            concept="prueba", num_ref=str(secrets.randbelow(900000) + 100000), method=method, **extra,
        )
        return self.db.get_charge(charge_id)

    def _signed(self, payload: dict) -> dict:
        from standardwebhooks import Webhook

        body = json.dumps(payload)
        mid = f"msg_{secrets.token_hex(6)}"
        ts = datetime.now(timezone.utc)
        return {
            "headers": {
                "webhook-id": mid,
                "webhook-timestamp": str(int(ts.timestamp())),
                "webhook-signature": Webhook(self.secret).sign(mid, ts, body),
            },
            "body": body,
        }

    def _push_event(self, charge, tx, amount=150):
        return self._signed({
            "type": "codi.pn.payment_received", "transactionId": tx, "amount": amount, "numRef": "0",
            "metadata": {"externalMetadata": {"chargeId": charge["chargeId"], "product": "codi-gateway-woo"}},
        })

    def test_push_webhook_marks_push_charge_paid_once(self):
        charge, tx = self._seed(), f"tx{secrets.token_hex(8)}"
        resp = self.webhook(self._push_event(charge, tx), None)
        self.assertEqual(resp["statusCode"], 200)
        self.assertEqual(json.loads(resp["body"]).get("status"), "paid")
        dup = self.webhook(self._push_event(charge, tx), None)
        self.assertTrue(json.loads(dup["body"]).get("duplicate"))
        owner = json.loads(self.status(self._event({}, path={"chargeId": charge["chargeId"]}), None)["body"])
        self.assertEqual((owner["status"], owner["method"], owner["transactionId"]), ("paid", "push", tx))

    def test_push_webhook_with_other_amount_does_not_pay(self):
        charge = self._seed()
        for amount in (150.01, 149.99):
            resp = self.webhook(self._push_event(charge, f"tx{secrets.token_hex(8)}", amount), None)
            self.assertEqual(json.loads(resp["body"]).get("status"), "amount_mismatch")
        self.assertEqual(self.db.get_charge(charge["chargeId"])["status"], "pending")

    def test_push_event_never_pays_a_qr_charge_nor_an_unknown_one(self):
        qr = self._seed(method="qr")
        resp = self.webhook(self._push_event(qr, f"tx{secrets.token_hex(8)}"), None)
        self.assertTrue(json.loads(resp["body"]).get("unmatched"))
        resp = self.webhook(self._push_event({"chargeId": "no-existe"}, f"tx{secrets.token_hex(8)}"), None)
        self.assertTrue(json.loads(resp["body"]).get("unmatched"))

    def test_qr_event_never_pays_a_push_charge_by_numref(self):
        charge = self._seed()
        resp = self.webhook(self._signed({
            "type": "codi.qr.payment_received", "transactionId": f"tx{secrets.token_hex(8)}",
            "amount": 150, "numRef": charge["numRef"], "codiQrId": "",
        }), None)
        self.assertTrue(json.loads(resp["body"]).get("unmatched"))
        self.assertEqual(self.db.get_charge(charge["chargeId"])["status"], "pending")

    def test_create_push_stores_no_phone_and_checks_input(self):
        fake = mock.Mock(return_value={"peyPushId": "01TESTPUSH000000000000000", "codiId": "1"})
        order = f"p-{secrets.token_hex(3)}"
        body = {"orderId": order, "amount": 0.01, "method": "push", "phoneNumber": "5512345678"}
        with mock.patch.dict(self.create.__globals__, {"create_codi_push": fake}):
            resp = self.create(self._event(body), None)
            self.assertEqual(resp["statusCode"], 201)
            charge = json.loads(resp["body"])
            self.assertEqual((charge["method"], charge["qrString"]), ("push", ""))
            self.assertEqual(fake.call_args.kwargs["phone_number"], "5512345678")
            self.assertEqual(fake.call_args.kwargs["metadata"]["chargeId"], charge["chargeId"])
            stored = self.db.get_charge(charge["chargeId"])
            self.assertNotIn("5512345678", json.dumps(stored, default=str))
            self.assertEqual(stored["peyPushId"], "01TESTPUSH000000000000000")
            self.assertNotIn("peyQrId", stored)
            again = self.create(self._event(body), None)  # mismo pedido y método: mismo cobro, sin llamar a Pey
            self.assertEqual(json.loads(again["body"])["chargeId"], charge["chargeId"])
            self.assertEqual(fake.call_count, 1)
            other = self.create(self._event({"orderId": order, "amount": 0.01}), None)  # otra forma de pago
            self.assertEqual(other["statusCode"], 409)

    def test_create_push_requires_a_valid_phone(self):
        for phone in (None, "", "123", "55123456789"):
            with self.subTest(phone=phone):
                body = {"orderId": f"v-{secrets.token_hex(3)}", "amount": 0.01, "method": "push"}
                if phone is not None:
                    body["phoneNumber"] = phone
                self.assertEqual(self.create(self._event(body), None)["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()
