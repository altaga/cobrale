"""POST /webhook/pey — eventos ``codi.qr.payment_received`` y ``codi.pn.payment_received`` (Standard Webhooks).

Garantías:
- Firma verificada siempre (fail-closed).
- Idempotencia: el evento se registra solo DESPUÉS de marcar el cobro como pagado;
  si la escritura falla, Pey reintenta sin perder el pago.
- Solo transiciona cobros en ``pending`` (condición en DynamoDB).
- El monto pagado debe coincidir con el monto del cobro.
"""

import json
import os
import sys
from decimal import Decimal, InvalidOperation

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.config import pey_webhook_secret
HANDLED_EVENTS = ("codi.qr.payment_received", "codi.pn.payment_received")

from shared.db import (
    ChargeStateConflict,
    find_charge_by_num_ref,
    find_charge_by_qr_id,
    get_charge,
    is_webhook_processed,
    mark_charge_paid,
    record_webhook,
)
from shared.response import error, ok
from shared.validation import amounts_match


def _verify_signature(raw_body: str, headers: dict) -> dict | None:
    """Standard Webhooks (fail-closed).

    Devuelve el payload verificado, o None si la firma no es válida. Lanza
    RuntimeError si el servidor no tiene secreto configurado.
    """
    secret = pey_webhook_secret()  # SecretNotConfigured (RuntimeError) → 503 en el handler

    from standardwebhooks import Webhook

    normalised = {k.lower(): v for k, v in (headers or {}).items()}
    try:
        payload = Webhook(secret).verify(raw_body, normalised)
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de firma = rechazo
        print(f"[WARN] Firma de webhook rechazada: {type(exc).__name__}")
        return None
    # standardwebhooks devuelve el JSON ya parseado (dict) en v1.x; se acepta también str/bytes.
    if isinstance(payload, (str, bytes)):
        try:
            payload = json.loads(payload)
        except ValueError:
            return None
    return payload if isinstance(payload, dict) else None


def _find_qr_charge(payload: dict) -> dict | None:
    charge = None
    codi_qr_id = str(payload.get("codiQrId", ""))
    num_ref = str(payload.get("numRef", ""))
    if codi_qr_id:
        charge = find_charge_by_qr_id(codi_qr_id)
    if not charge and num_ref:
        charge = find_charge_by_num_ref(num_ref)
    # Un aviso de QR nunca paga un cobro por push.
    return charge if charge and charge.get("method", "qr") == "qr" else None


def _find_push_charge(payload: dict) -> dict | None:
    """El aviso del push no trae el id del QR: se liga por el ``chargeId`` que el backend mandó
    como metadata (Pey la devuelve firmada). Solo cuenta si el cobro es de tipo push."""
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    external = metadata.get("externalMetadata") if isinstance(metadata.get("externalMetadata"), dict) else {}
    charge_id = str(external.get("chargeId") or "")
    if not charge_id or len(charge_id) > 64:
        return None
    charge = get_charge(charge_id)
    return charge if charge and charge.get("method") == "push" else None


def _paid_amount(raw) -> Decimal | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def handler(event, _context):
    raw_body = event.get("body", "") or ""
    headers = event.get("headers", {}) or {}

    try:
        payload = _verify_signature(raw_body, headers)
    except RuntimeError:
        return error("Webhook no configurado en el servidor", 503)

    if payload is None:
        return error("Firma inválida", 401)

    event_type = str(payload.get("type", ""))
    if event_type not in HANDLED_EVENTS:
        return ok({"ok": True, "ignored": True, "type": event_type})

    transaction_id = str(payload.get("transactionId", ""))
    if not transaction_id or len(transaction_id) > 128:
        return error("transactionId inválido", 400)

    paid = _paid_amount(payload.get("amount"))
    if paid is None or paid <= 0:
        return error("amount inválido en el evento de pago", 400)

    if is_webhook_processed(transaction_id):
        return ok({"ok": True, "duplicate": True})

    if event_type == "codi.pn.payment_received":
        charge = _find_push_charge(payload)
    else:
        charge = _find_qr_charge(payload)
    if not charge:
        return ok({"ok": True, "unmatched": True})

    expected = Decimal(str(charge.get("amount", "0")))
    if not amounts_match(paid, expected):
        print(f"[WARN] Monto no coincide para {charge['chargeId']}")
        return ok({"ok": True, "status": "amount_mismatch", "chargeId": charge["chargeId"]})

    try:
        result = mark_charge_paid(charge["chargeId"], transaction_id, float(paid))
    except ChargeStateConflict:
        return ok({"ok": True, "alreadyProcessed": True, "chargeId": charge["chargeId"]})
    except Exception as exc:  # noqa: BLE001
        print(f"[ERROR] Update DynamoDB: {type(exc).__name__}")
        return error("No se pudo actualizar el cobro", 500)

    # Solo tras escribir con éxito se registra el evento (si falla antes, Pey reintenta).
    record_webhook(transaction_id, headers.get("webhook-id", ""))
    return ok({"ok": True, **result})
