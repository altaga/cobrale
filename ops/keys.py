"""Operación de llaves de comercio (se corre con las credenciales del despliegue).

No es un endpoint HTTP: emitir llaves requiere acceso a la cuenta AWS del comercio,
así que no hay superficie de red para emitirlas.

Ejemplos (con CHARGES_TABLE apuntando a la tabla del stack):

    python keys.py issue --label "Tienda principal"
    python keys.py revoke --key cgwp_live_...

La llave se imprime una sola vez. Solo se guarda su SHA-256.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambdas"))

from shared.auth import KEY_RE, hash_key  # noqa: E402
from shared.db import put_key_record, revoke_key_record  # noqa: E402


def issue(label: str, tenant_id: str | None) -> None:
    raw = "cgwp_live_" + secrets.token_urlsafe(32)
    if not KEY_RE.match(raw):  # pragma: no cover - invariante del generador
        raise SystemExit("formato de llave inesperado")
    tenant = tenant_id or str(uuid.uuid4())
    put_key_record(hash_key(raw), tenant, label)
    print(f"tenantId: {tenant}")
    print(f"llave (guárdala ahora; no se volverá a mostrar): {raw}")


def revoke(raw: str) -> None:
    if not KEY_RE.match(raw):
        raise SystemExit("formato de llave inválido")
    if revoke_key_record(hash_key(raw)):
        print("llave revocada")
    else:
        raise SystemExit("la llave no existe")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_issue = sub.add_parser("issue", help="emite una llave nueva")
    p_issue.add_argument("--label", required=True)
    p_issue.add_argument("--tenant", default=None, help="tenantId existente (opcional)")
    p_revoke = sub.add_parser("revoke", help="revoca una llave")
    p_revoke.add_argument("--key", required=True)
    args = parser.parse_args()
    if args.cmd == "issue":
        issue(args.label, args.tenant)
    else:
        revoke(args.key)


if __name__ == "__main__":
    main()
