"""Pick the database the test suite may destroy."""

from collections.abc import Mapping


def test_database_name(env: Mapping[str, str]) -> str:
    """Return the test database name, ignoring the application's POSTGRES_DB."""
    name = env.get("TEST_POSTGRES_DB", "openaudio_test")
    if not name.endswith("_test"):
        raise RuntimeError(f"TEST_POSTGRES_DB must end in _test, got {name!r}")
    return name


# Not a test, despite its name.
test_database_name.__test__ = False  # type: ignore[attr-defined]
