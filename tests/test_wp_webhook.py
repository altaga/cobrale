"""Pruebas de la firma de webhooks Pey en CoDi Gateway para WooCommerce.

Sin mocks: la firma Standard Webhooks se genera y verifica con la librería real
`standardwebhooks`. Regresión: standardwebhooks v1 devuelve el dict ya parseado; el handler debe aceptarlo.

Ejecución (desde la raíz del repo):
    pip install -r lambdas/requirements.txt
    python -m unittest discover -s tests -p "test_*.py" -v
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]  # raíz del proyecto
WP_LAMBDAS = PROJECT / "lambdas"


class WordPressWebhookSignatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            from standardwebhooks import Webhook  # noqa: F401
            import boto3  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("standardwebhooks/boto3 no instalados") from exc

        sys.path.insert(0, str(WP_LAMBDAS))
        spec = importlib.util.spec_from_file_location(
            "codi_wp_webhook_handler", WP_LAMBDAS / "webhook_pey" / "handler.py"
        )
        assert spec and spec.loader
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)
        cls.secret = "whsec_" + base64.b64encode(b"clave-de-prueba-wp-0123456789abcdef").decode()

    def setUp(self) -> None:
        self._old = os.environ.get("PEY_WEBHOOK_SECRET")
        os.environ["PEY_WEBHOOK_SECRET"] = self.secret

    def tearDown(self) -> None:
        if self._old is None:
            os.environ.pop("PEY_WEBHOOK_SECRET", None)
        else:
            os.environ["PEY_WEBHOOK_SECRET"] = self._old

    def _signed(self, body: str) -> dict[str, str]:
        from standardwebhooks import Webhook

        ts = datetime.now(timezone.utc)
        return {
            "webhook-id": "msg_wp_test",
            "webhook-timestamp": str(int(ts.timestamp())),
            "webhook-signature": Webhook(self.secret).sign("msg_wp_test", ts, body),
        }

    def test_valid_signature_returns_payload_dict(self) -> None:
        body = json.dumps({"type": "codi.qr.payment_received", "transactionId": "t1", "amount": 150})
        payload = self.module._verify_signature(body, self._signed(body))
        self.assertIsInstance(payload, dict)
        self.assertEqual(payload["transactionId"], "t1")

    def test_tampered_body_returns_none(self) -> None:
        body = json.dumps({"type": "codi.qr.payment_received", "transactionId": "t1", "amount": 150})
        headers = self._signed(body)
        self.assertIsNone(self.module._verify_signature(body.replace("150", "1"), headers))

    def test_missing_secret_raises_runtime_error(self) -> None:
        os.environ.pop("PEY_WEBHOOK_SECRET", None)
        with self.assertRaises(RuntimeError):
            self.module._verify_signature("{}", {})


if __name__ == "__main__":
    unittest.main()
