import requests

EXTERNAL_BOOKS_URL = "https://external.example.test/api/books"


def get_external_books():
    """Получает список книг из внешнего HTTP-сервиса."""
    response = requests.get(
        EXTERNAL_BOOKS_URL,
        timeout=3,
    )

    response.raise_for_status()

    data = response.json()
    return data["books"]