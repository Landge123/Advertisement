# Local credentials

Run Compose from the repository root with an explicit environment file.

```powershell
docker compose --env-file .env -f infrastructure/docker-compose.yml config --quiet
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
```

For a new installation only, copy each .env.example beside itself as .env.
Use a password manager to generate independent random values. Use at least
48 random URL-safe characters for POSTGRES_PASSWORD and a different 64
for JWT_SECRET_KEY. Insert the database password into backend/.env's
DATABASE_URL using the format in the template. Compose uses the root
POSTGRES_PASSWORD to construct its internal connection URLs.

Generate MSG91_CREDENTIALS_ENCRYPTION_KEY once using Fernet.generate_key().
Store the ASCII key in a password manager with access restricted to operators.
Restore it with the database. Replacing it without migrating stored provider
credentials will make those credentials unreadable.

## Rotate a local Compose database password

1. Schedule downtime and save the previous password securely for rollback.
   Check for shell overrides of POSTGRES_PASSWORD and DATABASE_URL.
2. Stop API, worker and beat after draining active jobs. Keep PostgreSQL running.
3. From the root run
   `docker compose --env-file .env -f infrastructure/docker-compose.yml exec postgres psql -U edureach_admin -d edureach`.
   Run `\password edureach_admin` inside psql and enter the new password twice
   at the hidden prompts. Keep this session open for rollback.
4. Update root .env and backend/.env together. Editing POSTGRES_PASSWORD alone
   does not change a role in an existing database volume.
5. Verify a new TCP login with
   `docker compose --env-file .env -f infrastructure/docker-compose.yml exec postgres psql -h 127.0.0.1 -W -U edureach_admin -d edureach -c "SELECT 1"`.
   If verification fails, use the original session to reset the password,
   then restore both files. Close psql with `\q`.
6. Run the two Compose commands above, check service health with
   `docker compose --env-file .env -f infrastructure/docker-compose.yml ps`,
   and restart any host processes using the database.

To rotate JWT signing credentials, update JWT_SECRET_KEY in backend/.env
and recreate all API instances together. Existing tokens will require users
to sign in again. Avoid sharing expanded Compose output or local env backups.
