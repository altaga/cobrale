"""Respuestas JSON para Lambda proxy integration.

Sin CORS: el plugin llama al backend desde PHP en el servidor, nunca desde el
navegador. Por eso no se emiten ``Access-Control-*``.
"""

from __future__ import annotations

import json
from typing import Any

SECURITY_HEADERS = {
    "Content-Type": "application/json",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
}


def _resp(status: int, body: dict[str, Any], extra: dict[str, str] | None = None) -> dict:
    return {
        "statusCode": status,
        "headers": {**SECURITY_HEADERS, **(extra or {})},
        "body": json.dumps(body, default=str),
    }


def ok(body: dict[str, Any], status: int = 200) -> dict:
    return _resp(status, body)


def error(message: str, status: int = 400) -> dict:
    return _resp(status, {"error": message})


def unauthorized() -> dict:
    # Mensaje genérico: no revela si la llave existe, está revocada o mal formada.
    return _resp(401, {"error": "Llave de API inválida o ausente"}, {"WWW-Authenticate": "Bearer"})
