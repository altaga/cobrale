"""Pruebas del motor WordPress/WooCommerce (CoDi Gateway para WooCommerce).

- Unitarias: cuerpo acotado, cabeceras de seguridad, formato de llaves, secretos no configurados.
- Integración (solo si AWS_ENDPOINT_URL apunta a DynamoDB Local): llaves reales, aislamiento
  entre comercios, idempotencia y liberación de reclamaciones. Sin llave de Pey el flujo de
  cobro responde 503; no hay simulación de Pey.

Ejecución (desde la raíz del repo, con el stack local arriba):
    AWS_ENDPOINT_URL=http://host.docker.internal:8000 CHARGES_TABLE=codi-wp-charges ...
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import secrets
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]  # raíz del proyecto
WP_LAMBDAS = PROJECT / "lambdas"
WP_OPS = PROJECT / "ops"

for _k in ("PEY_API_KEY", "PEY_SECRET_ID", "PEY_WEBHOOK_SECRET", "PEY_WEBHOOK_SECRET_ID"):
    os.environ.pop(_k, None)
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("CHARGES_TABLE", "codi-wp-charges")
sys.path.insert(0, str(WP_LAMBDAS))

from shared.auth import KEY_RE, AuthError, authenticate, hash_key  # noqa: E402
from shared.config import SecretNotConfigured, pey_api_key  # noqa: E402
from shared.http import MAX_BODY_BYTES, PayloadTooLarge, read_json_body  # noqa: E402
from shared.response import ok  # noqa: E402
from shared.validation import ValidationError  # noqa: E402

INTEGRATION = bool(os.environ.get("AWS_ENDPOINT_URL"))


def _load_handler(folder: str):
    spec = importlib.util.spec_from_file_location(f"wp_engine_{folder}", WP_LAMBDAS / folder / "handler.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handler


def _event(raw_key: str | None = None, body: dict | str | None = None, path_params: dict | None = None) -> dict:
    headers = {}
    if raw_key is not None:
        headers["Authorization"] = f"Bearer {raw_key}"
    payload = body if isinstance(body, str) else json.dumps(body) if body is not None else ""
    return {"headers": headers, "body": payload, "pathParameters": path_params or {}}


def _new_key() -> str:
    raw = "cgwp_live_" + secrets.token_urlsafe(32)
    assert KEY_RE.match(raw)
    return raw


class UnitTests(unittest.TestCase):
    def test_key_format_rejects_bad_values(self) -> None:
        for raw in ["", "Bearer x", "cgwp_live_short", "cgwp_dev_" + "a" * 43, "cgwp_live_" + "a" * 42 + "!"]:
            with self.subTest(raw=raw):
                self.assertIsNone(KEY_RE.match(raw))
        self.assertIsNotNone(KEY_RE.match(_new_key()))

    def test_hash_is_sha256_hex_and_stable(self) -> None:
        h = hash_key("cgwp_live_" + "a" * 43)
        self.assertEqual(len(h), 64)
        self.assertEqual(h, hash_key("cgwp_live_" + "a" * 43))
        self.assertNotIn("cgwp_live", h)

    def test_authenticate_rejects_missing_header_without_db(self) -> None:
        with self.assertRaises(AuthError):
            authenticate({"headers": {}})
        with self.assertRaises(AuthError):
            authenticate({"headers": {"Authorization": "Basic abc"}})
        with self.assertRaises(AuthError):
            authenticate({"headers": {"Authorization": "Bearer not-a-key"}})

    def test_body_limit_enforced(self) -> None:
        big = json.dumps({"x": "a" * (MAX_BODY_BYTES + 10)})
        with self.assertRaises(PayloadTooLarge):
            read_json_body({"body": big})

    def test_body_base64_and_validation(self) -> None:
        raw = base64.b64encode(json.dumps({"orderId": "1"}).encode()).decode()
        self.assertEqual(read_json_body({"body": raw, "isBase64Encoded": True}), {"orderId": "1"})
        with self.assertRaises(ValidationError):
            read_json_body({"body": "[1,2]"})
        with self.assertRaises(ValidationError):
            read_json_body({"body": "{no-json"})
        self.assertEqual(read_json_body({"body": ""}), {})

    def test_responses_send_no_cors_and_no_store(self) -> None:
        resp = ok({"a": 1})
        self.assertNotIn("Access-Control-Allow-Origin", resp["headers"])
        self.assertEqual(resp["headers"]["Cache-Control"], "no-store")
        self.assertEqual(resp["headers"]["X-Content-Type-Options"], "nosniff")

    def test_missing_pey_secret_is_explicit(self) -> None:
        with self.assertRaises(SecretNotConfigured):
            pey_api_key()


@unittest.skipUnless(INTEGRATION, "requiere AWS_ENDPOINT_URL (DynamoDB Local)")
class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from shared import db

        cls.db = db
        cls.create = staticmethod(_load_handler("create_charge"))
        cls.status = staticmethod(_load_handler("get_status"))
        cls.whoami = staticmethod(_load_handler("whoami"))
        cls.key_a = _new_key()
        cls.key_b = _new_key()
        cls.tenant_a = f"tenant-a-{secrets.token_hex(4)}"
        cls.tenant_b = f"tenant-b-{secrets.token_hex(4)}"
        db.put_key_record(hash_key(cls.key_a), cls.tenant_a, "prueba A")
        db.put_key_record(hash_key(cls.key_b), cls.tenant_b, "prueba B")

    def test_valid_key_authenticates_to_its_tenant(self) -> None:
        self.assertEqual(authenticate(_event(self.key_a)), self.tenant_a)
        self.assertEqual(authenticate(_event(self.key_b)), self.tenant_b)

    def test_revoked_key_is_rejected(self) -> None:
        raw = _new_key()
        self.db.put_key_record(hash_key(raw), "tenant-rev", "revocar")
        self.assertEqual(authenticate(_event(raw)), "tenant-rev")
        self.assertTrue(self.db.revoke_key_record(hash_key(raw)))
        with self.assertRaises(AuthError):
            authenticate(_event(raw))

    def test_unknown_key_is_rejected(self) -> None:
        with self.assertRaises(AuthError):
            authenticate(_event(_new_key()))

    def test_create_requires_key(self) -> None:
        resp = self.create(_event(None, {"orderId": "1", "amount": 10}), None)
        self.assertEqual(resp["statusCode"], 401)

    def test_create_without_pey_is_503_and_releases_claim(self) -> None:
        order = f"ord-{secrets.token_hex(4)}"
        body = {"orderId": order, "amount": 10}
        first = self.create(_event(self.key_a, body), None)
        second = self.create(_event(self.key_a, body), None)
        self.assertEqual(first["statusCode"], 503)
        self.assertEqual(second["statusCode"], 503)
        self.assertIsNone(self.db.get_order_charge_id(self.tenant_a, order))

    def test_oversized_body_is_413(self) -> None:
        resp = self.create(_event(self.key_a, {"orderId": "1", "amount": 10, "pad": "x" * MAX_BODY_BYTES}), None)
        self.assertEqual(resp["statusCode"], 413)

    def test_invalid_amount_is_400(self) -> None:
        resp = self.create(_event(self.key_a, {"orderId": "1", "amount": -5}), None)
        self.assertEqual(resp["statusCode"], 400)

    def test_tenant_isolation_on_status(self) -> None:
        charge_id = self.db.new_charge_id()
        self.db.create_charge(
            charge_id=charge_id,
            tenant_id=self.tenant_a,
            order_id=f"iso-{secrets.token_hex(3)}",
            amount=50.0,
            concept="prueba",
            num_ref="123456",
            pey_qr_id=f"qr-{charge_id}",
            qr_string="qr",
        )
        path = {"chargeId": charge_id}
        self.assertEqual(self.status(_event(self.key_a, path_params=path), None)["statusCode"], 200)
        self.assertEqual(self.status(_event(self.key_b, path_params=path), None)["statusCode"], 404)

    def test_paid_charge_returns_transaction_id(self) -> None:
        charge_id = self.db.new_charge_id()
        self.db.create_charge(
            charge_id=charge_id,
            tenant_id=self.tenant_a,
            order_id=f"paid-{secrets.token_hex(3)}",
            amount=20.0,
            concept="prueba",
            num_ref="654321",
            pey_qr_id=f"qr-{charge_id}",
            qr_string="qr",
        )
        self.db.mark_charge_paid(charge_id, "txn-test", 20.0)
        resp = self.status(_event(self.key_a, path_params={"chargeId": charge_id}), None)
        body = json.loads(resp["body"])
        self.assertEqual(resp["statusCode"], 200)
        self.assertEqual(body["status"], "paid")
        self.assertEqual(body["transactionId"], "txn-test")

    def test_order_claim_is_exclusive(self) -> None:
        order = f"claim-{secrets.token_hex(3)}"
        self.assertTrue(self.db.claim_order_charge(self.tenant_a, order, "c1"))
        self.assertFalse(self.db.claim_order_charge(self.tenant_a, order, "c2"))
        self.db.release_order_claim(self.tenant_a, order, "otro")
        self.assertEqual(self.db.get_order_charge_id(self.tenant_a, order), "c1")
        self.db.release_order_claim(self.tenant_a, order, "c1")
        self.assertIsNone(self.db.get_order_charge_id(self.tenant_a, order))

    def test_whoami_reports_config_without_secrets(self) -> None:
        resp = self.whoami(_event(self.key_a), None)
        body = json.loads(resp["body"])
        self.assertEqual(resp["statusCode"], 200)
        self.assertEqual(body["tenantId"], self.tenant_a)
        self.assertFalse(body["peyConfigured"])
        self.assertNotIn("cgwp_", resp["body"])

    def test_ops_cli_module_loads_and_rejects_bad_revoke_input(self) -> None:
        sys.path.insert(0, str(WP_OPS))
        import keys as ops  # noqa: WPS433 - módulo de operación del repo

        with self.assertRaises(SystemExit):
            ops.revoke("no-es-una-llave")


if __name__ == "__main__":
    unittest.main()
