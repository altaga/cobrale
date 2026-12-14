"""Cliente real de Pey (CoDi) para el bounty WordPress/WooCommerce.

Sin mock: si falta ``PEY_API_KEY`` se lanza ``PeyNotConfigured`` y el handler
responde 503. La verificación de webhooks es fail-closed.
"""

import os
import re
from typing import Any

from shared.config import SecretNotConfigured, pey_api_key

PEY_DEFAULT_BASE = "https://api.pey.mx"
PEY_TIMEOUT_SECONDS = 10
PEY_QUERY_TIMEOUT_SECONDS = 5


class PeyNotConfigured(RuntimeError):
    """Falta configuración real de Pey (p. ej. PEY_API_KEY)."""


class PeyUpstreamError(RuntimeError):
    """Pey respondió con error o con una respuesta fuera de contrato."""


def _api_key() -> str:
    try:
        return pey_api_key()
    except SecretNotConfigured as exc:
        raise PeyNotConfigured(str(exc)) from exc


_QR_ID_RE = re.compile(r"^[A-Za-z0-9]{1,64}$")


def list_qr_transactions(pey_qr_id: str) -> list[dict[str, Any]]:
    """Transacciones de un QR en Pey (solo lectura). Devuelve únicamente id, status y amount:
    la metadata trae la CLABE del pagador y no se propaga."""
    import requests

    if not _QR_ID_RE.match(pey_qr_id or ""):
        raise PeyUpstreamError("Identificador de QR inválido")
    key = _api_key()
    base = os.environ.get("PEY_API_BASE", PEY_DEFAULT_BASE)
    try:
        resp = requests.get(
            f"{base}/transaction/codi/qr/{pey_qr_id}",
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            timeout=PEY_QUERY_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise PeyUpstreamError(f"No se pudo contactar a Pey: {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise PeyUpstreamError(f"Pey respondió HTTP {resp.status_code}")
    try:
        items = resp.json()["items"]
        return [{"id": str(t.get("id", "")), "status": str(t.get("status", "")), "amount": t.get("amount")} for t in items]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise PeyUpstreamError("Respuesta de Pey fuera de contrato") from exc


def create_codi_qr(
    *,
    amount: float,
    concept: str,
    num_ref: str,
    expiration: int = 600,
    metadata: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Crea un QR CoDi real en Pey. ``amount`` son pesos MXN."""
    import requests

    key = _api_key()
    base = os.environ.get("PEY_API_BASE", PEY_DEFAULT_BASE)
    try:
        resp = requests.post(
            f"{base}/codi/qr",
            json={
                "amount": amount,
                "concept": concept,
                "expiration": expiration,
                "numRef": num_ref,
                "metadata": metadata or {},
            },
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=PEY_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise PeyUpstreamError(f"No se pudo contactar a Pey: {type(exc).__name__}") from exc

    if resp.status_code >= 400:
        raise PeyUpstreamError(f"Pey respondió HTTP {resp.status_code}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise PeyUpstreamError("Respuesta de Pey no es JSON") from exc

    pey_qr_id = str(data.get("id") or data.get("codiQrId") or data.get("qrId") or "")
    qr_string = str(
        data.get("qrString")
        or data.get("qr")
        or data.get("payload")
        or data.get("codiString")
        or ""
    )
    if not pey_qr_id or not qr_string:
        raise PeyUpstreamError("Respuesta de Pey fuera de contrato (faltan id o qrString)")
    return {"peyQrId": pey_qr_id, "qrString": qr_string}


def create_codi_push(
    *,
    amount: float,
    concept: str,
    num_ref: str,
    phone_number: str,
    expiration: int = 600,
    metadata: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Pide el pago por notificación push CoDi a un celular (``POST /codi/pn``).

    El celular solo viaja a Pey: no se guarda ni se registra. Devuelve el ``transactionId``
    que Pey asigna (sirve para consultar el estado del pago) y el folio de Banxico.
    """
    import requests

    key = _api_key()
    base = os.environ.get("PEY_API_BASE", PEY_DEFAULT_BASE)
    try:
        resp = requests.post(
            f"{base}/codi/pn",
            json={
                "amount": amount,
                "concept": concept,
                "phoneNumber": phone_number,
                "expiration": expiration,
                "numRef": num_ref,
                "metadata": metadata or {},
            },
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=PEY_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise PeyUpstreamError(f"No se pudo contactar a Pey: {type(exc).__name__}") from exc

    if resp.status_code >= 400:
        raise PeyUpstreamError(f"Pey respondió HTTP {resp.status_code}")
    try:
        data = resp.json()
        push_id = str(data["transactionId"])
    except (ValueError, KeyError, TypeError) as exc:
        raise PeyUpstreamError("Respuesta de Pey fuera de contrato (falta transactionId)") from exc
    if not _QR_ID_RE.match(push_id):
        raise PeyUpstreamError("Respuesta de Pey fuera de contrato (transactionId inválido)")
    return {"peyPushId": push_id, "codiId": str(data.get("codiId", ""))}


def get_transaction(transaction_id: str) -> dict[str, Any]:
    """Una transacción de Pey (solo lectura). Devuelve únicamente id, status, amount y tipo:
    la metadata trae la CLABE del pagador y no se propaga."""
    import requests

    if not _QR_ID_RE.match(transaction_id or ""):
        raise PeyUpstreamError("Identificador de transacción inválido")
    key = _api_key()
    base = os.environ.get("PEY_API_BASE", PEY_DEFAULT_BASE)
    try:
        resp = requests.get(
            f"{base}/transaction/{transaction_id}",
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            timeout=PEY_QUERY_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise PeyUpstreamError(f"No se pudo contactar a Pey: {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise PeyUpstreamError(f"Pey respondió HTTP {resp.status_code}")
    try:
        data = resp.json()
        return {
            "id": str(data["id"]),
            "status": str(data["status"]),
            "amount": data["amount"],
            "payableType": str(data.get("payableType", "")),
        }
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise PeyUpstreamError("Respuesta de Pey fuera de contrato") from exc
