"""PostgreSQL fixtures. A separate disposable test database is required."""
import os
from uuid import uuid4

import pytest
from werkzeug.security import generate_password_hash

from app import connection, db


@pytest.fixture(scope="session", autouse=True)
def configure_postgres_test_database():
    """Use TEST_POSTGRES_* variables and initialize schema only in an empty test DB."""
    db_name = os.getenv("TEST_POSTGRES_DB")
    if not db_name:
        pytest.skip("Set TEST_POSTGRES_DB to run PostgreSQL integration tests.")
    # Простая защита от случайного запуска против основной БД.
    if not db_name.lower().endswith("_test"):
        pytest.fail(
            "Refusing to run integration tests: TEST_POSTGRES_DB must be a separate "
            "database whose name ends with '_test' (for example library_test)."
        )

    mapping = {
        "POSTGRES_DB": "TEST_POSTGRES_DB",
        "POSTGRES_USER": "TEST_POSTGRES_USER",
        "POSTGRES_PASSWORD": "TEST_POSTGRES_PASSWORD",
        "POSTGRES_HOST": "TEST_POSTGRES_HOST",
        "POSTGRES_PORT": "TEST_POSTGRES_PORT",
    }
    saved = {key: os.environ.get(key) for key in mapping}
    # Не наследуем POSTGRES_* из .env приложения: если TEST_POSTGRES_* не задан,
    # используем безопасные значения по умолчанию из connection.py.
    for target, source in mapping.items():
        value = os.getenv(source)
        if value is not None:
            os.environ[target] = value
        else:
            os.environ.pop(target, None)

    try:
        with connection.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('public.book')")
                has_schema = cur.fetchone()[0] is not None
        if not has_schema:
            db.init_database()
    except Exception as exc:
        for key, previous in saved.items():
            if previous is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = previous
        pytest.fail(
            "Cannot prepare TEST PostgreSQL database. Verify TEST_POSTGRES_* settings "
            f"and that the database is disposable and reachable. Details: {exc}"
        )

    yield

    for key, previous in saved.items():
        if previous is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = previous


@pytest.fixture
def library_records():
    """Create unique test records and remove only those records after a test."""
    token = uuid4().hex[:10]
    login = f"it_reader_{token}"
    password = "test-password-123"
    with connection.db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO city(city_name) VALUES (%s) RETURNING city_id", (f"IT City {token}",))
        city_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO street(city_id, street_name) VALUES (%s, %s) RETURNING street_id",
            (city_id, f"IT Street {token}"),
        )
        street_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO author(author_name) VALUES (%s) RETURNING author_id",
            (f"IT Author {token}",),
        )
        author_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO publisher(city_id, publisher_name) VALUES (%s, %s) RETURNING publisher_id",
            (city_id, f"IT Publisher {token}"),
        )
        publisher_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO genre(genre_name) VALUES (%s) RETURNING genre_id",
            (f"IT Genre {token}",),
        )
        genre_id = cur.fetchone()[0]
        cur.execute(
            """INSERT INTO book(book_name, publication_year, page_count, price, author_id, publisher_id, genre_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING book_id""",
            (f"IT Book {token}", 2020, 120, "10.00", author_id, publisher_id, genre_id),
        )
        book_id = cur.fetchone()[0]
        cur.execute(
            """INSERT INTO reader(full_name, city_id, street_id, house, phone)
               VALUES (%s, %s, %s, %s, %s) RETURNING reader_id""",
            (f"IT Reader {token}", city_id, street_id, "1", f"+test-{token}"),
        )
        reader_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO app_user(login, password_hash, role, reader_id) VALUES (%s, %s, 'reader', %s)",
            (login, generate_password_hash(password), reader_id),
        )
        cur.execute(
            """INSERT INTO copy(inventory_number, book_id, acquisition_date, condition)
               VALUES (%s, %s, CURRENT_DATE, %s) RETURNING copy_id""",
            (f"IT-INVENTORY-{token}", book_id, "Новый"),
        )
        copy_id = cur.fetchone()[0]

    record = {
        "token": token,
        "login": login,
        "password": password,
        "city_id": city_id,
        "street_id": street_id,
        "author_id": author_id,
        "publisher_id": publisher_id,
        "genre_id": genre_id,
        "book_id": book_id,
        "book_name": f"IT Book {token}",
        "reader_id": reader_id,
        "copy_id": copy_id,
        "inventory_number": f"IT-INVENTORY-{token}",
    }
    try:
        yield record
    finally:
        with connection.db_cursor(commit=True) as cur:
            cur.execute("DELETE FROM app_user WHERE login = %s", (login,))
            cur.execute("DELETE FROM subscription WHERE reader_id = %s OR copy_id = %s", (reader_id, copy_id))
            cur.execute("DELETE FROM copy WHERE copy_id = %s", (copy_id,))
            cur.execute("DELETE FROM book WHERE book_id = %s", (book_id,))
            cur.execute("DELETE FROM reader WHERE reader_id = %s", (reader_id,))
            cur.execute("DELETE FROM publisher WHERE publisher_id = %s", (publisher_id,))
            cur.execute("DELETE FROM author WHERE author_id = %s", (author_id,))
            cur.execute("DELETE FROM genre WHERE genre_id = %s", (genre_id,))
            cur.execute("DELETE FROM street WHERE street_id = %s", (street_id,))
            cur.execute("DELETE FROM city WHERE city_id = %s", (city_id,))
