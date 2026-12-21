import os
from collections.abc import Generator
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


class Base(DeclarativeBase):
    pass


def _database_url(
    value: str | None = None, environment: str | None = None
) -> URL | None:
    value = os.getenv("DATABASE_URL", "").strip() if value is None else value.strip()
    environment = (
        os.getenv("APP_ENV", "development").strip().lower()
        if environment is None
        else environment.strip().lower()
    )
    if not value:
        if environment not in {"development", "dev", "test"}:
            raise RuntimeError("DATABASE_URL must be configured outside development and test.")
        return None
    url = make_url(value)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if environment not in {"development", "dev", "test"} and (
        url.get_backend_name() != "postgresql"
        or url.query.get("sslmode") != "verify-full"
    ):
        raise RuntimeError(
            "Production DATABASE_URL must use PostgreSQL with sslmode=verify-full."
        )
    return url


_url = _database_url()
engine = create_engine(_url, pool_pre_ping=True) if _url else None
SessionLocal = (
    sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    if engine
    else None
)


def get_db() -> Generator[Session, None, None]:
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL must be configured before using database APIs.")
    with SessionLocal() as session:
        yield session
