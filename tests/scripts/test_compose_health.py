"""Health checks give a slow first start time before failures count.

Without `start_period` every failed probe counts toward `retries` from the first second, so a database
that is still initialising on a slow disk is marked unhealthy and `up --wait` fails a new install.
https://docs.docker.com/reference/compose-file/services/#healthcheck
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_FILES = sorted(ROOT.glob("docker-compose*.yml"))
UNITS_S = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
# A first initialisation on a busy or spinning disk spent 48 s syncing to disk (release round, 2026-12-23).
FIRST_START_S = {"postgres": 180}


class ComposeLoader(yaml.SafeLoader):
    """Compose's merge tags (`!override`, `!reset`) read as the plain value they carry."""


def _plain(loader: yaml.SafeLoader, node: yaml.Node) -> object:
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    # The tag hides what `null` or a number would be without it.
    return yaml.safe_load(str(loader.construct_scalar(node)))


for _tag in ("!override", "!reset"):
    ComposeLoader.add_constructor(_tag, _plain)


def seconds(value: str) -> float:
    parts = re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", value)
    assert parts and "".join(n + u for n, u in parts) == value, f"not a duration: {value}"
    return sum(float(n) * UNITS_S[u] for n, u in parts)


def load(path: Path) -> dict[str, Any] | None:
    loader = ComposeLoader(path.read_text(encoding="utf-8"))
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


def health_checks() -> list[tuple[str, str, dict[str, object]]]:
    found = []
    for path in COMPOSE_FILES:
        services = (load(path) or {}).get("services") or {}
        for name, service in services.items():
            check = (service or {}).get("healthcheck")
            if check and not check.get("disable"):
                found.append((path.name, name, check))
    return found


def test_the_compose_files_have_health_checks() -> None:
    assert COMPOSE_FILES
    assert {name for _, name, _ in health_checks()} >= {"postgres", "redis", "backend"}


@pytest.mark.parametrize(("file", "service", "check"), health_checks())
def test_every_health_check_has_a_start_period(
    file: str, service: str, check: dict[str, object]
) -> None:
    period = check.get("start_period")
    assert isinstance(period, str), f"{file} {service}: no start_period"
    assert seconds(period) >= FIRST_START_S.get(service, 10), f"{file} {service}: {period}"
