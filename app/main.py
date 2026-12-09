import os

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.auth import auth_routes
from app.middlewares.rate_limit import limiter
from app.middlewares.request_middleware import RequestMiddleware
from app.models import (  # noqa: F401
    auditoria_usuario_model,
    bicicleta_model,
    espacio_model,
    incidente_model,
    ingreso_model,
    nota_model,
    password_reset_model,
    reserva_model,
    rol_model,
    salida_model,
    usuario_model,
)
from app.routes import (
    bicicleta_routes,
    espacio_routes,
    incidente_routes,
    ingreso_routes,
    nota_routes,
    reporte_routes,
    reserva_routes,
    rol_routes,
    salida_routes,
    usuario_routes,
)

load_dotenv()

_DEFAULT_CORS = (
    "https://voy-web-pi.vercel.app,"
    "http://localhost:4200,"
    "http://127.0.0.1:4200,"
    "http://localhost:5173,"
    "http://localhost:3000"
)


def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", _DEFAULT_CORS)
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    # allow_credentials=True: un * haría que el navegador refleje cualquier origen.
    if any(origin == "*" for origin in origins):
        raise RuntimeError(
            "CORS_ORIGINS no puede ser '*' cuando las credenciales están permitidas."
        )
    return origins


# Entrypoint Vercel: `app/main.py` exporta `app` (también `tool.vercel.entrypoint`).
# Local: `uv run uvicorn app.main:app --reload`
app = FastAPI(
    title="VOY API",
    description="API REST para la gestión de parqueaderos de bicicletas (Medellín).",
    version="v1.0.1-pm1",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(RequestMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router)
app.include_router(rol_routes.router)
app.include_router(usuario_routes.router)
app.include_router(espacio_routes.router)
app.include_router(bicicleta_routes.router)
app.include_router(ingreso_routes.router)
app.include_router(salida_routes.router)
app.include_router(reserva_routes.router)
app.include_router(incidente_routes.router)
app.include_router(nota_routes.router)
app.include_router(reporte_routes.router)


@app.on_event("startup")
def seed_datos_basicos() -> None:
    """Roles base + espacios de ejemplo si la BD está vacía."""
    from app.database.connection import SessionLocal
    from app.models.espacio_model import Espacio
    from app.models.rol_model import Rol

    db = SessionLocal()
    try:
        for nombre in ("ciclista", "vigilante", "administrador"):
            if db.query(Rol).filter(Rol.nombre == nombre).first() is None:
                db.add(Rol(nombre=nombre))
        if db.query(Espacio).count() == 0:
            for codigo in ("A-01", "A-02", "A-03", "B-01", "B-02"):
                db.add(Espacio(codigo=codigo, estado="libre", activo=True))
        db.commit()
    finally:
        db.close()


@app.get("/")
@limiter.limit("60/minute")
def read_root(request: Request):
    return {"message": "Bienvenido a VOY API"}
