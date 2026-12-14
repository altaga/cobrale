"""POST /charges — crea un cobro CoDi (Pey) para un pedido WooCommerce.

Autenticación: ``Authorization: Bearer <llave de comercio>``.
Idempotente por pedido: reintentar el mismo ``orderId`` devuelve el mismo cobro
(o 409 si el monto cambió). Si Pey falla, la reclamación se libera para reintentar.

Cuerpo JSON:
    {"orderId": "12345", "amount": 150.00, "concept": "Pedido #12345"}
"""

import os
import secrets
import sys
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.auth import AuthError, authenticate
from shared.db import (
    claim_order_charge,
    create_charge,
    get_charge,
    get_order_charge_id,
    new_charge_id,
    release_order_claim,
)
from shared.http import PayloadTooLarge, read_json_body
from shared.pey_client import PeyNotConfigured, PeyUpstreamError, create_codi_push, create_codi_qr
from shared.response import error, ok, unauthorized
from shared.validation import (
    ValidationError,
    amounts_match,
    clean_concept,
    parse_amount,
    validate_method,
    validate_order_id,
    validate_phone,
)

CHARGE_TTL_SECONDS = 600


def _public(charge: dict) -> dict:
    return {
        "chargeId": charge["chargeId"],
        "orderId": charge.get("orderId", ""),
        "status": charge.get("status", "pending"),
        "amount": float(charge["amount"]),
        "currency": "MXN",
        "numRef": charge.get("numRef", ""),
        "method": charge.get("method", "qr"),
        "peyQrId": charge.get("peyQrId", ""),
        "qrString": charge.get("qrString", ""),
    }


def _replay(tenant_id: str, order_id: str, amount: Decimal, method: str):
    """Devuelve la respuesta de un cobro existente del mismo pedido, o None si no existe."""
    existing_id = get_order_charge_id(tenant_id, order_id)
    if not existing_id:
        return None
    charge = get_charge(existing_id)
    if not charge or charge.get("tenantId") != tenant_id:
        return None
    if not amounts_match(Decimal(str(charge["amount"])), amount):
        return error("Ya existe un cobro para este pedido con otro monto", 409)
    if charge.get("method", "qr") != method:
        return error("Ya existe un cobro para este pedido con otra forma de pago", 409)
    return ok(_public(charge), 200)


def handler(event, _context):
    try:
        tenant_id = authenticate(event)
    except AuthError:
        return unauthorized()

    try:
        body = read_json_body(event)
        order_id = validate_order_id(body.get("orderId", body.get("order_id")), required=True)
        amount = parse_amount(body.get("amount"))
        concept = clean_concept(body.get("concept"), default=f"Pedido #{order_id}"[:40])
        method = validate_method(body.get("method"))
        # El celular solo se reenvía a Pey: no se guarda ni se registra.
        phone = validate_phone(body.get("phoneNumber")) if method == "push" else ""
    except PayloadTooLarge:
        return error("El cuerpo excede el tamaño máximo permitido", 413)
    except ValidationError as exc:
        return error(str(exc), 400)

    replay = _replay(tenant_id, order_id, amount, method)
    if replay is not None:
        return replay

    charge_id = new_charge_id()
    if not claim_order_charge(tenant_id, order_id, charge_id):
        # Otra petición creó el cobro entre la lectura y la reclamación.
        replay = _replay(tenant_id, order_id, amount, method)
        return replay or error("El pedido está siendo procesado; reintenta", 409)

    num_ref = str(secrets.randbelow(900000) + 100000)
    metadata = {"chargeId": charge_id, "orderId": order_id, "product": "codi-gateway-woo"}
    try:
        if method == "push":
            pey = create_codi_push(
                amount=float(amount),
                concept=concept,
                num_ref=num_ref,
                phone_number=phone,
                expiration=CHARGE_TTL_SECONDS,
                metadata=metadata,
            )
        else:
            pey = create_codi_qr(
                amount=float(amount),
                concept=concept,
                num_ref=num_ref,
                expiration=CHARGE_TTL_SECONDS,
                metadata=metadata,
            )
    except PeyNotConfigured as exc:
        release_order_claim(tenant_id, order_id, charge_id)
        print(f"[ERROR] Pey no configurado: {exc}")
        return error("Pagos CoDi no configurados en el servidor", 503)
    except PeyUpstreamError as exc:
        release_order_claim(tenant_id, order_id, charge_id)
        print(f"[ERROR] Falló crear el cobro en Pey ({method}): {exc}")
        return error("No se pudo crear el cobro CoDi con Pey", 502)

    try:
        charge = create_charge(
            charge_id=charge_id,
            tenant_id=tenant_id,
            order_id=order_id,
            amount=float(amount),
            concept=concept,
            num_ref=num_ref,
            method=method,
            pey_qr_id=pey.get("peyQrId", ""),
            qr_string=pey.get("qrString", ""),
            pey_push_id=pey.get("peyPushId", ""),
        )
    except Exception as exc:  # noqa: BLE001 - se registra y se responde genérico
        release_order_claim(tenant_id, order_id, charge_id)
        print(f"[ERROR] DynamoDB create_charge: {type(exc).__name__}")
        return error("No se pudo guardar el cobro", 500)

    return ok(_public(charge), 201)
