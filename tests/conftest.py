# tests/conftest.py
# Shared pytest fixtures. pytest finds this file automatically and any test can
# ask for a fixture just by naming it as a function argument.

import pytest

import database
from tools import SamanthaaTools


@pytest.fixture
def db_file(tmp_path):
    """A fresh database in a temporary folder, loaded from the real CSV files.

    tmp_path is a built-in pytest fixture: a new empty folder for every test,
    so tests never touch samanthaa.db and never affect each other.
    """
    path = tmp_path / "test.db"
    database.setup_database(path)
    return path


@pytest.fixture
def tools(db_file):
    """A toolbox connected to the temporary test database."""
    return SamanthaaTools(db_file)
