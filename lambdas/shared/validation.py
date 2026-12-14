"""Validación de entrada en el borde de la API (Validate tras Authenticate/Authorize).

Reglas sin excepciones: montos en MXN con máximo 2 decimales e identificadores acotados.
Cualquier valor fuera de regla se rechaza con 400.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

MAX_AMOUNT_MXN = Decimal("100000")
AMOUNT_TOLERANCE_MXN = Decimal("0.01")
DEFAULT_CONCEPT = "Pago CoDi"
MAX_CONCEPT_LENGTH = 40

_ORDER_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class ValidationError(ValueError):
    """Entrada inválida. El mensaje es seguro para devolver al cliente."""


def parse_amount(raw: Any) -> Decimal:
    """Monto en pesos MXN: numérico, > 0, ≤ 100000, máximo 2 decimales."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str, Decimal)):
        raise ValidationError("'amount' debe ser numérico (pesos MXN)")
    try:
        value = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValidationError("'amount' debe ser numérico (pesos MXN)") from exc
    if not value.is_finite() or value <= 0:
        raise ValidationError("'amount' debe ser mayor a 0")
    if value > MAX_AMOUNT_MXN:
        raise ValidationError("'amount' excede el máximo permitido de 100000 MXN")
    if value.as_tuple().exponent < -2:
        raise ValidationError("'amount' admite como máximo 2 decimales")
    return value.quantize(Decimal("0.01"))


def validate_order_id(raw: Any, *, required: bool) -> str:
    text = "" if raw is None else str(raw).strip()
    if not text:
        if required:
            raise ValidationError("'orderId' es obligatorio")
        return ""
    if not _ORDER_ID_RE.match(text):
        raise ValidationError("'orderId' inválido: 1-64 caracteres (letras, números, . _ -)")
    return text


def clean_concept(raw: Any, default: str = DEFAULT_CONCEPT) -> str:
    text = str(raw or "").strip()[:MAX_CONCEPT_LENGTH]
    return text or default


def amounts_match(paid: Decimal, expected: Decimal) -> bool:
    """El pago debe cubrir exactamente el monto del cobro (tolerancia de 1 centavo)."""
    return abs(paid - expected) <= AMOUNT_TOLERANCE_MXN
