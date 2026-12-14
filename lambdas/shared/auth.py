"""Autenticación por llave de comercio (Authenticate → Authorize → Validate).

Formato de llave: ``cgwp_live_<43 caracteres base64url>`` (256 bits aleatorios).
Solo se guarda el SHA-256 de la llave; la llave en claro se muestra una vez al emitirla.
Como la llave tiene 256 bits de entropía, el hash no necesita KDF lento ni sal.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from shared.db import get_key_record

KEY_RE = re.compile(r"^cgwp_(live|test)_[A-Za-z0-9_-]{43}$")


class AuthError(Exception):
    """Llave ausente, mal formada, desconocida o revocada."""


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def authenticate(event: dict[str, Any]) -> str:
    """Devuelve el ``tenantId`` del comercio dueño de la llave o lanza AuthError."""
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    header = str(headers.get("authorization", ""))
    if not header.startswith("Bearer "):
        raise AuthError("missing bearer token")
    raw_key = header[len("Bearer ") :].strip()
    if not KEY_RE.match(raw_key):
        raise AuthError("malformed key")
    record = get_key_record(hash_key(raw_key))
    if not record or record.get("revoked"):
        raise AuthError("unknown or revoked key")
    return str(record["tenantId"])
