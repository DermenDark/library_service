from urllib.parse import urlsplit

from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class BasePage:
    """Общие действия и явные ожидания для всех страниц приложения."""

    def __init__(self, driver, base_url: str, timeout: int = 10):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WebDriverWait(driver, timeout)

    def open(self, path: str = "/"):
        self.driver.get(f"{self.base_url}{path}")
        return self

    def wait_for_url_suffix(self, suffix: str):
        self.wait.until(lambda driver: urlsplit(driver.current_url).path.endswith(suffix))
        return self

    def wait_for_text(self, text: str):
        self.wait.until(EC.text_to_be_present_in_element(("tag name", "body"), text))
        return self

    def body_text(self) -> str:
        return self.driver.find_element("tag name", "body").text
