"""Route tests for Flask app. Database/service functions are replaced with mocks."""
from unittest.mock import patch

import pytest
from psycopg import errors

from app import server
from tests.conftest import set_user_session


def test_catalog_page_is_available_without_login(client, monkeypatch):
    monkeypatch.setattr(server, "list_genres", lambda: [(1, "Роман")])
    monkeypatch.setattr(server, "list_available_books", lambda search, genre: [])

    response = client.get("/")

    assert response.status_code == 200
    assert b"rendered:index.html" in response.data


def test_catalog_passes_search_and_genre_to_service(client, monkeypatch):
    monkeypatch.setattr(server, "list_genres", lambda: [])
    with patch.object(server, "list_available_books", return_value=[]) as list_books:
        response = client.get("/?q=dune&genre=2")
    assert response.status_code == 200
    list_books.assert_called_once_with("dune", "2")


def test_login_get_displays_form(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert b"rendered:login.html" in response.data


def test_login_failure_keeps_user_unauthenticated(client, monkeypatch):
    monkeypatch.setattr(server, "authenticate", lambda login, password, *args: None)

    response = client.post("/login", data={"login": "wrong", "password": "wrong"})

    assert response.status_code == 200
    with client.session_transaction() as session:
        assert "user_id" not in session


@pytest.mark.parametrize("role,expected_path,reader_id", [
    ("reader", "/reader", 17),
    ("admin", "/admin", None),
])
def test_successful_login_redirects_by_role(client, monkeypatch, role, expected_path, reader_id):
    user = {"user_id": 1, "login": "test-user", "role": role, "reader_id": reader_id}
    monkeypatch.setattr(server, "authenticate", lambda login, password, *args: user)

    response = client.post("/login", data={"login": "test-user", "password": "secret"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith(expected_path)
    with client.session_transaction() as session:
        assert session["user_id"] == 1
        assert session["role"] == role


def test_logout_clears_session_and_redirects_to_catalog(client):
    set_user_session(client)

    response = client.get("/logout")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
    with client.session_transaction() as session:
        assert "user_id" not in session
        assert "role" not in session


@pytest.mark.parametrize("path,method", [
    ("/book/1", "get"),
    ("/reader", "get"),
    ("/reader/subscriptions", "get"),
    ("/reader/borrow/1", "post"),
    ("/reader/return/1", "post"),
    ("/reader/extend/1", "post"),
    ("/admin", "get"),
    ("/admin/book/add", "get"),
    ("/admin/copy/add", "get"),
    ("/admin/reader/add", "get"),
    ("/admin/streets", "get"),
])
def test_protected_routes_redirect_anonymous_user_to_login(client, path, method):
    response = getattr(client, method)(path)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


@pytest.mark.parametrize("role,path", [("reader", "/admin"), ("admin", "/reader")])
def test_role_cannot_open_other_roles_panel(client, role, path):
    set_user_session(client, role=role)

    response = client.get(path)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_book_detail_redirects_when_service_does_not_find_book(client, monkeypatch):
    set_user_session(client)
    monkeypatch.setattr(server, "get_book", lambda book_id: None)

    response = client.get("/book/999")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_book_detail_renders_existing_book(client, monkeypatch):
    set_user_session(client)
    monkeypatch.setattr(server, "get_book", lambda book_id: {"book_id": book_id, "book_name": "Dune"})

    response = client.get("/book/2")

    assert response.status_code == 200
    assert b"rendered:book_detail.html" in response.data


def test_reader_panel_renders_profile(client, monkeypatch):
    set_user_session(client)
    monkeypatch.setattr(server, "get_reader", lambda reader_id: {"reader_id": reader_id, "full_name": "Test Reader"})

    response = client.get("/reader")

    assert response.status_code == 200
    assert b"rendered:reader.html" in response.data


def test_reader_subscriptions_page_renders_data(client, monkeypatch):
    set_user_session(client)
    monkeypatch.setattr(server, "my_subscriptions", lambda reader_id: [])

    response = client.get("/reader/subscriptions")

    assert response.status_code == 200
    assert b"rendered:subscriptions.html" in response.data


def test_borrow_route_reports_success_and_uses_form_days(client, monkeypatch):
    set_user_session(client, reader_id=17)
    with patch.object(server, "borrow_book", return_value=(True, "Книга выдана.")) as borrow:
        response = client.post("/reader/borrow/6", data={"days": "21"})

    assert response.status_code == 302
    borrow.assert_called_once_with(17, 6, "21", 7)


def test_borrow_route_catches_invalid_days(client, monkeypatch):
    set_user_session(client, reader_id=17)
    monkeypatch.setattr(server, "borrow_book", lambda *args: (_ for _ in ()).throw(ValueError("bad days")))

    response = client.post("/reader/borrow/6", data={"days": "abc"})

    assert response.status_code == 302


def test_borrow_route_catches_database_check_violation(client, monkeypatch):
    set_user_session(client, reader_id=17)
    def raise_check_violation(*args):
        raise errors.CheckViolation("invalid row")
    monkeypatch.setattr(server, "borrow_book", raise_check_violation)

    response = client.post("/reader/borrow/6", data={"days": "14"})
    assert response.status_code == 302


@pytest.mark.parametrize("changed", [True, False])
def test_return_route_handles_success_and_already_returned(client, monkeypatch, changed):
    set_user_session(client, reader_id=17)
    monkeypatch.setattr(server, "return_book", lambda reader_id, sub_id, *args: changed)

    response = client.post("/reader/return/30")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/reader/subscriptions")


@pytest.mark.parametrize("changed", [True, False])
def test_extend_route_handles_success_and_closed_loan(client, monkeypatch, changed):
    set_user_session(client, reader_id=17)
    monkeypatch.setattr(server, "extend_subscription", lambda reader_id, sub_id, days, *args: changed)

    response = client.post("/reader/extend/30", data={"days": "7"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/reader/subscriptions")


def test_extend_route_catches_non_numeric_days(client, monkeypatch):
    set_user_session(client, reader_id=17)
    monkeypatch.setattr(server, "extend_subscription", lambda *args: (_ for _ in ()).throw(ValueError("bad days")))

    response = client.post("/reader/extend/30", data={"days": "abc"})
    assert response.status_code == 302


def test_admin_panel_renders_book_and_reader_lists(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "admin_books", lambda: [])
    monkeypatch.setattr(server, "admin_readers", lambda: [])

    response = client.get("/admin")

    assert response.status_code == 200
    assert b"rendered:admin.html" in response.data


def test_add_book_get_loads_reference_data(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "admin_reference_data", lambda: ([], [], [], []))

    response = client.get("/admin/book/add")

    assert response.status_code == 200
    assert b"rendered:admin_book_add.html" in response.data


def test_add_book_post_redirects_after_success(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "admin_add_book", lambda *args: 1)

    response = client.post("/admin/book/add", data={"book_name": "Dune"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")


def test_add_book_post_handles_service_error(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "admin_add_book", lambda *args: (_ for _ in ()).throw(ValueError("bad book")))
    # После ошибки route повторно читает справочники для отображения формы.
    # Их тоже заменяем, чтобы юнит-тест не обращался к настоящей PostgreSQL.
    monkeypatch.setattr(server, "admin_reference_data", lambda: ([], [], [], []))

    response = client.post("/admin/book/add", data={"book_name": ""})

    assert response.status_code == 200
    assert b"rendered:admin_book_add.html" in response.data


def test_add_copy_get_and_post(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "admin_reference_data", lambda: ([], [], [], [(1, "Dune")]))
    assert client.get("/admin/copy/add").status_code == 200
    monkeypatch.setattr(server, "admin_add_copy", lambda *args: 10)
    response = client.post("/admin/copy/add", data={"inventory_number": "INV-10"})
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")

def test_add_reader_get_uses_city_and_street_reference_data(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "list_cities", lambda: [(1, "Минск")])
    with patch.object(server, "list_streets", return_value=[(10, "Ленина")]) as list_streets:
        response = client.get("/admin/reader/add?city=1")
    assert response.status_code == 200
    list_streets.assert_called_once_with(1)


def test_add_reader_post_redirects_after_success(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "admin_create_reader", lambda *args: 11)

    response = client.post("/admin/reader/add", data={"login": "new-reader"})

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")


def test_add_reader_post_shows_message_for_duplicate_login_or_phone(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "list_cities", lambda: [(1, "Минск")])
    monkeypatch.setattr(server, "list_streets", lambda city_id: [])
    def duplicate(*args):
        raise errors.UniqueViolation("duplicate")
    monkeypatch.setattr(server, "admin_create_reader", duplicate)

    response = client.post("/admin/reader/add", data={"login": "taken"})

    assert response.status_code == 200
    assert b"rendered:admin_reader_add.html" in response.data


def test_streets_api_returns_city_streets(client, monkeypatch):
    set_user_session(client, role="admin")
    monkeypatch.setattr(server, "list_streets", lambda city_id: [(3, "Ленина"), (4, "Мира")])

    response = client.get("/admin/streets?city_id=2")

    assert response.status_code == 200
    assert response.get_json() == {"streets": [{"id": 3, "name": "Ленина"}, {"id": 4, "name": "Мира"}]}


def test_streets_api_without_city_returns_empty_list(client, monkeypatch):
    set_user_session(client, role="admin")
    with patch.object(server, "list_streets") as list_streets:
        response = client.get("/admin/streets")
    assert response.status_code == 200
    assert response.get_json() == {"streets": []}
    list_streets.assert_not_called()
