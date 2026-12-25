# Migrations

New schema changes are Alembic migrations in `yns-api/migrations/`. The `.sql`
files here are history: don't add to them.

The baseline, `0001`, is `../../yns-api/migrations/versions/0001_baseline.sql`.
`../cloudsql-schema.sql` is the current schema, so it also has the later
migrations. Files `002` and `003` are already in the baseline. `004` only fixes
data, so a new database doesn't need it. **The baseline has not been compared
with the live database.**

## Commands

From `yns-api/`. Alembic only reads `MIGRATION_DATABASE_URL`, never
`DATABASE_URL` or `.env`.

The example uses the local test database. Start it first, as described in
[local-development.md](../local-development.md#checks).

```bash
export MIGRATION_DATABASE_URL=postgresql+psycopg2://postgres:postgres@127.0.0.1:55432/postgres
.venv/bin/alembic current                        # where the database is
.venv/bin/alembic upgrade head                   # apply what is missing
.venv/bin/alembic revision -m "what changes"     # new, empty migration
```

## A database that already has the tables

**On hold** until staging is back and the live schema has been compared with
`0001_baseline.sql`, including whether `002`, `003` and `004` were applied.
Don't mark any existing database before then.

After that, mark it as being at the baseline; don't run the baseline on it:

```bash
.venv/bin/alembic stamp 0001
```

Stamping checks nothing, so the comparison is the only check.

## Writing a migration

Add new columns first, deploy code that uses them, and remove old columns in a
later release. The previous version of the app must keep working.
