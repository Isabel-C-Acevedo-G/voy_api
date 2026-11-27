"""Configuración de la conexión a la base de datos (SQLAlchemy)."""
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

_DEFAULT_SQLITE_URL = "sqlite:///./voy.db"


def resolve_database_url(raw: str | None = None) -> str:
    """Resuelve DATABASE_URL para SQLite local o Postgres (Neon).

    - Ausente / vacío / `sqlite…` → SQLite local (`./voy.db` por defecto).
    - `postgres://` o `postgresql://` → `postgresql+psycopg://` (driver psycopg3).
    - URLs que ya traen `+psycopg` / `+asyncpg` se respetan.
    """
    url = (raw if raw is not None else os.getenv("DATABASE_URL", "")).strip()
    if not url or url.startswith("sqlite"):
        return url or _DEFAULT_SQLITE_URL

    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]

    if url.startswith("postgresql://") and "+psycopg" not in url.split("://", 1)[0]:
        url = "postgresql+psycopg://" + url[len("postgresql://") :]

    return url


DATABASE_URL = resolve_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

connect_args: dict = {}
engine_kwargs: dict = {"pool_pre_ping": True}

if IS_SQLITE:
    # FastAPI puede atender peticiones desde más de un hilo
    connect_args["check_same_thread"] = False
else:
    # Serverless (Vercel) + Neon scale-to-zero: sin pool persistente entre invocaciones
    from sqlalchemy.pool import NullPool

    engine_kwargs["poolclass"] = NullPool

engine = create_engine(DATABASE_URL, connect_args=connect_args, **engine_kwargs)

# Activa FOREIGN KEYs en SQLite (por defecto vienen desactivadas)
if IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base declarativa: todos los modelos ORM heredan de esta clase."""

    pass


@event.listens_for(Base, "load", propagate=True)
def _attach_utc_to_naive_datetimes(target: object, _context: object) -> None:
    """SQLite pierde tzinfo; las escrituras VOY son UTC → rehidratar como UTC aware.

    Así Pydantic/FastAPI serializan con Z y el front no interpreta naive como local
    (p. ej. America/Bogota +5 h en “Quedan ~N min”).
    En Postgres con DateTime(timezone=True) los valores ya suelen venir aware.
    """
    mapper = getattr(target, "__mapper__", None)
    if mapper is None:
        return
    for attr in mapper.column_attrs:
        col = attr.columns[0]
        if not isinstance(col.type, DateTime):
            continue
        value = getattr(target, attr.key, None)
        if isinstance(value, datetime) and value.tzinfo is None:
            setattr(target, attr.key, value.replace(tzinfo=timezone.utc))
