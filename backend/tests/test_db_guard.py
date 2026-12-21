"""The suite drops every table when it ends, so it must never get a real database."""

import pytest

from tests.db_guard import test_database_name as database_name


def test_ignores_the_live_database_variable():
    assert database_name({"POSTGRES_DB": "openaudio"}) == "openaudio_test"


def test_accepts_an_explicit_test_database():
    assert database_name({"TEST_POSTGRES_DB": "ci_test"}) == "ci_test"


def test_refuses_a_name_not_marked_as_test():
    with pytest.raises(RuntimeError, match="_test"):
        database_name({"TEST_POSTGRES_DB": "openaudio"})
