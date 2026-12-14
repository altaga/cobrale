"""GET /whoami — verifica la llave de comercio y el estado de la configuración.

Lo usa el plugin al guardar los ajustes. No devuelve ningún secreto: solo indica si
la llave de Pey está disponible en el servidor (``peyConfigured``).
"""

import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.auth import AuthError, authenticate
from shared.config import SecretNotConfigured, pey_api_key, pey_webhook_secret
from shared.response import ok, unauthorized

logger = logging.getLogger(__name__)
VERSION = "1.3.0"


def _configured(getter) -> bool:
    try:
        getter()
    except SecretNotConfigured:
        return False
    except Exception as exc:  # noqa: BLE001 - p. ej. AccessDenied de Secrets Manager
        logger.error("No se pudo leer un secreto: %s", type(exc).__name__)
        return False
    return True


def handler(event, _context):
    try:
        tenant_id = authenticate(event)
    except AuthError:
        return unauthorized()

    return ok(
        {
            "ok": True,
            "tenantId": tenant_id,
            "peyConfigured": _configured(pey_api_key),
            "webhookConfigured": _configured(pey_webhook_secret),
            "version": VERSION,
        }
    )
