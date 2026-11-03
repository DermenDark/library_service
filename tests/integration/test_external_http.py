import pytest
import requests
import responses

from app.external_http import (
    EXTERNAL_BOOKS_URL,
    get_external_books,
)


def test_external_http_returns_stubbed_books(http_stub):
    """Проверяет получение книг через подменённый HTTP-ответ."""
    expected_books = [
        {"id": 1, "title": "Dune"},
        {"id": 2, "title": "1984"},
    ]

    http_stub.add(
        responses.GET,
        EXTERNAL_BOOKS_URL,
        json={"books": expected_books},
        status=200,
    )

    result = get_external_books()

    assert result == expected_books
    assert len(http_stub.calls) == 1
    assert http_stub.calls[0].request.method == "GET"
    assert http_stub.calls[0].request.url == EXTERNAL_BOOKS_URL


def test_external_http_handles_server_error(http_stub):
    """Проверяет обработку HTTP-ошибки внешнего сервиса."""
    http_stub.add(
        responses.GET,
        EXTERNAL_BOOKS_URL,
        json={"error": "Service unavailable"},
        status=503,
    )

    with pytest.raises(requests.HTTPError):
        get_external_books()

    assert len(http_stub.calls) == 1