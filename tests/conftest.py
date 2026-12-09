"""Fixtures de prueba: SQLite en memoria (no toca Neon ni voy.db)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Registra modelos en Base.metadata antes de create_all
import app.models.usuario_model  # noqa: F401
import app.models.espacio_model  # noqa: F401
import app.models.auditoria_usuario_model  # noqa: F401
import app.models.bicicleta_model  # noqa: F401
import app.models.reserva_model  # noqa: F401
import app.models.ingreso_model  # noqa: F401
import app.models.salida_model  # noqa: F401
import app.models.incidente_model  # noqa: F401
import app.models.nota_model  # noqa: F401
import app.models.password_reset_model  # noqa: F401

from app.database.connection import Base
from app.dependencies.database_dependency import get_db
from app.main import app as fastapi_app
from app.models.rol_model import Rol


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Cada test parte con el balde de /auth/* vacío (la IP de TestClient es única)."""
    from app.middlewares.rate_limit import limiter

    limiter.reset()
    yield


@pytest.fixture(autouse=True)
def _disable_email_deliverability_by_default(monkeypatch):
    """Sin DNS real ni SMTP en la suite (@example.com es special-use).

    Usa monkeypatch (no os.environ.setdefault) para no contaminar el shell
    que luego lanza start-voy.ps1.
    """
    monkeypatch.setenv("VOY_EMAIL_CHECK_DELIVERABILITY", "0")


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    for nombre in ("ciclista", "vigilante", "administrador"):
        session.add(Rol(nombre=nombre))
    session.commit()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def roles(db_session) -> dict[str, int]:
    return {r.nombre: r.id_rol for r in db_session.query(Rol).all()}
