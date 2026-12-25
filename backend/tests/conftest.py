import os
import secrets
from urllib.parse import urlsplit

import pytest

# Set these before test collection imports the application and creates engines.
if os.getenv("APP_ENV") != "testing":
    # Pure unit tests can still run without Docker. No application endpoints.
    os.environ.update(
        APP_ENV="testing",
        DATABASE_URL="postgresql+psycopg://test_runner@127.0.0.1:1/edureach_test",
        REDIS_URL="redis://127.0.0.1:1/0",
        JWT_SECRET_KEY=secrets.token_hex(48),
        MSG91_CREDENTIALS_ENCRYPTION_KEY="",
        MSG91_AUTHKEY="",
        MSG91_INTEGRATED_NUMBER="",
    )

db = urlsplit(os.getenv("DATABASE_URL", ""))
cache = urlsplit(os.getenv("REDIS_URL", ""))
if not (
    db.scheme == "postgresql+psycopg"
    and db.username == "test_runner"
    and db.path == "/edureach_test"
    and cache.scheme == "redis"
    and cache.path == "/0"
    and all(
        u.hostname == "127.0.0.1" and u.port and u.port not in (5432, 6379)
        and not u.query and not u.fragment for u in (db, cache)
    )
):
    raise pytest.UsageError("Unsafe test services. Run python scripts/run_tests.py")

os.environ["TRUSTED_HOSTS"] = "testserver,localhost,127.0.0.1,your-api-domain.com"
