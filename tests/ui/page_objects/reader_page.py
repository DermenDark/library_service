from .base_page import BasePage


class ReaderPage(BasePage):
    def load(self):
        return self.open("/reader")

    def wait_until_open(self):
        self.wait_for_url_suffix("/reader")
        self.wait_for_text("Профиль читателя")
        return self

    def contains_reader_name(self, full_name: str) -> bool:
        return full_name in self.body_text()
