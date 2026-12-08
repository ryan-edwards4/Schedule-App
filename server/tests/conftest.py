import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import engine, get_db
from app.main import app


@pytest.fixture
def client():
    # One connection and one outer transaction for the whole test.
    connection = engine.connect()
    transaction = connection.begin()
    # Route commits only release a SAVEPOINT inside the outer transaction.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    app.dependency_overrides[get_db] = lambda: session
    yield TestClient(app)

    # Undo everything the test did, so every test starts with empty tables.
    app.dependency_overrides.clear()
    session.close()
    transaction.rollback()
    connection.close()
