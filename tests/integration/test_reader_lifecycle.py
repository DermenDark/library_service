"""Independent PostgreSQL integration tests for the reader lending workflow."""
import pytest

from app import connection, server, services


def login_reader(record):
    """Create a Flask test client and log in as the reader fixture."""
    server.app.config.update(TESTING=True, SECRET_KEY="integration-test-secret")
    client = server.app.test_client()

    response = client.post(
        "/login",
        data={"login": record["login"], "password": record["password"]},
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/reader")
    return client


def borrow_fixture_book(client, record, days="14"):
    """Borrow the unique book inserted by library_records and return its subscription ID."""
    response = client.post(
        f"/reader/borrow/{record['book_id']}",
        data={"days": days},
    )
    assert response.status_code == 302

    loans = services.my_subscriptions(record["reader_id"])
    assert len(loans) == 1
    assert loans[0]["actual_return_date"] is None
    return loans[0]["subscription_id"]


@pytest.mark.integration
def test_reader_can_login_and_open_profile(library_records):
    # Arrange
    record = library_records
    client = login_reader(record)

    # Act
    response = client.get("/reader")

    # Assert
    assert response.status_code == 200


@pytest.mark.integration
def test_borrowing_book_removes_it_from_available_catalog(library_records):
    # Arrange
    record = library_records
    client = login_reader(record)

    # Act
    borrow_fixture_book(client, record)
    available_books = services.list_available_books("", str(record["genre_id"]))

    # Assert
    assert all(book["book_id"] != record["book_id"] for book in available_books)


@pytest.mark.integration
def test_reader_cannot_borrow_same_single_copy_twice(library_records):
    # Arrange
    record = library_records
    client = login_reader(record)
    borrow_fixture_book(client, record)

    # Act: try to borrow the same book while its only copy is already on loan.
    response = client.post(
        f"/reader/borrow/{record['book_id']}",
        data={"days": "14"},
    )
    loans = services.my_subscriptions(record["reader_id"])

    # Assert
    assert response.status_code == 302
    assert len(loans) == 1


@pytest.mark.integration
def test_reader_can_extend_active_loan(library_records):
    # Arrange
    record = library_records
    client = login_reader(record)
    subscription_id = borrow_fixture_book(client, record)

    # Act
    response = client.post(
        f"/reader/extend/{subscription_id}",
        data={"days": "7"},
    )

    # Assert
    assert response.status_code == 302
    with connection.db_cursor() as cur:
        cur.execute(
            "SELECT extension_days, actual_return_date "
            "FROM subscription WHERE subscription_id = %s",
            (subscription_id,),
        )
        extension_days, actual_return_date = cur.fetchone()

    assert extension_days == 7
    assert actual_return_date is None


@pytest.mark.integration
def test_returning_book_persists_return_date_and_restores_catalog(library_records):
    # Arrange
    record = library_records
    client = login_reader(record)
    subscription_id = borrow_fixture_book(client, record)

    # Act
    response = client.post(f"/reader/return/{subscription_id}")

    # Assert
    assert response.status_code == 302
    with connection.db_cursor() as cur:
        cur.execute(
            "SELECT actual_return_date FROM subscription WHERE subscription_id = %s",
            (subscription_id,),
        )
        actual_return_date = cur.fetchone()[0]

    assert actual_return_date is not None
    available_books = services.list_available_books("", str(record["genre_id"]))
    assert any(book["book_id"] == record["book_id"] for book in available_books)


@pytest.mark.integration
def test_second_return_does_not_change_closed_loan(library_records):
    # Arrange
    record = library_records
    client = login_reader(record)
    subscription_id = borrow_fixture_book(client, record)
    first_response = client.post(f"/reader/return/{subscription_id}")
    assert first_response.status_code == 302

    with connection.db_cursor() as cur:
        cur.execute(
            "SELECT actual_return_date FROM subscription WHERE subscription_id = %s",
            (subscription_id,),
        )
        return_date_before = cur.fetchone()[0]
    assert return_date_before is not None

    # Act: submit the return action one more time.
    second_response = client.post(f"/reader/return/{subscription_id}")

    # Assert
    assert second_response.status_code == 302
    with connection.db_cursor() as cur:
        cur.execute(
            "SELECT actual_return_date FROM subscription WHERE subscription_id = %s",
            (subscription_id,),
        )
        return_date_after = cur.fetchone()[0]
    assert return_date_after == return_date_before
