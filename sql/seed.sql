BEGIN;

INSERT INTO city(city_name) VALUES
    ('Москва'),
    ('Санкт-Петербург')
ON CONFLICT (city_name) DO NOTHING;

INSERT INTO street(city_id, street_name)
SELECT c.city_id, v.street_name
FROM city c
JOIN (VALUES
    ('Москва', 'Тверская'),
    ('Москва', 'Арбат'),
    ('Санкт-Петербург', 'Невский проспект'),
    ('Санкт-Петербург', 'Литейный проспект')
) AS v(city_name, street_name) ON v.city_name = c.city_name
ON CONFLICT (city_id, street_name) DO NOTHING;

INSERT INTO author(author_name, coauthors)
SELECT v.author_name, v.coauthors
FROM (VALUES
    ('Александр Сергеевич Пушкин', NULL),
    ('Фёдор Михайлович Достоевский', NULL),
    ('Михаил Афанасьевич Булгаков', NULL),
    ('Джордж Оруэлл', NULL)
) AS v(author_name, coauthors)
WHERE NOT EXISTS (
    SELECT 1 FROM author a WHERE a.author_name = v.author_name
);

INSERT INTO genre(genre_name) VALUES
    ('Классика'),
    ('Роман'),
    ('Фантастика'),
    ('Драма')
ON CONFLICT (genre_name) DO NOTHING;

INSERT INTO publisher(city_id, publisher_name)
SELECT c.city_id, v.publisher_name
FROM city c
JOIN (VALUES
    ('Москва', 'АСТ'),
    ('Москва', 'Эксмо'),
    ('Санкт-Петербург', 'Азбука')
) AS v(city_name, publisher_name) ON v.city_name = c.city_name
ON CONFLICT (city_id, publisher_name) DO NOTHING;

INSERT INTO book(
    book_name, publication_year, page_count, price,
    author_id, publisher_id, genre_id
)
SELECT v.book_name, v.publication_year, v.page_count, v.price,
       a.author_id, p.publisher_id, g.genre_id
FROM (VALUES
    ('Евгений Онегин', 1833, 224, 590.00, 'Александр Сергеевич Пушкин', 'АСТ', 'Классика'),
    ('Преступление и наказание', 1866, 672, 890.00, 'Фёдор Михайлович Достоевский', 'Эксмо', 'Роман'),
    ('Мастер и Маргарита', 1967, 480, 760.00, 'Михаил Афанасьевич Булгаков', 'Азбука', 'Роман'),
    ('1984', 1949, 352, 690.00, 'Джордж Оруэлл', 'АСТ', 'Фантастика')
) AS v(book_name, publication_year, page_count, price, author_name, publisher_name, genre_name)
JOIN author a ON a.author_name = v.author_name
JOIN publisher p ON p.publisher_name = v.publisher_name
JOIN genre g ON g.genre_name = v.genre_name
WHERE NOT EXISTS (
    SELECT 1 FROM book b WHERE b.book_name = v.book_name
);

INSERT INTO copy(inventory_number, book_id, acquisition_date, condition)
SELECT v.inventory_number, b.book_id, v.acquisition_date, v.condition
FROM (VALUES
    ('LIB-0001', 'Евгений Онегин', DATE '2025-09-01', 'Хорошее'),
    ('LIB-0002', 'Евгений Онегин', DATE '2025-09-01', 'Хорошее'),
    ('LIB-0003', 'Преступление и наказание', DATE '2025-09-05', 'Хорошее'),
    ('LIB-0004', 'Мастер и Маргарита', DATE '2025-09-10', 'Отличное'),
    ('LIB-0005', '1984', DATE '2025-09-15', 'Хорошее')
) AS v(inventory_number, book_name, acquisition_date, condition)
JOIN book b ON b.book_name = v.book_name
WHERE NOT EXISTS (
    SELECT 1 FROM copy c WHERE c.inventory_number = v.inventory_number
);

INSERT INTO reader(
    full_name, birth_date, city_id, street_id,
    house, building, apartment, phone
)
SELECT
    'Иванов Иван Иванович',
    DATE '1995-05-15',
    c.city_id,
    s.street_id,
    '10',
    NULL,
    '25',
    '+79990000001'
FROM city c
JOIN street s ON s.city_id = c.city_id AND s.street_name = 'Тверская'
WHERE c.city_name = 'Москва'
  AND NOT EXISTS (
      SELECT 1 FROM reader r WHERE r.phone = '+79990000001'
  );

INSERT INTO app_user(login, password_hash, role, reader_id)
SELECT 'admin',
       'pbkdf2:sha256:600000$library_admin_salt$414df00b66479e4f31d8212cc565b3ad340461df612e3ac2393d0b720844bc71',
       'admin',
       NULL
WHERE NOT EXISTS (
    SELECT 1 FROM app_user WHERE login = 'admin'
);

INSERT INTO app_user(login, password_hash, role, reader_id)
SELECT 'reader',
       'pbkdf2:sha256:600000$library_reader_salt$6bac0128a828e7e182d385e9ebe5b15f3ef3e8cb06e5649e28bfdee02808e4de',
       'reader',
       r.reader_id
FROM reader r
WHERE r.phone = '+79990000001'
  AND NOT EXISTS (
      SELECT 1 FROM app_user WHERE login = 'reader'
  );

INSERT INTO subscription(
    reader_id, copy_id, issue_date, planned_return_date,
    extension_days, actual_return_date
)
SELECT r.reader_id, c.copy_id, DATE '2026-10-01', DATE '2026-10-15', 0, NULL
FROM reader r
JOIN copy c ON c.inventory_number = 'LIB-0003'
WHERE r.phone = '+79990000001'
  AND NOT EXISTS (
      SELECT 1
      FROM subscription s
      WHERE s.copy_id = c.copy_id
        AND s.actual_return_date IS NULL
  );

INSERT INTO subscription(
    reader_id, copy_id, issue_date, planned_return_date,
    extension_days, actual_return_date
)
SELECT r.reader_id, c.copy_id, DATE '2026-09-01', DATE '2026-09-15', 0, DATE '2026-09-14'
FROM reader r
JOIN copy c ON c.inventory_number = 'LIB-0004'
WHERE r.phone = '+79990000001'
  AND NOT EXISTS (
      SELECT 1
      FROM subscription s
      WHERE s.reader_id = r.reader_id
        AND s.copy_id = c.copy_id
        AND s.issue_date = DATE '2026-09-01'
  );
COMMIT;
