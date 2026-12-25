
import os

# Allow Starlette TestClient requests during automated tests.
# This overrides the local .env value only for the pytest process.
os.environ["TRUSTED_HOSTS"] = (
    "testserver,localhost,127.0.0.1,your-api-domain.com"
)
