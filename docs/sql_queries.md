# SQL-запросы по манипуляции данными и журналированию

## INSERT

Добавление книги:

```sql
INSERT INTO book(
    book_name, publication_year, page_count, price,
    author_id, publisher_id, genre_id
)
VALUES (
    :book_name, :publication_year, :page_count, :price,
    :author_id, :publisher_id, :genre_id
)
RETURNING book_id;
```

Добавление экземпляра:

```sql
INSERT INTO copy(
    inventory_number, book_id, acquisition_date, condition
)
VALUES (
    :inventory_number, :book_id, :acquisition_date, :condition
)
RETURNING copy_id;
```

Добавление выдачи:

```sql
INSERT INTO subscription(
    reader_id, copy_id, issue_date, planned_return_date
)
VALUES (
    :reader_id, :copy_id, CURRENT_DATE, :planned_return_date
)
RETURNING subscription_id;
```

## UPDATE

Возврат книги:

```sql
UPDATE subscription
SET actual_return_date = CURRENT_DATE
WHERE subscription_id = :subscription_id
  AND reader_id = :reader_id
  AND actual_return_date IS NULL
RETURNING copy_id, actual_return_date;
```

Продление:

```sql
UPDATE subscription
SET extension_days = extension_days + :extra_days,
    planned_return_date = planned_return_date + (:extra_days * INTERVAL '1 day')
WHERE subscription_id = :subscription_id
  AND reader_id = :reader_id
  AND actual_return_date IS NULL
RETURNING planned_return_date;
```

## CRUD для книги

Изменение книги администратором:

```sql
UPDATE book
SET book_name = :book_name,
    publication_year = :publication_year,
    page_count = :page_count,
    price = :price,
    author_id = :author_id,
    publisher_id = :publisher_id,
    genre_id = :genre_id
WHERE book_id = :book_id
RETURNING book_id;
```

Удаление книги администратором:

```sql
DELETE FROM book
WHERE book_id = :book_id
  AND NOT EXISTS (
      SELECT 1
      FROM copy
      WHERE copy.book_id = :book_id
  )
RETURNING book_id;
```

В приложении перед удалением выполняется проверка наличия экземпляров. Книга с экземплярами не удаляется, чтобы не нарушать историю фонда и внешние ключи. Изменение книги доступно администратору через форму каталога. Каждое изменение и удаление записывается в `audit_log`.

## DELETE

Удаление физического экземпляра, если для него нет истории выдач:

```sql
DELETE FROM copy
WHERE copy_id = :copy_id
  AND NOT EXISTS (
      SELECT 1
      FROM subscription
      WHERE subscription.copy_id = :copy_id
  )
RETURNING copy_id;
```

Удаление связанных библиотечных сущностей ограничивается внешними ключами. Записи `audit_log` относятся к истории действий и в рабочем сценарии не удаляются.

## INSERT в журнал

```sql
INSERT INTO audit_log(
    user_id, action, entity_type, entity_id,
    details, ip_address
)
VALUES (
    :user_id, :action, :entity_type, :entity_id,
    CAST(:details AS jsonb), CAST(:ip_address AS inet)
);
```

## Просмотр журнала

Все последние события:

```sql
SELECT
    a.audit_id,
    a.occurred_at,
    u.login,
    r.full_name,
    a.action,
    a.entity_type,
    a.entity_id,
    a.details,
    a.ip_address
FROM audit_log a
LEFT JOIN app_user u ON u.user_id = a.user_id
LEFT JOIN reader r ON r.reader_id = u.reader_id
ORDER BY a.occurred_at DESC, a.audit_id DESC
LIMIT :limit;
```

События конкретного пользователя:

```sql
SELECT
    a.audit_id,
    a.occurred_at,
    a.action,
    a.entity_type,
    a.entity_id,
    a.details,
    a.ip_address
FROM audit_log a
WHERE a.user_id = :user_id
ORDER BY a.occurred_at DESC, a.audit_id DESC
LIMIT :limit;
```

События за период:

```sql
SELECT
    a.audit_id,
    a.occurred_at,
    a.action,
    a.entity_type,
    a.entity_id,
    a.details,
    a.ip_address
FROM audit_log a
WHERE a.occurred_at >= :date_from::date
  AND a.occurred_at < (:date_to::date + INTERVAL '1 day')
ORDER BY a.occurred_at DESC, a.audit_id DESC;
```

Сводка по действиям:

```sql
SELECT action, COUNT(*) AS event_count
FROM audit_log
GROUP BY action
ORDER BY action;
```
