"""Configuración de la conexión a la base de datos (SQLAlchemy)."""
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./voy.db")

connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    # FastAPI puede atender peticiones desde más de un hilo
    connect_args["check_same_thread"] = False

engine = create_engine(DATABASE_URL, connect_args=connect_args)

# Activa FOREIGN KEYs en SQLite (por defecto vienen desactivadas)
if DATABASE_URL.startswith("sqlite"):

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
