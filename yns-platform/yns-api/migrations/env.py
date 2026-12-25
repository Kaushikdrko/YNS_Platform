"""Alembic environment.

The database URL must be given explicitly. This file imports nothing from
``app``: ``app.config`` loads ``.env``, whose DATABASE_URL is the staging
database.
"""

import logging
import os

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

config = context.config

# sqlalchemy.url is set only by code, such as the tests.
url = config.get_main_option("sqlalchemy.url") or os.getenv("MIGRATION_DATABASE_URL")
if not url:
    raise SystemExit(
        "Set MIGRATION_DATABASE_URL to the database to migrate. "
        "DATABASE_URL and .env are ignored on purpose."
    )

if config.cmd_opts is not None:  # run from the command line
    logging.basicConfig(level=logging.INFO, format="%(message)s")

if context.is_offline_mode():
    context.configure(url=url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
