"""GET /charges/{chargeId} — consulta el estado de un cobro CoDi del comercio autenticado.

Autorización por propiedad: un cobro de otro comercio responde 404, igual que uno
inexistente, para no revelar qué identificadores existen.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.auth import AuthError, authenticate
from shared.db import get_charge
from shared.reconcile import reconcile_charge
from shared.response import error, ok, unauthorized


def handler(event, _context):
    try:
        tenant_id = authenticate(event)
    except AuthError:
        return unauthorized()

    charge_id = (event.get("pathParameters") or {}).get("chargeId", "")
    if not charge_id:
        return error("chargeId requerido", 400)

    charge = get_charge(charge_id)
    if not charge or charge.get("tenantId") != tenant_id:
        return error("Cobro no encontrado", 404)

    # Solo tras confirmar la propiedad: si sigue pendiente, se pregunta a Pey.
    charge = reconcile_charge(charge)

    return ok(
        {
            "chargeId": charge["chargeId"],
            "orderId": charge.get("orderId", ""),
            "status": charge["status"],
            "amount": charge.get("amount", 0),
            "currency": "MXN",
            "numRef": charge.get("numRef", ""),
            "method": charge.get("method", "qr"),
            "peyQrId": charge.get("peyQrId", ""),
            "qrString": charge.get("qrString", ""),
            "transactionId": charge.get("transactionId", ""),
            "paidAt": charge.get("paidAt"),
        }
    )
