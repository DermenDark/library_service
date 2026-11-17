from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .base_page import BasePage


class LoginPage(BasePage):
    LOGIN = (By.NAME, "login")
    PASSWORD = (By.NAME, "password")
    SUBMIT = (By.CSS_SELECTOR, "form button[type='submit']")
    ERROR = (By.CSS_SELECTOR, ".flash.error")

    def load(self):
        return self.open("/login")

    def wait_until_open(self):
        self.wait_for_url_suffix("/login")
        self.wait_for_text("Вход")
        return self

    def heading_text(self) -> str:
        return self.driver.find_element(By.TAG_NAME, "h1").text

    def login(self, username: str, password: str):
        login_input = self.wait.until(EC.element_to_be_clickable(self.LOGIN))
        password_input = self.wait.until(EC.element_to_be_clickable(self.PASSWORD))
        login_input.clear()
        login_input.send_keys(username)
        password_input.clear()
        password_input.send_keys(password)
        self.wait.until(EC.element_to_be_clickable(self.SUBMIT)).click()
        return self

    def wait_for_error(self):
        return self.wait.until(EC.visibility_of_element_located(self.ERROR))
