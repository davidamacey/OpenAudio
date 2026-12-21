"""Write the OpenAPI contract to backend/openapi.json (the frontend generates its types from it).

Usage: `python -m app.cli.export_openapi [--check]` from `backend/`. No database or Redis is touched.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from app.api.app import create_app
from app.core.config import Settings

CONTRACT = Path(__file__).resolve().parents[2] / "openapi.json"


def build_contract() -> dict[str, Any]:
    # Defaults only, no environment: the contract must not depend on who builds it, and building
    # the schema opens no connection.
    return create_app(Settings.model_construct()).openapi()


def render(contract: dict[str, Any]) -> str:
    return json.dumps(contract, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the file is stale")
    args = parser.parse_args(argv)
    text = render(build_contract())
    if args.check:
        if not CONTRACT.is_file() or CONTRACT.read_text(encoding="utf-8") != text:
            sys.stderr.write(f"{CONTRACT} is stale: run python -m app.cli.export_openapi\n")
            return 1
        return 0
    CONTRACT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
