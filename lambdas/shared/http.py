"""Lectura acotada del cuerpo JSON de una petición (límite duro de tamaño)."""

from __future__ import annotations

import base64
import json
from typing import Any

from shared.validation import ValidationError

MAX_BODY_BYTES = 8 * 1024


class PayloadTooLarge(ValueError):
    """El cuerpo supera ``MAX_BODY_BYTES``."""


def read_json_body(event: dict[str, Any]) -> dict[str, Any]:
    raw: Any = event.get("body") or ""
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw)
        except (ValueError, TypeError) as exc:
            raise ValidationError("Cuerpo base64 inválido") from exc
    data = raw if isinstance(raw, bytes) else str(raw).encode("utf-8")
    if len(data) > MAX_BODY_BYTES:
        raise PayloadTooLarge("El cuerpo excede el tamaño máximo permitido")
    if not data:
        return {}
    try:
        body = json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValidationError("Cuerpo JSON inválido") from exc
    if not isinstance(body, dict):
        raise ValidationError("El cuerpo debe ser un objeto JSON")
    return body
