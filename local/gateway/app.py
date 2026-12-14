"""Local HTTP gateway that invokes the same Lambda handlers as AWS.

  uvicorn app:app --host 0.0.0.0 --port 8080
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, Request, Response

# En Docker las Lambdas se montan en LAMBDAS_DIR; fuera de él están junto a esta carpeta.
LAMBDAS = Path(os.environ.get("LAMBDAS_DIR") or Path(__file__).resolve().parents[2] / "lambdas")
ROUTES = [
    ("GET", "/whoami", "whoami"),
    ("POST", "/charges", "create_charge"),
    ("GET", "/charges/{chargeId}", "get_status"),
    ("POST", "/webhook/pey", "webhook_pey"),
]

sys.path.insert(0, str(LAMBDAS))

app = FastAPI(title="CoDi Gateway local (WooCommerce)")
# Sin CORS: igual que en AWS, el único cliente es un servidor (no un navegador).


def _match(method: str, path: str) -> tuple[str, dict[str, str]] | None:
    for m, pattern, module_dir in ROUTES:
        if m != method:
            continue
        p_parts = pattern.strip("/").split("/")
        a_parts = path.strip("/").split("/")
        if len(p_parts) != len(a_parts):
            continue
        params: dict[str, str] = {}
        ok = True
        for pp, ap in zip(p_parts, a_parts):
            if pp.startswith("{") and pp.endswith("}"):
                params[pp[1:-1]] = ap
            elif pp != ap:
                ok = False
                break
        if ok:
            return module_dir, params
    return None


_CACHE: dict[str, Callable] = {}


def _handler_for(module_dir: str) -> Callable:
    """Importa `<función>.handler` igual que Lambda y lo guarda para las siguientes peticiones."""
    if module_dir not in _CACHE:
        _CACHE[module_dir] = importlib.import_module(f"{module_dir}.handler").handler
    return _CACHE[module_dir]


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True}


@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def proxy(full_path: str, request: Request) -> Response:
    path = "/" + full_path
    matched = _match(request.method, path)
    if not matched:
        return Response(
            content=json.dumps({"error": f"No route {request.method} {path}"}),
            status_code=404,
            media_type="application/json",
        )

    module_dir, path_params = matched
    fn = _handler_for(module_dir)

    body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}
    event = {
        "resource": path,
        "path": path,
        "httpMethod": request.method,
        "headers": headers,
        "queryStringParameters": dict(request.query_params) or None,
        "pathParameters": path_params or None,
        "body": body.decode("utf-8") if body else None,
        "isBase64Encoded": False,
    }
    result = fn(event, None)
    status = int(result.get("statusCode", 200))
    out_headers = result.get("headers") or {"Content-Type": "application/json"}
    return Response(
        content=result.get("body") or "",
        status_code=status,
        headers=out_headers,
        media_type=out_headers.get("Content-Type", "application/json"),
    )
