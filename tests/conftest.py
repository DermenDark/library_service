"""Common fixtures for unit and route tests."""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock
import responses
import pytest

from app import server, services

@pytest.fixture
def http_stub():
    """Перехватывает HTTP-запросы и возвращает тестовые ответы."""
    with responses.RequestsMock(
        assert_all_requests_are_fired=True
    ) as mock_http:
        yield mock_http

@pytest.fixture
def client(monkeypatch):
    """Flask test client. Templates are stubbed because these tests target route logic."""
    server.app.config.update(TESTING=True, SECRET_KEY="test-secret-key")
    monkeypatch.setattr(
        server,
        "render_template",
        lambda template_name, **context: f"rendered:{template_name}",
    )
    monkeypatch.setattr(server, "log_event", lambda *args, **kwargs: None, raising=False)
    with server.app.test_client() as test_client:
        yield test_client


@pytest.fixture
def fake_cursor(monkeypatch):
    cursor = MagicMock()
    cursor.description = []
    cursor.fetchall.return_value = []
    cursor.fetchone.return_value = None
    cursor.rowcount = 1

    monkeypatch.setattr(
        services,
        "db_cursor",
        lambda commit=False: nullcontext(cursor)
    )
    
    monkeypatch.setattr(
        services,
        "log_event",
        lambda *args, **kwargs: None,
        raising=False
    )

    return cursor


def columns(*names):
    """Build the shape of psycopg's cursor.description entries used by services.py."""
    return [SimpleNamespace(name=name) for name in names]


@pytest.fixture
def columns_factory():
    return columns


def set_user_session(client, role="reader", reader_id=21):
    """Set a minimal authenticated session for route tests."""
    with client.session_transaction() as session:
        session["user_id"] = 7
        session["login"] = "test-user"
        session["role"] = role
        session["reader_id"] = reader_id if role == "reader" else None
