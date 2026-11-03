"""Unit tests for app.services. Database access is mocked; no PostgreSQL is required."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from werkzeug.security import generate_password_hash, check_password_hash

from app import services


# Authentication

@pytest.mark.parametrize("row,password", [
    (None, "anything"),
    ((3, "reader1", generate_password_hash("correct"), "reader", 18), "wrong"),
])
def test_authenticate_returns_none_for_unknown_user_or_wrong_password(fake_cursor, row, password):
    fake_cursor.fetchone.return_value = row

    assert services.authenticate("reader1", password) is None


def test_create_reader_account_inserts_reader_and_hashed_account(fake_cursor):
    fake_cursor.fetchone.return_value = (42,)
    data = {
        "full_name": "Иван Иванов", "city_id": "1", "street_id": "2",
        "house": "10", "building": "", "apartment": "5", "phone": "555-01",
        "birth_date": "2002-01-01", "login": "ivan_test", "password": "plain-pass",
    }

    reader_id = services.create_reader_account(data)

    assert reader_id == 42
    sql_calls = [
        str(call.args[0]).lower()
        for call in fake_cursor.execute.call_args_list
    ]

    assert any("insert into reader" in sql for sql in sql_calls)
    assert any("insert into app_user" in sql for sql in sql_calls)
    account_params = fake_cursor.execute.call_args_list[1].args[1]
    assert account_params[0] == "ivan_test"
    assert check_password_hash(account_params[1], "plain-pass")
    assert account_params[2] == 42


# Public catalogue and book details

@pytest.mark.parametrize("search,genre,expected_params,search_sql,genre_sql", [
    ("", "", [], False, False),
    ("  tolstoy  ", "", ["%tolstoy%", "%tolstoy%"], True, False),
    ("", "4", [4], False, True),
    (" Anna ", "2", ["%Anna%", "%Anna%", 2], True, True),
])
def test_list_available_books_builds_filters_as_sql_parameters(
    fake_cursor, columns_factory, search, genre, expected_params, search_sql, genre_sql
):
    fake_cursor.description = columns_factory("book_id", "book_name")
    fake_cursor.fetchall.return_value = [(1, "Anna Karenina")]

    result = services.list_available_books(search, genre)

    sql, params = fake_cursor.execute.call_args.args
    assert params == expected_params
    assert ("b.book_name ILIKE %s" in sql) is search_sql
    assert ("g.genre_id = %s" in sql) is genre_sql
    assert result == [{"book_id": 1, "book_name": "Anna Karenina"}]


def test_list_available_books_rejects_non_numeric_genre_id(fake_cursor):
    with pytest.raises(ValueError):
        services.list_available_books("", "abc")
    fake_cursor.execute.assert_not_called()


def test_get_book_returns_none_when_book_does_not_exist(fake_cursor):
    fake_cursor.fetchone.return_value = None
    assert services.get_book(9999) is None


def test_get_book_maps_database_columns_to_dictionary(fake_cursor, columns_factory):
    fake_cursor.description = columns_factory("book_id", "book_name", "available_copies")
    fake_cursor.fetchone.return_value = (4, "Dune", 2)

    result = services.get_book(4)

    assert result == {"book_id": 4, "book_name": "Dune", "available_copies": 2}
    assert fake_cursor.execute.call_args.args[1] == (4,)


@pytest.mark.parametrize("function,args,sql_fragment,params", [
    (services.list_genres, (), "FROM genre", None),
    (services.list_cities, (), "FROM city", None),
    (services.list_streets, (9,), "FROM street WHERE city_id = %s", (9,)),
])
def test_reference_lists_execute_expected_query(fake_cursor, function, args, sql_fragment, params):
    fake_cursor.fetchall.return_value = [(1, "Example")]
    assert function(*args) == [(1, "Example")]
    sql = fake_cursor.execute.call_args.args[0]
    assert sql_fragment in sql
    if params is not None:
        assert fake_cursor.execute.call_args.args[1] == params


# Lending workflow and its boundary values

def test_borrow_book_returns_false_when_no_free_copy_exists(fake_cursor):
    fake_cursor.fetchone.return_value = None

    success, message = services.borrow_book(7, 12, 14)

    assert success is False
    assert message == "Свободных экземпляров нет."
    sql_calls = [
        str(call.args[0]).lower()
        for call in fake_cursor.execute.call_args_list
    ]

    assert not any("insert into subscription" in sql for sql in sql_calls)


def test_borrow_book_raises_value_error_for_non_numeric_days(fake_cursor):
    with pytest.raises(ValueError):
        services.borrow_book(7, 12, "two weeks")
    fake_cursor.execute.assert_not_called()


def test_extend_subscription_returns_false_when_no_active_owned_loan(fake_cursor):
    fake_cursor.rowcount = 0
    assert services.extend_subscription(8, 102, 7) is False


def test_extend_subscription_raises_value_error_for_non_numeric_days(fake_cursor):
    with pytest.raises(ValueError):
        services.extend_subscription(8, 102, "next week")
    fake_cursor.execute.assert_not_called()


def test_my_subscriptions_returns_rows_as_dictionaries(fake_cursor, columns_factory):
    fake_cursor.description = columns_factory("subscription_id", "book_name", "overdue")
    fake_cursor.fetchall.return_value = [(5, "Dune", False)]

    result = services.my_subscriptions(8)

    assert result == [{"subscription_id": 5, "book_name": "Dune", "overdue": False}]
    assert fake_cursor.execute.call_args.args[1] == (8,)


# Reader profile and administrative operations

def test_get_reader_returns_none_for_missing_reader(fake_cursor):
    assert services.get_reader(999) is None


def test_get_reader_maps_reader_record(fake_cursor, columns_factory):
    fake_cursor.description = columns_factory("reader_id", "full_name", "city_name")
    fake_cursor.fetchone.return_value = (9, "Пётр Петров", "Минск")
    assert services.get_reader(9) == {
        "reader_id": 9, "full_name": "Пётр Петров", "city_name": "Минск"
    }


def test_admin_add_book_converts_form_values(fake_cursor):
    fake_cursor.fetchone.return_value = (77,)
    book = {
        "book_name": "Dune", "publication_year": "1965", "page_count": "500",
        "price": "12.50", "author_id": "3", "publisher_id": "4", "genre_id": "5",
    }

    result = services.admin_add_book(book)

    assert result == 77
    book_call = next(
        call
        for call in fake_cursor.execute.call_args_list
        if "insert into book" in str(call.args[0]).lower()
    )
    params = book_call.args[1]
    assert params == (
        "Dune", "1965", "500", Decimal("12.50"), 3, 4, 5
    )

def test_admin_add_book_maps_empty_optional_numbers_to_none(fake_cursor):
    fake_cursor.fetchone.return_value = (78,)
    book = {
        "book_name": "Book without details", "publication_year": "", "page_count": "",
        "price": "", "author_id": "3", "publisher_id": "4", "genre_id": "5",
    }

    services.admin_add_book(book)
    book_call = next(
        call
        for call in fake_cursor.execute.call_args_list
        if "insert into book" in str(call.args[0]).lower()
    )
    params = book_call.args[1]
    assert params[1:4] == (None, None, None)


def test_admin_add_copy_returns_generated_copy_id(fake_cursor):
    fake_cursor.fetchone.return_value = (93,)
    copy = {
        "inventory_number": "INV-93", "book_id": "7",
        "acquisition_date": "2025-01-01", "condition": "Новый",
    }
    assert services.admin_add_copy(copy) == 93
    copy_call = next(
        call
        for call in fake_cursor.execute.call_args_list
        if "insert into copy" in str(call.args[0]).lower()
    )

    assert copy_call.args[1] == (
        "INV-93", 7, "2025-01-01", "Новый"
    )

def test_admin_create_reader_delegates_to_reader_account_creation():
    with patch.object(services, "create_reader_account", return_value=64) as create:
        assert services.admin_create_reader({"login": "new-reader"}) == 64
    create.assert_called_once_with({"login": "new-reader"}, None)


def test_admin_readers_returns_records_as_dictionaries(fake_cursor, columns_factory):
    fake_cursor.description = columns_factory("reader_id", "full_name", "login")
    fake_cursor.fetchall.return_value = [(1, "Анна", "anna")]
    assert services.admin_readers() == [{"reader_id": 1, "full_name": "Анна", "login": "anna"}]


def test_admin_books_returns_records_as_dictionaries(fake_cursor, columns_factory):
    fake_cursor.description = columns_factory("book_id", "book_name", "available_copies")
    fake_cursor.fetchall.return_value = [(2, "Dune", 1)]
    assert services.admin_books() == [{"book_id": 2, "book_name": "Dune", "available_copies": 1}]


def test_admin_reference_data_returns_four_reference_lists(fake_cursor):
    fake_cursor.fetchall.side_effect = [[(1, "Author")], [(2, "Publisher")], [(3, "Genre")], [(4, "Book")]]

    result = services.admin_reference_data()

    assert result == ([(1, "Author")], [(2, "Publisher")], [(3, "Genre")], [(4, "Book")])
    assert fake_cursor.execute.call_count == 4
