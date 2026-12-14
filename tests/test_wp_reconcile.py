"""Conciliación de WooCommerce: selección de la transacción y transición del cobro.

Las llamadas a DynamoDB y a Pey se sustituyen solo dentro de estas pruebas.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

LAMBDAS = Path(__file__).resolve().parents[1] / "lambdas"
sys.path.insert(0, str(LAMBDAS))
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")

try:
    from shared import reconcile
except ImportError:  # pragma: no cover
    reconcile = None

PENDING = {"chargeId": "c1", "status": "pending", "peyQrId": "35abc", "amount": 0.01}


def tx(i, amount=0.01, status="PAID"):
    return {"id": i, "status": status, "amount": amount}


@unittest.skipIf(reconcile is None, "boto3 no instalado")
class ReconcileTests(unittest.TestCase):
    def test_picks_oldest_exact_paid(self):
        self.assertEqual(reconcile.paid_transaction([tx("new"), tx("old")], 0.01)["id"], "old")

    def test_rejects_wrong_amount_or_unpaid(self):
        self.assertIsNone(reconcile.paid_transaction([tx("a", 0.0), tx("b", 0.02), tx("c", status="PENDING")], 0.01))
        self.assertIsNone(reconcile.paid_transaction([tx("d", 149.99)], 150))

    def _run(self, transactions=None, claim=True, error=None):
        with mock.patch.object(reconcile, "claim_reconcile", return_value=claim), \
             mock.patch.object(reconcile, "list_qr_transactions", return_value=transactions or [], side_effect=error) as query, \
             mock.patch.object(reconcile, "mark_charge_paid") as mark, \
             mock.patch.object(reconcile, "record_webhook"), \
             mock.patch.object(reconcile, "get_charge", return_value={**PENDING, "status": "paid"}):
            return reconcile.reconcile_charge(dict(PENDING)), query, mark

    def test_marks_paid(self):
        result, _, mark = self._run([tx("t1")])
        mark.assert_called_once_with("c1", "t1", 0.01)
        self.assertEqual(result["status"], "paid")

    def test_throttled_does_not_query(self):
        result, query, mark = self._run([tx("t1")], claim=False)
        query.assert_not_called()
        mark.assert_not_called()
        self.assertEqual(result["status"], "pending")

    def test_pey_failure_stays_pending(self):
        result, _, mark = self._run(error=reconcile.PeyUpstreamError("x"))
        mark.assert_not_called()
        self.assertEqual(result["status"], "pending")


if __name__ == "__main__":
    unittest.main()
