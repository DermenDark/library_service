from datetime import date, timedelta
from decimal import Decimal

from werkzeug.security import check_password_hash, generate_password_hash
from psycopg.types.json import Jsonb

from .connection import db_cursor

def authenticate(login: str, password: str, ip_address: str | None = None):
    normalized_login = login.strip()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "SELECT user_id, login, password_hash, role, reader_id FROM app_user WHERE login = %s",
            (normalized_login,),
        )
        user = cur.fetchone()
        if not user or not check_password_hash(user[2], password):
            write_audit_log(
                cur,
                None,
                "LOGIN_FAILED",
                "app_user",
                user[0] if user else None,
                {"login": normalized_login},
                ip_address,
            )
            return None
        write_audit_log(
            cur,
            user[0],
            "LOGIN",
            "app_user",
            user[0],
            {"login": user[1], "role": user[3]},
            ip_address,
        )
    return {"user_id": user[0], "login": user[1], "role": user[3], "reader_id": user[4]}


def write_audit_log(
    cur,
    user_id: int | None,
    action: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
):
    cur.execute(
        """
        INSERT INTO audit_log(user_id, action, entity_type, entity_id, details, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            user_id,
            action,
            entity_type,
            entity_id,
            Jsonb(details or {}),
            ip_address,
        ),
    )


def log_event(
    user_id: int | None,
    action: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
):
    with db_cursor(commit=True) as cur:
        write_audit_log(cur, user_id, action, entity_type, entity_id, details, ip_address)

def create_reader_account(data: dict, actor_user_id: int | None = None) -> int:
    password = data["password"]
    if len(password) < 6:
        raise ValueError("Пароль должен содержать не менее 6 символов.")
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO reader(full_name, birth_date, city_id, street_id, house, building, apartment, phone)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING reader_id
            """,
            (
                data["full_name"], data.get("birth_date") or None, int(data["city_id"]),
                int(data["street_id"]), data["house"], data.get("building") or None,
                data.get("apartment") or None, data.get("phone") or None,
            ),
        )
        reader_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO app_user(login, password_hash, role, reader_id) VALUES (%s, %s, 'reader', %s)",
            (data["login"], generate_password_hash(password), reader_id),
        )
        write_audit_log(
            cur,
            actor_user_id,
            "ADMIN_CREATE_READER",
            "reader",
            reader_id,
            {"full_name": data["full_name"], "login": data["login"]},
        )
    return reader_id

def list_available_books(search: str = "", genre_id: str = ""):
    query = """
        SELECT b.book_id, b.book_name, b.publication_year, b.page_count, b.price,
               a.author_name, p.publisher_name, g.genre_name,
               COUNT(c.copy_id) FILTER (
                    WHERE NOT EXISTS (
                        SELECT 1 FROM subscription s
                        WHERE s.copy_id = c.copy_id AND s.actual_return_date IS NULL
                    )
               ) AS available_copies
        FROM book b
        JOIN author a ON a.author_id = b.author_id
        JOIN publisher p ON p.publisher_id = b.publisher_id
        JOIN genre g ON g.genre_id = b.genre_id
        LEFT JOIN copy c ON c.book_id = b.book_id
        WHERE 1=1
    """
    params = []
    if search.strip():
        query += " AND (b.book_name ILIKE %s OR a.author_name ILIKE %s)"
        value = f"%{search.strip()}%"
        params.extend([value, value])
    if genre_id:
        query += " AND g.genre_id = %s"
        params.append(int(genre_id))
    query += " GROUP BY b.book_id, a.author_name, p.publisher_name, g.genre_name"
    query += " HAVING COUNT(c.copy_id) FILTER (WHERE NOT EXISTS (SELECT 1 FROM subscription s WHERE s.copy_id = c.copy_id AND s.actual_return_date IS NULL)) > 0"
    query += " ORDER BY b.book_name"

    with db_cursor() as cur:
        cur.execute(query, params)
        columns = [desc.name for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]

def get_book(book_id: int):
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT b.book_id, b.book_name, b.publication_year, b.page_count, b.price,
                   a.author_name, a.coauthors, p.publisher_name, pc.city_name,
                   g.genre_name,
                   COUNT(c.copy_id) AS copies,
                   COUNT(c.copy_id) FILTER (
                        WHERE NOT EXISTS (
                            SELECT 1 FROM subscription s
                            WHERE s.copy_id = c.copy_id AND s.actual_return_date IS NULL
                        )
                   ) AS available_copies
            FROM book b
            JOIN author a ON a.author_id = b.author_id
            JOIN publisher p ON p.publisher_id = b.publisher_id
            JOIN city pc ON pc.city_id = p.city_id
            JOIN genre g ON g.genre_id = b.genre_id
            LEFT JOIN copy c ON c.book_id = b.book_id
            WHERE b.book_id = %s
            GROUP BY b.book_id, a.author_name, a.coauthors, p.publisher_name, pc.city_name, g.genre_name
            """,
            (book_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        columns = [desc.name for desc in cur.description]
        return dict(zip(columns, row))


def list_genres():
    with db_cursor() as cur:
        cur.execute("SELECT genre_id, genre_name FROM genre ORDER BY genre_name")
        return cur.fetchall()


def list_cities():
    with db_cursor() as cur:
        cur.execute("SELECT city_id, city_name FROM city ORDER BY city_name")
        return cur.fetchall()


def list_streets(city_id: int):
    with db_cursor() as cur:
        cur.execute(
            "SELECT street_id, street_name FROM street WHERE city_id = %s ORDER BY street_name",
            (city_id,),
        )
        return cur.fetchall()

def borrow_book(reader_id: int, book_id: int, days: int = 14, actor_user_id: int | None = None):
    days = max(1, min(int(days), 90))
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            SELECT c.copy_id
            FROM copy c
            WHERE c.book_id = %s
              AND NOT EXISTS (
                  SELECT 1 FROM subscription s
                  WHERE s.copy_id = c.copy_id AND s.actual_return_date IS NULL
              )
            ORDER BY c.copy_id
            LIMIT 1
            FOR UPDATE OF c SKIP LOCKED
            """,
            (book_id,),
        )
        copy = cur.fetchone()
        if not copy:
            write_audit_log(
                cur,
                actor_user_id,
                "BORROW_FAILED",
                "book",
                book_id,
                {"reader_id": reader_id, "reason": "no_available_copy"},
            )
            return False, "Свободных экземпляров нет."

        issue_date = date.today()
        planned = issue_date + timedelta(days=days)
        cur.execute(
            """
            INSERT INTO subscription(reader_id, copy_id, issue_date, planned_return_date)
            VALUES (%s, %s, %s, %s)
            RETURNING subscription_id
            """,
            (reader_id, copy[0], issue_date, planned),
        )
        subscription_id = cur.fetchone()[0]
        write_audit_log(
            cur,
            actor_user_id,
            "BORROW",
            "subscription",
            subscription_id,
            {
                "reader_id": reader_id,
                "book_id": book_id,
                "copy_id": copy[0],
                "planned_return_date": planned.isoformat(),
            },
        )
    return True, "Книга выдана."

def return_book(reader_id: int, subscription_id: int, actor_user_id: int | None = None):
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            UPDATE subscription
            SET actual_return_date = CURRENT_DATE
            WHERE subscription_id = %s
              AND reader_id = %s
              AND actual_return_date IS NULL
            RETURNING copy_id, actual_return_date
            """,
            (subscription_id, reader_id),
        )
        row = cur.fetchone()
        if row:
            write_audit_log(
                cur,
                actor_user_id,
                "RETURN",
                "subscription",
                subscription_id,
                {
                    "reader_id": reader_id,
                    "copy_id": row[0],
                    "actual_return_date": row[1].isoformat(),
                },
            )
            return True
        write_audit_log(
            cur,
            actor_user_id,
            "RETURN_FAILED",
            "subscription",
            subscription_id,
            {"reader_id": reader_id, "reason": "not_found_or_already_returned"},
        )
    return False

def extend_subscription(reader_id: int, subscription_id: int, extra_days: int = 7, actor_user_id: int | None = None):
    extra_days = max(1, min(int(extra_days), 30))
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            UPDATE subscription
            SET extension_days = extension_days + %s,
                planned_return_date = planned_return_date + (%s * INTERVAL '1 day')
            WHERE subscription_id = %s
              AND reader_id = %s
              AND actual_return_date IS NULL
            RETURNING planned_return_date
            """,
            (extra_days, extra_days, subscription_id, reader_id),
        )
        row = cur.fetchone()
        if row:
            write_audit_log(
                cur,
                actor_user_id,
                "EXTEND",
                "subscription",
                subscription_id,
                {
                    "reader_id": reader_id,
                    "extra_days": extra_days,
                    "planned_return_date": row[0].isoformat(),
                },
            )
            return True
        write_audit_log(
            cur,
            actor_user_id,
            "EXTEND_FAILED",
            "subscription",
            subscription_id,
            {"reader_id": reader_id, "reason": "not_found_or_already_returned"},
        )
    return False

def my_subscriptions(reader_id: int):
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT s.subscription_id, b.book_name, c.inventory_number,
                   s.issue_date, s.planned_return_date, s.extension_days,
                   s.actual_return_date,
                   CASE
                     WHEN s.actual_return_date IS NULL AND s.planned_return_date < CURRENT_DATE THEN true
                     ELSE false
                   END AS overdue
            FROM subscription s
            JOIN copy c ON c.copy_id = s.copy_id
            JOIN book b ON b.book_id = c.book_id
            WHERE s.reader_id = %s
            ORDER BY s.actual_return_date NULLS FIRST, s.issue_date DESC
            """,
            (reader_id,),
        )
        columns = [desc.name for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]

def get_reader(reader_id: int):
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT r.reader_id, r.full_name, r.birth_date, r.registration_date,
                   r.house, r.building, r.apartment, r.phone,
                   c.city_name, st.street_name
            FROM reader r
            JOIN city c ON c.city_id = r.city_id
            JOIN street st ON st.street_id = r.street_id AND st.city_id = r.city_id
            WHERE r.reader_id = %s
            """,
            (reader_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        columns = [desc.name for desc in cur.description]
        return dict(zip(columns, row))

def _book_data(data: dict):
    return (
        data["book_name"].strip(),
        data.get("publication_year") or None,
        data.get("page_count") or None,
        Decimal(data["price"]) if data.get("price") else None,
        int(data["author_id"]),
        int(data["publisher_id"]),
        int(data["genre_id"]),
    )


def admin_add_book(data: dict, actor_user_id: int | None = None):
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO book(book_name, publication_year, page_count, price, author_id, publisher_id, genre_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING book_id
            """,
            _book_data(data),
        )
        book_id = cur.fetchone()[0]
        write_audit_log(
            cur,
            actor_user_id,
            "ADMIN_ADD_BOOK",
            "book",
            book_id,
            {"book_name": data["book_name"]},
        )
        return book_id


def admin_get_book(book_id: int):
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT book_id, book_name, publication_year, page_count, price,
                   author_id, publisher_id, genre_id
            FROM book
            WHERE book_id = %s
            """,
            (book_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        columns = [desc.name for desc in cur.description]
        return dict(zip(columns, row))


def admin_update_book(book_id: int, data: dict, actor_user_id: int | None = None):
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            UPDATE book
            SET book_name = %s,
                publication_year = %s,
                page_count = %s,
                price = %s,
                author_id = %s,
                publisher_id = %s,
                genre_id = %s
            WHERE book_id = %s
            RETURNING book_id, book_name
            """,
            _book_data(data) + (book_id,),
        )
        row = cur.fetchone()
        if not row:
            return False
        write_audit_log(
            cur,
            actor_user_id,
            "ADMIN_UPDATE_BOOK",
            "book",
            row[0],
            {"book_name": row[1]},
        )
        return True


def admin_delete_book(book_id: int, actor_user_id: int | None = None):
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            SELECT COUNT(*) FROM copy WHERE book_id = %s
            """,
            (book_id,),
        )
        copies = cur.fetchone()[0]
        if copies:
            return False, "Книгу нельзя удалить, пока у неё есть экземпляры."

        cur.execute(
            """
            DELETE FROM book
            WHERE book_id = %s
            RETURNING book_id, book_name
            """,
            (book_id,),
        )
        row = cur.fetchone()
        if not row:
            return False, "Книга не найдена."
        write_audit_log(
            cur,
            actor_user_id,
            "ADMIN_DELETE_BOOK",
            "book",
            row[0],
            {"book_name": row[1]},
        )
        return True, "Книга удалена."

def admin_add_copy(data: dict, actor_user_id: int | None = None):
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO copy(inventory_number, book_id, acquisition_date, condition)
            VALUES (%s, %s, %s, %s)
            RETURNING copy_id
            """,
            (data["inventory_number"], int(data["book_id"]), data["acquisition_date"], data["condition"]),
        )
        copy_id = cur.fetchone()[0]
        write_audit_log(
            cur,
            actor_user_id,
            "ADMIN_ADD_COPY",
            "copy",
            copy_id,
            {"inventory_number": data["inventory_number"], "book_id": int(data["book_id"])},
        )
        return copy_id

def admin_create_reader(data: dict, actor_user_id: int | None = None):
    return create_reader_account(data, actor_user_id)

def admin_readers():
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT r.reader_id, r.full_name, u.login, r.phone, c.city_name, st.street_name
            FROM reader r
            LEFT JOIN app_user u ON u.reader_id = r.reader_id
            JOIN city c ON c.city_id = r.city_id
            JOIN street st ON st.street_id = r.street_id AND st.city_id = r.city_id
            ORDER BY r.full_name
            """
        )
        columns = [desc.name for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]

def admin_books():
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT b.book_id, b.book_name, a.author_name, g.genre_name,
                   COUNT(c.copy_id) AS copies,
                   COUNT(c.copy_id) FILTER (
                       WHERE NOT EXISTS (
                           SELECT 1 FROM subscription s
                           WHERE s.copy_id = c.copy_id AND s.actual_return_date IS NULL
                       )
                   ) AS available_copies
            FROM book b
            JOIN author a ON a.author_id = b.author_id
            JOIN genre g ON g.genre_id = b.genre_id
            LEFT JOIN copy c ON c.book_id = b.book_id
            GROUP BY b.book_id, a.author_name, g.genre_name
            ORDER BY b.book_name
            """
        )
        columns = [desc.name for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def admin_reference_data():
    with db_cursor() as cur:
        cur.execute("SELECT author_id, author_name FROM author ORDER BY author_name")
        authors = cur.fetchall()
        cur.execute("SELECT publisher_id, publisher_name FROM publisher ORDER BY publisher_name")
        publishers = cur.fetchall()
        cur.execute("SELECT genre_id, genre_name FROM genre ORDER BY genre_name")
        genres = cur.fetchall()
        cur.execute("SELECT book_id, book_name FROM book ORDER BY book_name")
        books = cur.fetchall()
    return authors, publishers, genres, books

def admin_audit_users():
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT u.user_id, u.login, u.role
            FROM app_user u
            ORDER BY u.login
            """
        )
        return cur.fetchall()


def admin_audit_logs(
    user_id: int | None = None,
    action: str = "",
    date_from: str = "",
    date_to: str = "",
    limit: int = 200,
):
    limit = max(1, min(int(limit), 500))
    query = """
        SELECT a.audit_id, a.occurred_at, a.action, a.entity_type, a.entity_id,
               a.details, a.ip_address, u.login,
               r.full_name
        FROM audit_log a
        LEFT JOIN app_user u ON u.user_id = a.user_id
        LEFT JOIN reader r ON r.reader_id = u.reader_id
        WHERE 1=1
    """
    params = []
    if user_id is not None:
        query += " AND a.user_id = %s"
        params.append(user_id)
    if action.strip():
        query += " AND a.action = %s"
        params.append(action.strip())
    if date_from:
        query += " AND a.occurred_at >= %s::date"
        params.append(date_from)
    if date_to:
        query += " AND a.occurred_at < (%s::date + INTERVAL '1 day')"
        params.append(date_to)
    query += " ORDER BY a.occurred_at DESC, a.audit_id DESC LIMIT %s"
    params.append(limit)

    with db_cursor() as cur:
        cur.execute(query, params)
        columns = [desc.name for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def admin_audit_actions():
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT action, COUNT(*) AS event_count
            FROM audit_log
            GROUP BY action
            ORDER BY action
            """
        )
        return cur.fetchall()
