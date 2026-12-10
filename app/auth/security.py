"""Utilidades de seguridad: hash de contraseñas (passlib) y tokens JWT."""
import os
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from jose import JWTError, jwt
from passlib.context import CryptContext

load_dotenv()

# Solo local y pytest. Fuera de eso, sin SECRET_KEY la API no importa (no arranca).
_DEV_SECRET = "clave-insegura-solo-desarrollo"
_ENTORNOS_LOCALES = frozenset({"local", "dev", "development", "test"})
_ENTORNOS_REMOTOS = frozenset({"production", "prod", "staging", "preview"})


def entorno_permite_secreto_de_desarrollo() -> bool:
    """True en local o bajo pytest. VOY_FORCE_SECRET_CHECK=1 ignora el atajo de pytest."""
    if os.getenv("VOY_FORCE_SECRET_CHECK") != "1":
        if "pytest" in sys.modules or os.getenv("PYTEST_CURRENT_TEST"):
            return True
    if os.getenv("VERCEL") or os.getenv("VERCEL_ENV"):
        return False
    nombre = (
        os.getenv("ENVIRONMENT")
        or os.getenv("APP_ENV")
        or os.getenv("VOY_ENV")
        or os.getenv("ENV")
        or "local"
    ).strip().lower()
    if nombre in _ENTORNOS_REMOTOS:
        return False
    return nombre in _ENTORNOS_LOCALES


def resolve_secret_key() -> str:
    raw = os.getenv("SECRET_KEY")
    if raw is not None and raw.strip():
        return raw.strip()
    if entorno_permite_secreto_de_desarrollo():
        return _DEV_SECRET
    raise RuntimeError("Falta SECRET_KEY. La API no arranca fuera del entorno local.")


SECRET_KEY = resolve_secret_key()
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    return pwd_context.verify(plain_password, hashed_password)


# Cada rol firma una audiencia distinta. El valor viaja dentro del JWT
# y no se acepta un token de un rol en una cuenta de otro.
AUDIENCE_POR_ROL = {
    "ciclista": "voy-ciclista",
    "vigilante": "voy-vigilante",
    "administrador": "voy-administrador",
}


def create_access_token(data: dict) -> str:
    rol = data.get("rol")
    audiencia = AUDIENCE_POR_ROL.get(str(rol))
    if audiencia is None:
        raise ValueError("El token de acceso exige un rol conocido")
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"aud": audiencia, "exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        # La audiencia se compara después con el rol real de la cuenta.
        return jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"verify_aud": False},
        )
    except JWTError:
        return None


def token_pertenece_al_rol(payload: dict, rol_actual: str) -> bool:
    """El token solo sirve si su rol y su audiencia son los de la cuenta ahora."""
    audiencia = AUDIENCE_POR_ROL.get(rol_actual)
    if audiencia is None:
        return False
    return payload.get("rol") == rol_actual and payload.get("aud") == audiencia
