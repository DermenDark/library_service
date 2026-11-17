from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .base_page import BasePage


class CatalogPage(BasePage):
    SEARCH = (By.NAME, "q")
    SEARCH_BUTTON = (By.CSS_SELECTOR, "form.filters button[type='submit']")

    def load(self):
        return self.open("/")

    def search(self, phrase: str):
        field = self.wait.until(EC.element_to_be_clickable(self.SEARCH))
        field.clear()
        field.send_keys(phrase)
        self.wait.until(EC.element_to_be_clickable(self.SEARCH_BUTTON)).click()
        self.wait_for_text(phrase)
        return self

    def has_book(self, book_title: str) -> bool:
        return book_title in self.driver.find_element(By.TAG_NAME, "body").text

    def favicon_results(self):
        icons = self.driver.find_elements(By.CSS_SELECTOR, "link[rel~='icon']")
        results = []
        for icon in icons:
            href = icon.get_attribute("href")
            result = self.driver.execute_async_script(
                """
                const href = arguments[0];
                const done = arguments[arguments.length - 1];
                fetch(href, {cache: 'no-store'})
                  .then(response => done({status: response.status,
                                          contentType: response.headers.get('content-type')}))
                  .catch(error => done({error: String(error)}));
                """,
                href,
            )
            results.append({"href": href, **result})
        return results
