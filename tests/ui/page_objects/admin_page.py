from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select

from .base_page import BasePage


class AdminPage(BasePage):
    ADD_BOOK_LINK = (By.CSS_SELECTOR, "a[href='/admin/book/add']")

    def wait_until_open(self):
        self.wait_for_url_suffix("/admin")
        self.wait_for_text("Админ-панель")
        return self

    def contains_book(self, title: str) -> bool:
        return title in self.body_text()

    def open_add_book(self):
        self.wait.until(EC.element_to_be_clickable(self.ADD_BOOK_LINK)).click()
        self.wait_for_url_suffix("/admin/book/add")
        return AddBookPage(self.driver, self.base_url)


class AddBookPage(BasePage):
    def create_book(self, title: str, author_id: int, publisher_id: int, genre_id: int):
        self.wait.until(EC.visibility_of_element_located((By.NAME, "book_name"))).send_keys(title)
        self.driver.find_element(By.NAME, "publication_year").send_keys("2024")
        self.driver.find_element(By.NAME, "page_count").send_keys("240")
        self.driver.find_element(By.NAME, "price").send_keys("19.90")
        Select(self.driver.find_element(By.NAME, "author_id")).select_by_value(str(author_id))
        Select(self.driver.find_element(By.NAME, "publisher_id")).select_by_value(str(publisher_id))
        Select(self.driver.find_element(By.NAME, "genre_id")).select_by_value(str(genre_id))
        self.wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "form button[type='submit']"))
        ).click()
        self.wait_for_url_suffix("/admin")
        self.wait_for_text(title)
        return self
