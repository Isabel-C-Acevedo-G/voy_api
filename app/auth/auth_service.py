"""Lógica de negocio de autenticación."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.models.rol_model import Rol
from app.models.usuario_model import Usuario
from app.schemas.auth_schema import TokenResponse, UsuarioRegister
from app.services import rol_service
from app.services.correo_validation import normalize_correo, validate_correo_registrable


def _rol_nombre(db: Session, id_rol: int) -> str:
    rol = rol_service.get_rol(db, id_rol)
    return rol.nombre if rol else "desconocido"


def _id_rol_ciclista(db: Session) -> int:
    """Resuelve el rol ciclista por nombre en el servidor (nunca por id del cliente)."""
    ciclista = db.query(Rol).filter(Rol.nombre == "ciclista").first()
    if ciclista is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No existe el rol ciclista; créalo antes de registrarte",
        )
    return ciclista.id_rol


def _normalize_documento(value: str) -> str:
    return value.strip()


def register_usuario(db: Session, data: UsuarioRegister) -> Usuario:
    # Deliverability + lowercase/trim; 422 EMAIL_INVALID si el dominio no sirve.
    correo = validate_correo_registrable(str(data.correo))
    documento = _normalize_documento(data.documento)
    clave = data.clave.strip()

    if db.query(Usuario).filter(func.lower(Usuario.correo) == correo).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Correo ya registrado")
    if db.query(Usuario).filter(Usuario.documento == documento).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Documento ya registrado")

    # Registro público siempre ciclista; cualquier idRol del body se ignora (no está en el schema).
    id_rol = _id_rol_ciclista(db)

    usuario = Usuario(
        nombre=data.nombre.strip(),
        tipo_documento=data.tipo_documento.value,
        documento=documento,
        correo=correo,
        telefono=data.telefono.strip() if data.telefono else None,
        clave_hash=get_password_hash(clave),
        id_rol=id_rol,
        estado="activo",
        acepta_tratamiento_datos=data.acepta_tratamiento_datos,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def authenticate_usuario(db: Session, username: str, password: str) -> Usuario:
    """username = correo o documento (correo case-insensitive)."""
    raw = username.strip()
    password = password.strip()
    correo = normalize_correo(raw)
    documento = _normalize_documento(raw)

    # Comparar correo con lower() para no excluir legados guardados con mayúsculas.
    usuario = (
        db.query(Usuario)
        .filter((func.lower(Usuario.correo) == correo) | (Usuario.documento == documento))
        .first()
    )
    if usuario is None or not verify_password(password, usuario.clave_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if usuario.estado != "activo":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuario inactivo")
    return usuario


def build_token_response(db: Session, usuario: Usuario) -> TokenResponse:
    rol = _rol_nombre(db, usuario.id_rol)
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    token = create_access_token({"sub": usuario.correo, "rol": rol, "uid": usuario.id_usuario})
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        rol=rol,
        expira_en=expire,
    )
