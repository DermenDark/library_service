-- Тестовый набор из 1000 книг и свободных экземпляров для проверки NFR-07.
-- Выполнять ТОЛЬКО в отдельной тестовой базе после загрузки sql/seed.sql.
-- Перед повторным запуском удаляются только записи с префиксами LOAD-.

BEGIN;

DELETE FROM subscription s USING copy c
WHERE s.copy_id = c.copy_id AND c.inventory_number LIKE 'LOAD-COPY-%';
DELETE FROM copy WHERE inventory_number LIKE 'LOAD-COPY-%';
DELETE FROM book WHERE book_name LIKE 'LOAD-BOOK-%';

WITH refs AS (
    SELECT
        (SELECT author_id FROM author ORDER BY author_id LIMIT 1) AS author_id,
        (SELECT publisher_id FROM publisher ORDER BY publisher_id LIMIT 1) AS publisher_id,
        (SELECT genre_id FROM genre ORDER BY genre_id LIMIT 1) AS genre_id
), new_books AS (
    INSERT INTO book (
        book_name, publication_year, page_count, price,
        author_id, publisher_id, genre_id
    )
    SELECT
        'LOAD-BOOK-' || n,
        2024,
        120,
        10.00,
        refs.author_id,
        refs.publisher_id,
        refs.genre_id
    FROM generate_series(1, 1000) AS n
    CROSS JOIN refs
    RETURNING book_id
)
INSERT INTO copy (inventory_number, book_id, acquisition_date, condition)
SELECT
    'LOAD-COPY-' || book_id,
    book_id,
    CURRENT_DATE,
    'Хорошее'
FROM new_books;

COMMIT;

-- После замера можно удалить только созданные этим файлом записи:
-- BEGIN;
-- DELETE FROM subscription s USING copy c
-- WHERE s.copy_id = c.copy_id AND c.inventory_number LIKE 'LOAD-COPY-%';
-- DELETE FROM copy WHERE inventory_number LIKE 'LOAD-COPY-%';
-- DELETE FROM book WHERE book_name LIKE 'LOAD-BOOK-%';
-- COMMIT;
