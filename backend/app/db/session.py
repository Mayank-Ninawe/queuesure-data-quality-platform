
from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """
    Create the database engine only when it is first needed.

    This prevents application imports and unit tests from
    requiring an immediately valid database connection.
    """

    database_url = (settings.database_url or "").strip()

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is missing from the environment."
        )

    try:
        url = make_url(database_url)

    except ArgumentError as exc:
        raise RuntimeError(
            "DATABASE_URL is malformed. Check the Supabase "
            "connection string and password encoding."
        ) from exc

    # Use Psycopg 3 explicitly.
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")

    if url.drivername != "postgresql+psycopg":
        raise RuntimeError(
            "DATABASE_URL must use PostgreSQL with Psycopg 3."
        )

    if not all([
        url.host,
        url.username,
        url.password,
        url.database,
    ]):
        raise RuntimeError(
            "DATABASE_URL is incomplete. Check its username, "
            "password, host and database name."
        )

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_timeout=10,
        connect_args={
            "sslmode": "require",
        },
    )


def check_database_connection() -> bool:
    """Verify that PostgreSQL can execute a simple query."""

    with get_engine().connect() as connection:
        result = connection.execute(text("SELECT 1"))
        return result.scalar_one() == 1


def get_db() -> Generator[Session, None, None]:
    """Provide a database session to API endpoints."""

    session_factory = sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    db = session_factory()

    try:
        yield db

    finally:
        db.close()
