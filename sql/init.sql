BEGIN;

CREATE TABLE city (
    city_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    city_name   VARCHAR(150) NOT NULL,
    CONSTRAINT uq_city_name UNIQUE (city_name)
);

CREATE TABLE IF NOT EXISTS street(
    street_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    city_id     BIGINT NOT NULL,
    street_name VARCHAR(200) NOT NULL,
    CONSTRAINT fk_street_city
        FOREIGN KEY (city_id)
        REFERENCES city(city_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT uq_street_city_name
        UNIQUE (city_id, street_name),
    CONSTRAINT uq_street_city_id
        UNIQUE (city_id, street_id)
);

CREATE TABLE author (
    author_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    author_name VARCHAR(200) NOT NULL,
    coauthors   VARCHAR(500)
);

CREATE TABLE publisher (
    publisher_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    city_id        BIGINT NOT NULL,
    publisher_name VARCHAR(200) NOT NULL,
    CONSTRAINT fk_publisher_city
        FOREIGN KEY (city_id)
        REFERENCES city(city_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT uq_publisher_city_name
        UNIQUE (city_id, publisher_name)
);

CREATE TABLE genre (
    genre_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    genre_name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE book (
    book_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    book_name        VARCHAR(300) NOT NULL,
    publication_year INTEGER,
    page_count       INTEGER,
    price            NUMERIC(12, 2),
    author_id        BIGINT NOT NULL,
    publisher_id     BIGINT NOT NULL,
    genre_id         BIGINT NOT NULL,
    CONSTRAINT fk_book_author
        FOREIGN KEY (author_id)
        REFERENCES author(author_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_book_publisher
        FOREIGN KEY (publisher_id)
        REFERENCES publisher(publisher_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_book_genre
        FOREIGN KEY (genre_id)
        REFERENCES genre(genre_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT chk_book_year
        CHECK (publication_year IS NULL OR publication_year BETWEEN 1000 AND 2100),
    CONSTRAINT chk_book_pages
        CHECK (page_count IS NULL OR page_count > 0),
    CONSTRAINT chk_book_price
        CHECK (price IS NULL OR price >= 0)
);

CREATE TABLE reader (
    reader_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name        VARCHAR(300) NOT NULL,
    birth_date       DATE,
    registration_date DATE NOT NULL DEFAULT CURRENT_DATE,
    city_id          BIGINT NOT NULL,
    street_id        BIGINT NOT NULL,
    house            VARCHAR(20) NOT NULL,
    building         VARCHAR(20),
    apartment        VARCHAR(20),
    phone            VARCHAR(30),
    CONSTRAINT fk_reader_city
        FOREIGN KEY (city_id)
        REFERENCES city(city_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_reader_street
        FOREIGN KEY (city_id, street_id)
        REFERENCES street(city_id, street_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT uq_reader_phone UNIQUE (phone),
    CONSTRAINT chk_reader_birth_date
        CHECK (birth_date IS NULL OR birth_date >= DATE '1900-01-01'),
    CONSTRAINT chk_reader_registration_date
        CHECK (registration_date >= DATE '2000-01-01')
);

CREATE TABLE copy (
    copy_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    inventory_number VARCHAR(100) NOT NULL UNIQUE,
    book_id          BIGINT NOT NULL,
    acquisition_date DATE NOT NULL,
    condition        VARCHAR(100) NOT NULL,
    CONSTRAINT fk_copy_book
        FOREIGN KEY (book_id)
        REFERENCES book(book_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
);

CREATE TABLE subscription (
    subscription_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reader_id           BIGINT NOT NULL,
    copy_id             BIGINT NOT NULL,
    issue_date          DATE NOT NULL,
    planned_return_date DATE NOT NULL,
    extension_days      INTEGER NOT NULL DEFAULT 0,
    actual_return_date  DATE,
    CONSTRAINT fk_subscription_reader
        FOREIGN KEY (reader_id)
        REFERENCES reader(reader_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_subscription_copy
        FOREIGN KEY (copy_id)
        REFERENCES copy(copy_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT chk_subscription_extension
        CHECK (extension_days >= 0),
    CONSTRAINT chk_subscription_dates
        CHECK (planned_return_date >= issue_date),
    CONSTRAINT chk_subscription_actual_return
        CHECK (actual_return_date IS NULL OR actual_return_date >= issue_date)
);

CREATE TABLE app_user (
    user_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    login         VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20) NOT NULL,
    reader_id     BIGINT,
    CONSTRAINT chk_app_user_role CHECK (role IN ('reader', 'admin')),
    CONSTRAINT fk_app_user_reader
        FOREIGN KEY (reader_id)
        REFERENCES reader(reader_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT uq_app_user_reader UNIQUE (reader_id)
);

CREATE TABLE audit_log (
    audit_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      BIGINT,
    action       VARCHAR(50) NOT NULL,
    entity_type  VARCHAR(50),
    entity_id    BIGINT,
    details      JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address   INET,
    occurred_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_log_user
        FOREIGN KEY (user_id)
        REFERENCES app_user(user_id)
        ON UPDATE CASCADE
        ON DELETE SET NULL
);

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX idx_publisher_city_id ON publisher(city_id);
CREATE INDEX idx_book_author_id ON book(author_id);
CREATE INDEX idx_book_publisher_id ON book(publisher_id);
CREATE INDEX idx_book_genre_id ON book(genre_id);
CREATE INDEX idx_copy_book_id ON copy(book_id);
CREATE INDEX idx_subscription_reader_id ON subscription(reader_id);
CREATE INDEX idx_subscription_copy_id ON subscription(copy_id);
CREATE UNIQUE INDEX uq_active_subscription_copy
    ON subscription(copy_id)
    WHERE actual_return_date IS NULL;

CREATE INDEX idx_audit_log_occurred_at
    ON audit_log(occurred_at DESC, audit_id DESC);
CREATE INDEX idx_audit_log_user_occurred_at
    ON audit_log(user_id, occurred_at DESC, audit_id DESC);
CREATE INDEX idx_audit_log_action_occurred_at
    ON audit_log(action, occurred_at DESC, audit_id DESC);
CREATE INDEX idx_audit_log_entity
    ON audit_log(entity_type, entity_id, occurred_at DESC);
CREATE INDEX idx_book_name_trgm
    ON book USING GIN (book_name gin_trgm_ops);
CREATE INDEX idx_author_name_trgm
    ON author USING GIN (author_name gin_trgm_ops);

COMMIT;
