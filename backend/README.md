# Advertisement
## Backend tests

Start Docker with Linux containers and install the backend dependencies in
the virtual environment. From the repository root run the following command.

```powershell
backend\.venv\Scripts\python.exe backend/scripts/run_tests.py -q
```

The runner starts a uniquely named Compose project with PostgreSQL 17 and
Redis 7 on random loopback ports. It applies Alembic migrations to a fresh
database, runs pytest from the backend directory and tears down that project.
Uploads use a temporary directory. Test settings skip the application .env file.

Pass pytest arguments after the script name to narrow the run, for example
`-q tests/test_campaigns_api.py`. Direct pytest runs without the runner
default to unavailable service ports for unit tests that need no database.
