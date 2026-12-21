"""The checked-in OpenAPI contract matches the code (the frontend generates its types from it)."""

from __future__ import annotations

from app.cli import export_openapi


def test_openapi_json_is_current() -> None:
    expected = export_openapi.render(export_openapi.build_contract())
    on_disk = export_openapi.CONTRACT.read_text(encoding="utf-8")
    assert on_disk == expected, (
        "backend/openapi.json is stale: run python -m app.cli.export_openapi"
    )


def test_every_route_declares_a_response_and_the_error_shape() -> None:
    contract = export_openapi.build_contract()
    for path, methods in contract["paths"].items():
        for method, op in methods.items():
            assert op.get("responses"), f"{method.upper()} {path} has no responses"
            assert "404" in op["responses"], f"{method.upper()} {path} does not document errors"


def test_only_public_ids_leave_the_api() -> None:
    schemas = export_openapi.build_contract()["components"]["schemas"]
    for name, schema in schemas.items():
        for field, spec in schema.get("properties", {}).items():
            if field == "id" or field.endswith("_id"):
                types = {spec.get("type"), *(s.get("type") for s in spec.get("anyOf", []))}
                assert "integer" not in types, f"{name}.{field} exposes an integer key"
