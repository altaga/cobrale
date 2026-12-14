"""Acceso a DynamoDB para CoDi Gateway para WooCommerce.

Tabla única ``codi-wp-charges`` (PK/SK):

    CHARGE#<chargeId>        META     cobro (tenantId, orderId, status, amount, ...)
    WEBHOOK#<transactionId>  META     evento de Pey ya procesado (idempotencia, TTL 7 días)
    KEY#<sha256(llave)>      META     llave de comercio (tenantId, revoked)
    ORDER#<tenantId>#<orderId> META   reclamación de idempotencia por pedido (TTL 30 días)

Sin TTL en cobros: un cobro pagado debe poder consultarse indefinidamente.

GSI-NumRef (numRef, SK) y GSI-PeyQrId (peyQrId, SK).
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

_table_name = os.environ.get("CHARGES_TABLE", "codi-wp-charges")

ORDER_CLAIM_TTL_SECONDS = 30 * 86400
WEBHOOK_TTL_SECONDS = 7 * 86400


class ChargeStateConflict(Exception):
    """El cobro ya no estaba en el estado esperado (transición rechazada)."""


def _resource():
    # Sin región fija: boto3 toma AWS_REGION (Lambda) o AWS_DEFAULT_REGION y falla explícito si no hay ninguna.
    kwargs: dict = {}
    endpoint = os.environ.get("AWS_ENDPOINT_URL")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
        kwargs["aws_access_key_id"] = os.environ.get("AWS_ACCESS_KEY_ID", "local")
        kwargs["aws_secret_access_key"] = os.environ.get("AWS_SECRET_ACCESS_KEY", "local")
    return boto3.resource("dynamodb", **kwargs)


_ddb = _resource()
_table = _ddb.Table(_table_name)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _plain(item: dict[str, Any]) -> dict[str, Any]:
    return {k: (float(v) if isinstance(v, Decimal) else v) for k, v in item.items()}


def new_charge_id() -> str:
    return str(uuid.uuid4())


# ── Cobros ──────────────────────────────────────────────────────────


def create_charge(
    *,
    charge_id: str,
    tenant_id: str,
    order_id: str,
    amount: float,
    concept: str,
    num_ref: str,
    pey_qr_id: str = "",
    qr_string: str = "",
    method: str = "qr",
    pey_push_id: str = "",
) -> dict[str, Any]:
    item = {
        "PK": f"CHARGE#{charge_id}",
        "SK": "META",
        "chargeId": charge_id,
        "tenantId": tenant_id,
        "orderId": order_id,
        "amount": Decimal(str(amount)),
        "currency": "MXN",
        "concept": concept,
        "numRef": num_ref,
        "method": method,
        "status": "pending",
        "createdAt": _now_iso(),
    }
    # Un cobro por QR lleva peyQrId (índice GSI-PeyQrId); uno por push lleva peyPushId.
    # Los atributos vacíos no se guardan: DynamoDB no admite claves de índice vacías.
    if pey_qr_id:
        item["peyQrId"] = pey_qr_id
        item["qrString"] = qr_string
    if pey_push_id:
        item["peyPushId"] = pey_push_id
    _table.put_item(Item=item, ConditionExpression="attribute_not_exists(PK)")
    return _plain(item)


def get_charge(charge_id: str) -> dict[str, Any] | None:
    resp = _table.get_item(Key={"PK": f"CHARGE#{charge_id}", "SK": "META"})
    item = resp.get("Item")
    return _plain(item) if item else None


def find_charge_by_qr_id(pey_qr_id: str) -> dict[str, Any] | None:
    resp = _table.query(
        IndexName="GSI-PeyQrId",
        KeyConditionExpression=Key("peyQrId").eq(pey_qr_id),
        Limit=1,
    )
    items = resp.get("Items", [])
    return _plain(items[0]) if items else None


def find_charge_by_num_ref(num_ref: str) -> dict[str, Any] | None:
    resp = _table.query(
        IndexName="GSI-NumRef",
        KeyConditionExpression=Key("numRef").eq(num_ref) & Key("SK").eq("META"),
        Limit=1,
    )
    items = resp.get("Items", [])
    return _plain(items[0]) if items else None


def mark_charge_paid(charge_id: str, transaction_id: str, amount: float) -> dict:
    """Transición pending -> paid. Lanza ChargeStateConflict si el cobro no estaba pending."""
    now = _now_iso()
    try:
        _table.update_item(
            Key={"PK": f"CHARGE#{charge_id}", "SK": "META"},
            UpdateExpression="SET #s = :s, transactionId = :tid, paidAt = :pa, paidAmount = :amt",
            ConditionExpression="#s = :pending",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "paid",
                ":pending": "pending",
                ":tid": transaction_id,
                ":pa": now,
                ":amt": Decimal(str(amount)),
            },
        )
    except _table.meta.client.exceptions.ConditionalCheckFailedException as exc:
        raise ChargeStateConflict(charge_id) from exc
    return {"chargeId": charge_id, "status": "paid", "paidAt": now}


def claim_reconcile(charge_id: str, min_interval_seconds: int) -> bool:
    """Reserva un turno de consulta a Pey: como máximo uno por intervalo y solo si sigue pending."""
    now = int(time.time())
    try:
        _table.update_item(
            Key={"PK": f"CHARGE#{charge_id}", "SK": "META"},
            UpdateExpression="SET reconciledAt = :now",
            ConditionExpression="#s = :pending AND (attribute_not_exists(reconciledAt) OR reconciledAt <= :limit)",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":now": now, ":limit": now - min_interval_seconds, ":pending": "pending"},
        )
    except _table.meta.client.exceptions.ConditionalCheckFailedException:
        return False
    return True


# ── Idempotencia por pedido (un cobro vivo por pedido y comercio) ──


def get_order_charge_id(tenant_id: str, order_id: str) -> str | None:
    resp = _table.get_item(Key={"PK": f"ORDER#{tenant_id}#{order_id}", "SK": "META"})
    item = resp.get("Item")
    return str(item["chargeId"]) if item else None


def claim_order_charge(tenant_id: str, order_id: str, charge_id: str) -> bool:
    """Reclama el pedido para ``charge_id``. False si otro cobro ya lo reclamó."""
    try:
        _table.put_item(
            Item={
                "PK": f"ORDER#{tenant_id}#{order_id}",
                "SK": "META",
                "chargeId": charge_id,
                "ttl": int(time.time()) + ORDER_CLAIM_TTL_SECONDS,
            },
            ConditionExpression="attribute_not_exists(PK)",
        )
    except _table.meta.client.exceptions.ConditionalCheckFailedException:
        return False
    return True


def release_order_claim(tenant_id: str, order_id: str, charge_id: str) -> None:
    """Libera la reclamación solo si sigue apuntando a ``charge_id`` (cuando falla la creación)."""
    try:
        _table.delete_item(
            Key={"PK": f"ORDER#{tenant_id}#{order_id}", "SK": "META"},
            ConditionExpression="chargeId = :c",
            ExpressionAttributeValues={":c": charge_id},
        )
    except _table.meta.client.exceptions.ConditionalCheckFailedException:
        pass


# ── Webhooks de Pey ─────────────────────────────────────────────────


def is_webhook_processed(transaction_id: str) -> bool:
    resp = _table.get_item(Key={"PK": f"WEBHOOK#{transaction_id}", "SK": "META"})
    return "Item" in resp


def record_webhook(transaction_id: str, webhook_id: str = "") -> None:
    _table.put_item(
        Item={
            "PK": f"WEBHOOK#{transaction_id}",
            "SK": "META",
            "transactionId": transaction_id,
            "webhookId": webhook_id,
            "processedAt": _now_iso(),
            "ttl": int(time.time()) + WEBHOOK_TTL_SECONDS,
        }
    )


# ── Llaves de comercio ──────────────────────────────────────────────


def get_key_record(key_hash: str) -> dict[str, Any] | None:
    resp = _table.get_item(Key={"PK": f"KEY#{key_hash}", "SK": "META"})
    item = resp.get("Item")
    return _plain(item) if item else None


def put_key_record(key_hash: str, tenant_id: str, label: str) -> None:
    _table.put_item(
        Item={
            "PK": f"KEY#{key_hash}",
            "SK": "META",
            "tenantId": tenant_id,
            "label": label[:80],
            "revoked": False,
            "createdAt": _now_iso(),
        },
        ConditionExpression="attribute_not_exists(PK)",
    )


def revoke_key_record(key_hash: str) -> bool:
    try:
        _table.update_item(
            Key={"PK": f"KEY#{key_hash}", "SK": "META"},
            UpdateExpression="SET revoked = :r, revokedAt = :t",
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeValues={":r": True, ":t": _now_iso()},
        )
    except _table.meta.client.exceptions.ConditionalCheckFailedException:
        return False
    return True

