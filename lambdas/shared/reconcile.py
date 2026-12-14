"""Conciliación: respaldo del webhook consultando a Pey las transacciones del QR.

Un aviso perdido o rechazado dejaría un pago real en ``pending``. Fail-closed: ante
cualquier error el cobro se queda como está.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from shared.db import ChargeStateConflict, claim_reconcile, get_charge, mark_charge_paid, record_webhook
from shared.pey_client import PeyNotConfigured, PeyUpstreamError, get_transaction, list_qr_transactions

MIN_INTERVAL_SECONDS = 15


def paid_transaction(transactions: list[dict[str, Any]], expected: Any) -> dict[str, Any] | None:
    """La transacción PAID más antigua cuyo monto es exactamente el cobrado."""
    target = Decimal(str(expected))
    for tx in reversed(transactions):  # Pey las entrega de la más nueva a la más antigua
        try:
            amount = Decimal(str(tx.get("amount")))
        except InvalidOperation:
            continue
        if tx.get("status") == "PAID" and tx.get("id") and amount == target:
            return tx
    return None


def paid_push(tx: dict[str, Any], expected: Any) -> dict[str, Any] | None:
    """La transacción del push, solo si está PAID, es de un push CoDi y el monto es exacto."""
    try:
        amount = Decimal(str(tx.get("amount")))
    except InvalidOperation:
        return None
    if (
        tx.get("status") == "PAID"
        and tx.get("id")
        and tx.get("payableType") == "API_CODI_PN"
        and amount == Decimal(str(expected))
    ):
        return tx
    return None


def reconcile_charge(charge: dict[str, Any]) -> dict[str, Any]:
    """Devuelve el cobro, actualizado si Pey confirma que ya se pagó."""
    is_push = charge.get("method") == "push"
    if charge.get("status") != "pending" or not charge.get("peyPushId" if is_push else "peyQrId"):
        return charge
    charge_id = charge["chargeId"]
    try:
        if not claim_reconcile(charge_id, MIN_INTERVAL_SECONDS):
            return charge
        if is_push:
            tx = paid_push(get_transaction(str(charge["peyPushId"])), charge.get("amount"))
        else:
            tx = paid_transaction(list_qr_transactions(str(charge["peyQrId"])), charge.get("amount"))
        if not tx:
            return charge
        try:
            mark_charge_paid(charge_id, tx["id"], float(tx["amount"]))
            record_webhook(tx["id"], "reconcile")
            print(f"[INFO] Cobro {charge_id} conciliado con la transacción {tx['id']}")
        except ChargeStateConflict:
            pass  # el webhook llegó al mismo tiempo
        return get_charge(charge_id) or charge
    except (PeyNotConfigured, PeyUpstreamError) as exc:
        print(f"[WARN] Conciliación no disponible: {exc}")
    except Exception as exc:  # noqa: BLE001 - la consulta de estado no debe caerse por esto
        print(f"[ERROR] Conciliación: {type(exc).__name__}")
    return charge
