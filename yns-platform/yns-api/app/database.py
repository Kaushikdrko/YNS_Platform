from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

if not settings.database_url:
    raise RuntimeError("DATABASE_URL is required to start the API.")

# The eval runner uses in-memory SQLite, whose pool takes no size.
_pool_size = (
    {}
    if make_url(settings.database_url).get_backend_name() == "sqlite"
    else {"pool_size": settings.db_pool_size, "max_overflow": settings.db_max_overflow}
)
engine = create_engine(settings.database_url, pool_pre_ping=True, **_pool_size)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
