import pytest

from tests.ui.page_objects import AdminPage, CatalogPage, LoginPage, ReaderPage


pytestmark = pytest.mark.ui


def test_catalog_search_and_favicons_are_available(driver, base_url, ui_records):
    catalog = CatalogPage(driver, base_url).load()
    catalog.wait_for_text("Доступные книги")

    catalog.search(ui_records["token"])
    assert catalog.has_book(ui_records["book_title"])

    icon_results = catalog.favicon_results()
    assert icon_results, "The page should declare at least one favicon."
    assert all(result.get("status") == 200 for result in icon_results), icon_results
    assert any(result["href"].endswith("/favicon.ico") for result in icon_results)
    assert any(result["href"].endswith("/static/favicon.svg") for result in icon_results)
    assert all(result.get("contentType", "").startswith("image/") for result in icon_results)


def test_reader_can_sign_in_and_open_own_profile(driver, base_url, ui_records):
    LoginPage(driver, base_url).load().login(
        ui_records["reader_login"], ui_records["password"]
    )

    ReaderPage(driver, base_url).wait_until_open()
    assert ReaderPage(driver, base_url).contains_reader_name(ui_records["reader_name"])


def test_invalid_password_displays_login_error(driver, base_url, ui_records):
    login_page = LoginPage(driver, base_url).load()
    login_page.login(ui_records["reader_login"], "wrong-password")

    error = login_page.wait_for_error()
    assert "Неверный логин или пароль" in error.text
    assert driver.current_url.endswith("/login")


def test_guest_is_redirected_from_reader_area(driver, base_url, ui_records):
    ReaderPage(driver, base_url).load()
    assert LoginPage(driver, base_url).wait_until_open().heading_text() == "Вход"


def test_admin_can_add_a_book_through_the_interface(driver, base_url, ui_records):
    LoginPage(driver, base_url).load().login(
        ui_records["admin_login"], ui_records["password"]
    )
    admin = AdminPage(driver, base_url).wait_until_open()
    added_title = f"{ui_records['prefix']} Selenium Added Book"
    admin.open_add_book().create_book(
        added_title,
        ui_records["author_id"],
        ui_records["publisher_id"],
        ui_records["genre_id"],
    )
    assert AdminPage(driver, base_url).contains_book(added_title)
