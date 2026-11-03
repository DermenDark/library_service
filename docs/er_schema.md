# ER-структура Library Service

## ER-схема

```mermaid
erDiagram
    CITY ||--o{ STREET : contains
    CITY ||--o{ PUBLISHER : hosts
    CITY ||--o{ READER : registers
    AUTHOR ||--o{ BOOK : writes
    PUBLISHER ||--o{ BOOK : publishes
    GENRE ||--o{ BOOK : classifies
    BOOK ||--o{ COPY : has
    READER ||--o{ SUBSCRIPTION : receives
    COPY ||--o{ SUBSCRIPTION : issued
    READER ||--o| APP_USER : authenticates
    APP_USER ||--o{ AUDIT_LOG : generates

    CITY {
        bigint city_id PK
        varchar city_name UK
    }
    STREET {
        bigint street_id PK
        bigint city_id FK
        varchar street_name
    }
    AUTHOR {
        bigint author_id PK
        varchar author_name
        varchar coauthors
    }
    PUBLISHER {
        bigint publisher_id PK
        bigint city_id FK
        varchar publisher_name
    }
    GENRE {
        bigint genre_id PK
        varchar genre_name UK
    }
    BOOK {
        bigint book_id PK
        varchar book_name
        integer publication_year
        integer page_count
        numeric price
        bigint author_id FK
        bigint publisher_id FK
        bigint genre_id FK
    }
    READER {
        bigint reader_id PK
        varchar full_name
        date birth_date
        date registration_date
        bigint city_id FK
        bigint street_id FK
        varchar house
        varchar building
        varchar apartment
        varchar phone UK
    }
    COPY {
        bigint copy_id PK
        varchar inventory_number UK
        bigint book_id FK
        date acquisition_date
        varchar condition
    }
    SUBSCRIPTION {
        bigint subscription_id PK
        bigint reader_id FK
        bigint copy_id FK
        date issue_date
        date planned_return_date
        integer extension_days
        date actual_return_date
    }
    APP_USER {
        bigint user_id PK
        varchar login UK
        varchar password_hash
        varchar role
        bigint reader_id FK
    }
    AUDIT_LOG {
        bigint audit_id PK
        bigint user_id FK
        varchar action
        varchar entity_type
        bigint entity_id
        jsonb details
        inet ip_address
        timestamptz occurred_at
    }
```

## Информационные сущности

| Сущность | Назначение |
|---|---|
| `city` | Справочник городов. |
| `street` | Улицы с привязкой к городу. |
| `author` | Авторы книг и дополнительные соавторы. |
| `publisher` | Издательства с привязкой к городу. |
| `genre` | Справочник жанров. |
| `book` | Библиографическое описание книги. |
| `reader` | Персональные и адресные данные читателя. |
| `copy` | Физический экземпляр книги и его инвентарный номер. |
| `subscription` | Факт выдачи экземпляра читателю. |
| `app_user` | Учётные записи пользователей приложения и роли. |
| `audit_log` | Журнал действий пользователей и результатов операций. |

## Ключевые связи

`book` связан с автором, издательством и жанром отношением многие-к-одному.

`copy` связан с книгой отношением многие-к-одному.

`subscription` связывает читателя и физический экземпляр книги.

`app_user.reader_id` позволяет связать учётную запись читателя с сущностью `reader`. У администратора эта связь отсутствует.

`audit_log.user_id` связывает событие с учётной записью. Для неуспешного входа пользователь может быть неизвестен, поэтому `user_id` допускает `NULL`.

Внешние ключи и ограничения обеспечивают ссылочную целостность.
