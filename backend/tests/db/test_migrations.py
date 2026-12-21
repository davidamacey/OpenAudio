"""Migration tests (claude-setup templates/alembic/test_migrations.py, adapted to PostgreSQL + vchord).

What each test proves that no other does:
* an EMPTY database upgrades to head;
* downgrade to base then upgrade again (the round trip);
* exactly one head;
* the models match the migrations (`alembic check`);
* revisions import no application code;
* explicit constraint names are wrapped in `op.f()`.
The baseline needs PostgreSQL with the vchord extension, so there is no SQLite fallback.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

from tests.db.conftest import ALEMBIC_INI, alembic_config

pytestmark = pytest.mark.db

ALLOWED_IMPORT_ROOTS = {"alembic", "sqlalchemy", *sys.stdlib_module_names}
NAMED_OPS = {
    "create_check_constraint",
    "create_unique_constraint",
    "create_foreign_key",
    "create_primary_key",
    "create_index",
}
NAMED_SA = {
    "CheckConstraint",
    "UniqueConstraint",
    "ForeignKeyConstraint",
    "PrimaryKeyConstraint",
    "Index",
}


@pytest.fixture
def cfg(database_url: str) -> Config:
    return alembic_config(database_url)


def revision_files(cfg: Config) -> list[Path]:
    versions = Path(ScriptDirectory.from_config(cfg).versions)
    return sorted(p for p in versions.glob("*.py") if p.name != "__init__.py")


def tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_upgrade_empty_to_head(cfg: Config, database_url: str) -> None:
    command.downgrade(cfg, "base")
    assert tables(database_url) <= {"alembic_version"}
    command.upgrade(cfg, "head")
    assert {"recordings", "annotations", "speakers", "jobs"} <= tables(database_url)


def test_downgrade_to_base_then_upgrade_again(cfg: Config, database_url: str) -> None:
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert "recordings" not in tables(database_url)
    command.upgrade(cfg, "head")
    assert "recordings" in tables(database_url)


def test_there_is_exactly_one_head() -> None:
    heads = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_heads()
    assert len(heads) == 1, f"merge or rebase the revisions: heads are {heads}"


def test_models_match_migrations(cfg: Config) -> None:
    command.upgrade(cfg, "head")
    command.check(cfg)  # raises when autogenerate would produce a change
    assert ScriptDirectory.from_config(cfg).get_current_head() == "0001_baseline"


def test_revisions_import_no_application_code(cfg: Config) -> None:
    offenders = []
    for path in revision_files(cfg):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            roots = []
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = [node.module.split(".")[0]]
            offenders += [
                f"{path.name}: imports {r}" for r in roots if r not in ALLOWED_IMPORT_ROOTS
            ]
    assert not offenders, offenders


def test_explicit_names_use_op_f(cfg: Config) -> None:
    offenders = []
    for path in revision_files(cfg):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            attr = func.attr if isinstance(func, ast.Attribute) else ""
            if attr in NAMED_OPS and node.args and isinstance(node.args[0], ast.Constant):
                offenders.append(f"{path.name}:{node.lineno}: {attr} name is a bare string")
            if attr in NAMED_SA:
                offenders += [
                    f"{path.name}:{node.lineno}: {attr}(name=...) is a bare string"
                    for kw in node.keywords
                    if kw.arg == "name" and isinstance(kw.value, ast.Constant)
                ]
    assert not offenders, offenders
