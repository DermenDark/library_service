from pathlib import Path

from .connection import db_cursor

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "init.sql"
SEED_PATH = Path(__file__).resolve().parent.parent / "sql" / "seed.sql"

MIGRATION_SQL = """
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS audit_log (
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

ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS entity_type VARCHAR(50);
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS entity_id BIGINT;
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS details JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS ip_address INET;
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP;

CREATE INDEX IF NOT EXISTS idx_publisher_city_id ON publisher(city_id);
CREATE INDEX IF NOT EXISTS idx_book_author_id ON book(author_id);
CREATE INDEX IF NOT EXISTS idx_book_publisher_id ON book(publisher_id);
CREATE INDEX IF NOT EXISTS idx_book_genre_id ON book(genre_id);
CREATE INDEX IF NOT EXISTS idx_copy_book_id ON copy(book_id);
CREATE INDEX IF NOT EXISTS idx_subscription_reader_id ON subscription(reader_id);
CREATE INDEX IF NOT EXISTS idx_subscription_copy_id ON subscription(copy_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_subscription_copy
    ON subscription(copy_id)
    WHERE actual_return_date IS NULL;
CREATE INDEX IF NOT EXISTS idx_audit_log_occurred_at
    ON audit_log(occurred_at DESC, audit_id DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_user_occurred_at
    ON audit_log(user_id, occurred_at DESC, audit_id DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_action_occurred_at
    ON audit_log(action, occurred_at DESC, audit_id DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_entity
    ON audit_log(entity_type, entity_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_book_name_trgm
    ON book USING GIN (book_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_author_name_trgm
    ON author USING GIN (author_name gin_trgm_ops);
"""


def schema_exists() -> bool:
    with db_cursor() as cur:
        cur.execute("SELECT to_regclass('public.app_user')")
        return cur.fetchone()[0] is not None


def init_database() -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with db_cursor(commit=True) as cur:
        cur.execute(sql)


def migrate_database() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(MIGRATION_SQL)


def seed_database() -> None:
    if not schema_exists():
        init_database()
    migrate_database()
    sql = SEED_PATH.read_text(encoding="utf-8")
    with db_cursor(commit=True) as cur:
        cur.execute(sql)
