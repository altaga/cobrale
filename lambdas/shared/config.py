"""Resolución de secretos reales.

- AWS (producción): el valor se lee de Secrets Manager usando ``PEY_SECRET_ID`` /
  ``PEY_WEBHOOK_SECRET_ID`` (los nombres los inyecta el stack de CDK).
- Desarrollo local (Docker): si no hay ID de secreto, se usa la variable de entorno
  ``PEY_API_KEY`` / ``PEY_WEBHOOK_SECRET``. Es una credencial real de Pey, no un valor
  simulado; en AWS esa ruta no se usa porque el stack no define esas variables.

Si no hay ninguna fuente, se lanza ``SecretNotConfigured`` (fail-closed → 503).
"""

from __future__ import annotations

import os
import time

_CACHE_TTL_SECONDS = 300
_cache: dict[str, tuple[float, str]] = {}


class SecretNotConfigured(RuntimeError):
    """No hay valor configurado para el secreto solicitado."""


def _from_secrets_manager(secret_id: str) -> str:
    import boto3

    cached = _cache.get(secret_id)
    now = time.monotonic()
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]
    try:
        resp = boto3.client("secretsmanager").get_secret_value(SecretId=secret_id)
    except Exception as exc:  # noqa: BLE001
        if type(exc).__name__ == "ResourceNotFoundException":
            raise SecretNotConfigured("El secreto de Pey existe pero no tiene valor cargado") from exc
        raise
    value = str(resp.get("SecretString") or "").strip()
    if not value:
        raise SecretNotConfigured("El secreto en Secrets Manager está vacío")
    _cache[secret_id] = (now, value)
    return value


def _resolve(env_name: str, secret_id_env: str) -> str:
    secret_id = os.environ.get(secret_id_env, "").strip()
    if secret_id:
        return _from_secrets_manager(secret_id)
    value = os.environ.get(env_name, "").strip()
    if value:
        return value
    raise SecretNotConfigured(f"Falta {secret_id_env} (AWS) o {env_name} (desarrollo local)")


def pey_api_key() -> str:
    return _resolve("PEY_API_KEY", "PEY_SECRET_ID")


def pey_webhook_secret() -> str:
    return _resolve("PEY_WEBHOOK_SECRET", "PEY_WEBHOOK_SECRET_ID")
