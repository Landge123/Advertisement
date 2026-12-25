# Advertisement

## Continuous integration

The [CI workflow](.github/workflows/ci.yml) runs on pushes, pull requests and
manual runs. Both jobs run independently on Ubuntu. No application secrets
or deployment credentials are required.

- **Backend tests** use Python 3.11 and Docker Compose. The
  [test runner](backend/README.md#backend-tests) migrates a fresh PostgreSQL
  database, runs pytest and removes the test services.
- **Frontend lint and build** uses Node.js 24. To reproduce it locally, run
  `npm ci`, `npm run lint` and `npm run build` in `frontend/`.
