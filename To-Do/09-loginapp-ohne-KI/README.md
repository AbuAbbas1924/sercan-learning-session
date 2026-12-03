# Login app learning project

New implementations are marked `# new`. Replaced implementations remain commented
under `# my old version` so they can be compared. Only uncommented code runs.

Use Python 3.14 and Docker Desktop with Linux containers. Run the shell commands
from this project directory in Git Bash.

1. In your local `.env`, set the database initialization settings and use the same
   credentials in `DATABASE_URL`.
2. Generate a signing key with `uv run python -c "import secrets; print(secrets.token_hex(32))"`
   and put the result in `JWT_KEY` in `.env`. Never commit `.env`.
3. Run `./script.sh run_db`, then `./script.sh build_dev` and `./script.sh run_dev`.
4. Open `http://localhost:8000/docs` (or use your configured `FA_PORT`).

Register at `POST /auth/register`, then log in at `POST /auth/login`. Copy the
returned access token into the **Authorize** dialog, without adding `Bearer`.
`GET /auth/me` returns the authenticated user's public information. Missing,
invalid, expired, or deleted-user credentials are rejected. Tokens last two minutes.

`/auth/users` and `/auth/users/{user_id}` remain public learning endpoints. Authentication
and administrator/owner permissions for these routes are separate future decisions.
Registration and login remain public. Invalid email format and empty passwords return
422; duplicate email registration returns 409. No automatic lowercase conversion of
the entire email address has been introduced for existing accounts.

`/test-db` now checks both session injection and database access. It returns 503 for
the database/connection failures it handles. `/test-session` is preserved as commented
history. `/test-env` only reads the harmless `ENV_TEST` value.

Changes to `.env` require recreating affected containers. Dependency and Dockerfile
changes require rebuilding the image and recreating the app container. Existing
database volumes keep their initialized users and credentials. `create_all()` creates
missing tables, but does not migrate existing ones. Preserve existing database data.

Run the isolated request checks with:

```bash
uv run python -m unittest discover -s tests -v
```

These checks use a test-only signing key and a fake database session. They do not
connect to PostgreSQL or Redis; test real registration and login through `/docs` too.

Redis is optional at this checkpoint. `./script.sh run_redis` starts the exercise
container, but the application does not yet use it for rate limits or token revocation.
Migrations, production hardening, and permissions are future steps.
