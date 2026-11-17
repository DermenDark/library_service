# Selenium UI tests

The browser tests use Selenium + Chrome/Chromium and the Page Object pattern. Each test gets its own uniquely named reader, administrator, book, copy, and reference records. Those records are removed after the test. The tests never write to the normal `library` database: the test database name must end in `_test`.

## 1. Install Python dependencies

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-test.txt
```

Run with Chrome or Chromium. Selenium Manager (included with Selenium 4) detects the browser and resolves/downloads its matching driver automatically; it can also manage a browser installation on supported systems. This requires network access on the first run. You do **not** normally download `chromedriver` manually. For a non-standard browser path, set `CHROME_BINARY`. In an offline environment, install the browser and matching ChromeDriver package and set `CHROMEDRIVER` to its executable path.

## 2. Start PostgreSQL

The Compose file publishes PostgreSQL on `127.0.0.1:5433` by default. Start only the database; the tests launch a dedicated Flask process on port 5001 themselves.

```bash
docker compose up -d db
```

If the database container was already running before the host-port mapping was added, recreate it (the named data volume is preserved):

```bash
docker compose up -d --force-recreate db
```

## 3. Run the UI tests

```bash
TEST_POSTGRES_DB=library_ui_test \
TEST_POSTGRES_USER=library \
TEST_POSTGRES_PASSWORD=12345 \
TEST_POSTGRES_HOST=127.0.0.1 \
TEST_POSTGRES_PORT=5433 \
pytest -m ui -v
```

The user configured for PostgreSQL must be allowed to create databases. The suite creates `library_ui_test` if it does not exist and initializes its schema/seed data. The test database is intentionally retained between runs; only per-test records are deleted.

To run against an already started test instance instead, set `UI_BASE_URL`, and make sure that Flask instance uses the **same** `TEST_POSTGRES_DB` database. In that mode pytest does not start its own Flask process.

## 4. Results and artifacts

- Selenium screenshots after failed test calls: `artifacts/ui_screenshots/`.
- Flask test-server log: `artifacts/ui_server.log`.
- Tests use `WebDriverWait` and expected conditions; no fixed pauses are used for page interactions.

Examples:

```bash
pytest -m ui -v
pytest -m ui -k favicon -v
pytest -m ui --tb=short
```
