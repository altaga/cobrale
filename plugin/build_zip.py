"""Empaqueta el plugin WordPress `codi-gateway-woo` en un ZIP listo para instalar.

Uso:
    python plugin/build_zip.py

Genera `plugin/dist/codi-gateway-woo-<version>.zip` con la estructura que espera
WordPress: una carpeta raíz `codi-gateway-woo/` dentro del archivo.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUGIN_DIR = ROOT / "codi-gateway-woo"
DIST_DIR = ROOT / "dist"


def read_version() -> str:
    main = (PLUGIN_DIR / "codi-gateway-woo.php").read_text(encoding="utf-8")
    m = re.search(r"^\s*\*\s*Version:\s*([0-9A-Za-z._-]+)", main, re.MULTILINE)
    if not m:
        raise RuntimeError("No se encontró la cabecera Version en codi-gateway-woo.php")
    return m.group(1)


def build() -> Path:
    version = read_version()
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    out = DIST_DIR / f"codi-gateway-woo-{version}.zip"
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(PLUGIN_DIR.rglob("*")):
            if path.is_dir():
                continue
            if path.name.startswith(".") or path.suffix in {".pyc", ".map"}:
                continue
            arcname = Path("codi-gateway-woo") / path.relative_to(PLUGIN_DIR)
            zf.write(path, arcname.as_posix())
    return out


if __name__ == "__main__":
    zip_path = build()
    print(f"Plugin empaquetado: {zip_path}")
