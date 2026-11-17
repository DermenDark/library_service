"""Selenium setup: isolated PostgreSQL database, local Flask server and screenshots."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from werkzeug.security import generate_password_hash

from app import db
from app.connection import db_cursor


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCREENSHOT_DIR = PROJECT_ROOT / "artifacts" / "ui_screenshots"


def _test_db_settings():
    """Return test DB settings and enforce a visibly disposable database name."""
    settings = {
        "db": os.getenv("TEST_POSTGRES_DB", "library_ui_test"),
        "user": os.getenv("TEST_POSTGRES_USER", "library"),
        "password": os.getenv("TEST_POSTGRES_PASSWORD", "12345"),
        "host": os.getenv("TEST_POSTGRES_HOST", "127.0.0.1"),
        "port": os.getenv("TEST_POSTGRES_PORT", os.getenv("POSTGRES_HOST_PORT", "5433")),
        "admin_db": os.getenv("TEST_POSTGRES_ADMIN_DB", "postgres"),
    }
    if not settings["db"].lower().endswith("_test"):
        pytest.fail(
            "UI tests are blocked: TEST_POSTGRES_DB must end with '_test' "
            "(for example library_ui_test)."
        )
    return settings


@pytest.fixture(scope="session", autouse=True)
def ui_test_database():
    """Create the dedicated DB if needed, initialize schema and redirect app DB settings."""
    settings = _test_db_settings()
    admin_connection = None
    try:
        admin_connection = psycopg.connect(
            dbname=settings["admin_db"],
            user=settings["user"],
            password=settings["password"],
            host=settings["host"],
            port=settings["port"],
            autocommit=True,
        )
        with admin_connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (settings["db"],))
            exists = cursor.fetchone() is not None
            if not exists:
                cursor.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier(settings["db"]), sql.Identifier(settings["user"])
                ))
    except Exception as exc:
        pytest.fail(
            "Cannot create/access the UI test database. Start the PostgreSQL service and "
            "verify TEST_POSTGRES_* settings. The database user must be allowed to CREATE DATABASE. "
            f"Details: {exc}"
        )
    finally:
        if admin_connection is not None:
            admin_connection.close()

    mapping = {
        "POSTGRES_DB": settings["db"],
        "POSTGRES_USER": settings["user"],
        "POSTGRES_PASSWORD": settings["password"],
        "POSTGRES_HOST": settings["host"],
        "POSTGRES_PORT": str(settings["port"]),
    }
    previous = {key: os.environ.get(key) for key in mapping}
    os.environ.update(mapping)

    try:
        with db_cursor() as cursor:
            cursor.execute("SELECT to_regclass('public.app_user')")
            schema_exists = cursor.fetchone()[0] is not None
        if not schema_exists:
            db.init_database()
        db.seed_database()
    except Exception as exc:
        pytest.fail(f"Cannot initialize UI test database '{settings['db']}': {exc}")

    yield settings

    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


@pytest.fixture(scope="session")
def base_url(ui_test_database):
    """Start a dedicated Flask process unless UI_BASE_URL points to an external server."""
    external_url = os.getenv("UI_BASE_URL")
    if external_url:
        yield external_url.rstrip("/")
        return

    port = int(os.getenv("UI_PORT", "5001"))
    url = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment.update({
        "POSTGRES_DB": ui_test_database["db"],
        "POSTGRES_USER": ui_test_database["user"],
        "POSTGRES_PASSWORD": ui_test_database["password"],
        "POSTGRES_HOST": ui_test_database["host"],
        "POSTGRES_PORT": str(ui_test_database["port"]),
        "PORT": str(port),
        "SECRET_KEY": "selenium-test-secret-key",
        "PYTHONPATH": str(PROJECT_ROOT),
    })

    log_path = PROJECT_ROOT / "artifacts" / "ui_server.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "app.server"],
        cwd=PROJECT_ROOT,
        env=environment,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                log_file.flush()
                pytest.fail(f"Flask test server exited early. See {log_path}")
            try:
                with urlopen(url, timeout=0.5) as response:
                    if response.status < 500:
                        break
            except (URLError, TimeoutError, OSError):
                continue
        else:
            process.terminate()
            pytest.fail(f"Flask test server did not start at {url}. See {log_path}")

        yield url
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        log_file.close()


@pytest.fixture
def driver(base_url):
    """Start headless Chrome; Selenium Manager resolves the matching driver."""
    options = ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1000")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    binary = os.getenv("CHROME_BINARY")
    if binary:
        options.binary_location = binary

    driver_path = os.getenv("CHROMEDRIVER")
    service = ChromeService(executable_path=driver_path) if driver_path else ChromeService()
    browser = webdriver.Chrome(service=service, options=options)
    browser.set_page_load_timeout(20)
    browser.implicitly_wait(0)
    yield browser
    browser.quit()


@pytest.fixture
def ui_records():
    """Create one unique reader, admin account and book graph for the current test."""
    token = uuid4().hex[:10]
    prefix = f"UI {token}"
    reader_login = f"ui_reader_{token}"
    admin_login = f"ui_admin_{token}"
    password = "selenium-password-123"
    with db_cursor(commit=True) as cursor:
        cursor.execute("INSERT INTO city(city_name) VALUES (%s) RETURNING city_id", (f"{prefix} City",))
        city_id = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO street(city_id, street_name) VALUES (%s, %s) RETURNING street_id",
            (city_id, f"{prefix} Street"),
        )
        street_id = cursor.fetchone()[0]
        cursor.execute("INSERT INTO author(author_name) VALUES (%s) RETURNING author_id", (f"{prefix} Author",))
        author_id = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO publisher(city_id, publisher_name) VALUES (%s, %s) RETURNING publisher_id",
            (city_id, f"{prefix} Publisher"),
        )
        publisher_id = cursor.fetchone()[0]
        cursor.execute("INSERT INTO genre(genre_name) VALUES (%s) RETURNING genre_id", (f"{prefix} Genre",))
        genre_id = cursor.fetchone()[0]
        cursor.execute(
            """INSERT INTO book(book_name, publication_year, page_count, price, author_id, publisher_id, genre_id)
               VALUES (%s, 2022, 180, 12.50, %s, %s, %s) RETURNING book_id""",
            (f"{prefix} Catalog Book", author_id, publisher_id, genre_id),
        )
        book_id = cursor.fetchone()[0]
        cursor.execute(
            """INSERT INTO copy(inventory_number, book_id, acquisition_date, condition)
               VALUES (%s, %s, CURRENT_DATE, %s) RETURNING copy_id""",
            (f"UI-COPY-{token}", book_id, "Отличное"),
        )
        copy_id = cursor.fetchone()[0]
        cursor.execute(
            """INSERT INTO reader(full_name, city_id, street_id, house, phone)
               VALUES (%s, %s, %s, '1', %s) RETURNING reader_id""",
            (f"{prefix} Reader", city_id, street_id, f"+ui-{token}"),
        )
        reader_id = cursor.fetchone()[0]
        password_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO app_user(login, password_hash, role, reader_id) VALUES (%s, %s, 'reader', %s)",
            (reader_login, password_hash, reader_id),
        )
        cursor.execute(
            "INSERT INTO app_user(login, password_hash, role, reader_id) VALUES (%s, %s, 'admin', NULL)",
            (admin_login, password_hash),
        )

    record = {
        "token": token,
        "prefix": prefix,
        "reader_login": reader_login,
        "admin_login": admin_login,
        "password": password,
        "reader_name": f"{prefix} Reader",
        "book_title": f"{prefix} Catalog Book",
        "city_id": city_id,
        "street_id": street_id,
        "author_id": author_id,
        "publisher_id": publisher_id,
        "genre_id": genre_id,
        "book_id": book_id,
        "copy_id": copy_id,
        "reader_id": reader_id,
    }
    try:
        yield record
    finally:
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                """DELETE FROM audit_log
                   WHERE user_id IN (SELECT user_id FROM app_user WHERE login IN (%s, %s))
                      OR (entity_type = 'book' AND entity_id IN
                          (SELECT book_id FROM book WHERE book_name LIKE %s))""",
                (reader_login, admin_login, f"{prefix}%"),
            )
            cursor.execute(
                """DELETE FROM subscription
                   WHERE reader_id = %s OR copy_id IN
                     (SELECT copy_id FROM copy WHERE book_id IN
                       (SELECT book_id FROM book WHERE book_name LIKE %s))""",
                (reader_id, f"{prefix}%"),
            )
            cursor.execute(
                "DELETE FROM copy WHERE book_id IN (SELECT book_id FROM book WHERE book_name LIKE %s)",
                (f"{prefix}%",),
            )
            cursor.execute("DELETE FROM app_user WHERE login IN (%s, %s)", (reader_login, admin_login))
            cursor.execute("DELETE FROM book WHERE book_name LIKE %s", (f"{prefix}%",))
            cursor.execute("DELETE FROM reader WHERE reader_id = %s", (reader_id,))
            cursor.execute("DELETE FROM publisher WHERE publisher_id = %s", (publisher_id,))
            cursor.execute("DELETE FROM author WHERE author_id = %s", (author_id,))
            cursor.execute("DELETE FROM genre WHERE genre_id = %s", (genre_id,))
            cursor.execute("DELETE FROM street WHERE street_id = %s", (street_id,))
            cursor.execute("DELETE FROM city WHERE city_id = %s", (city_id,))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Save a screenshot automatically if a Selenium test fails in its call phase."""
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    browser = getattr(item, "funcargs", {}).get("driver")
    if browser is None:
        return
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "_", item.name)
    screenshot_path = SCREENSHOT_DIR / f"{safe_name}.png"
    try:
        browser.save_screenshot(str(screenshot_path))
        report.sections.append(("Selenium screenshot", str(screenshot_path)))
    except Exception as exc:  # screenshot should not hide the original test failure
        report.sections.append(("Selenium screenshot error", str(exc)))
