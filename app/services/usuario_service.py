"""Lógica de negocio del recurso usuarios."""
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.security import create_access_token, get_password_hash, verify_password
from app.models.auditoria_usuario_model import AuditoriaUsuario
from app.models.rol_model import Rol
from app.models.usuario_model import Usuario
from app.schemas.auditoria_schema import UsuarioAdminUpdate
from app.schemas.auth_schema import UsuarioAltaCiclista
from app.schemas.usuario_schema import EstadoUsuario, UsuarioCreate, UsuarioUpdate
from app.services import rol_service
from app.services.correo_validation import normalize_correo, validate_correo_registrable


def _normalize_correo(value: str) -> str:
    return normalize_correo(value)


def _rol_nombre(db: Session, id_rol: int) -> str:
    rol = rol_service.get_rol(db, id_rol)
    return rol.nombre if rol else "desconocido"


def list_usuarios(
    db: Session,
    estado: EstadoUsuario | None = None,
    id_rol: int | None = None,
) -> list[Usuario]:
    query = db.query(Usuario)
    if estado is not None:
        query = query.filter(Usuario.estado == estado.value)
    if id_rol is not None:
        query = query.filter(Usuario.id_rol == id_rol)
    return query.order_by(Usuario.id_usuario).all()


def get_usuario(db: Session, id_usuario: int) -> Usuario | None:
    return db.query(Usuario).filter(Usuario.id_usuario == id_usuario).first()


def get_usuario_or_404(db: Session, id_usuario: int) -> Usuario:
    usuario = get_usuario(db, id_usuario)
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado",
        )
    return usuario


def create_usuario(db: Session, data: UsuarioCreate) -> Usuario:
    if rol_service.get_rol(db, data.id_rol) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="idRol no existe en la colección roles",
        )

    correo = _normalize_correo(str(data.correo))
    if db.query(Usuario).filter(func.lower(Usuario.correo) == correo).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario con ese correo",
        )
    if db.query(Usuario).filter(Usuario.documento == data.documento).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario con ese documento",
        )

    usuario = Usuario(
        nombre=data.nombre,
        tipo_documento=data.tipo_documento.value,
        documento=data.documento,
        correo=correo,
        telefono=data.telefono,
        clave_hash="",  # sin login; usar POST /auth/register
        id_rol=data.id_rol,
        estado=data.estado.value,
        acepta_tratamiento_datos=data.acepta_tratamiento_datos,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def crear_ciclista_staff(db: Session, data: UsuarioAltaCiclista, *, creado_por: int) -> Usuario:
    """Alta de un ciclista. Un idRol distinto de ciclista no crea el usuario."""
    ciclista = db.query(Rol).filter(Rol.nombre == "ciclista").first()
    if ciclista is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No existe el rol ciclista",
        )
    if data.id_rol is not None and data.id_rol != ciclista.id_rol:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puedes crear usuarios con rol ciclista",
        )

    correo = validate_correo_registrable(str(data.correo))
    documento = data.documento.strip()
    if db.query(Usuario).filter(func.lower(Usuario.correo) == correo).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Correo ya registrado")
    if db.query(Usuario).filter(Usuario.documento == documento).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Documento ya registrado")

    usuario = Usuario(
        nombre=data.nombre.strip(),
        tipo_documento=data.tipo_documento.value,
        documento=documento,
        correo=correo,
        telefono=data.telefono,
        clave_hash=get_password_hash(data.clave.strip()),
        id_rol=ciclista.id_rol,
        estado="activo",
        acepta_tratamiento_datos=data.acepta_tratamiento_datos,
        creado_por=creado_por,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def update_usuario(
    db: Session,
    id_usuario: int,
    data: UsuarioUpdate,
    *,
    actor: Usuario,
) -> tuple[Usuario, str | None, str | None]:
    """Actualiza perfil. Devuelve (usuario, access_token|None, rol|None).

    - Solo el dueño puede cambiar correo (con claveActual).
    - No toca idRol ni estado (no están en el schema).
    """
    usuario = get_usuario_or_404(db, id_usuario)
    cambios = data.model_dump(exclude_unset=True)
    nuevo_token: str | None = None
    rol_nombre: str | None = None

    # Defensa: nunca aplicar privilegios por este endpoint.
    cambios.pop("id_rol", None)
    cambios.pop("estado", None)
    clave_actual = cambios.pop("clave_actual", None)

    if "correo" in cambios and cambios["correo"] is not None:
        # Misma validación deliverability que el registro (422 EMAIL_INVALID).
        nuevo_correo = validate_correo_registrable(str(cambios["correo"]))
        actual_correo = _normalize_correo(usuario.correo)
        if nuevo_correo != actual_correo:
            if actor.id_usuario != id_usuario:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Solo puedes cambiar tu propio correo",
                )
            if not clave_actual or not verify_password(clave_actual, usuario.clave_hash):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Clave actual incorrecta",
                )
            otro = (
                db.query(Usuario)
                .filter(
                    func.lower(Usuario.correo) == nuevo_correo,
                    Usuario.id_usuario != id_usuario,
                )
                .first()
            )
            if otro is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Ya existe un usuario con ese correo",
                )
            cambios["correo"] = nuevo_correo
            rol_nombre = _rol_nombre(db, usuario.id_rol)
            nuevo_token = create_access_token(
                {"sub": nuevo_correo, "rol": rol_nombre, "uid": usuario.id_usuario}
            )
        else:
            cambios.pop("correo", None)

    if "telefono" in cambios and cambios["telefono"] == "":
        cambios["telefono"] = None

    for campo, valor in cambios.items():
        setattr(usuario, campo, valor)

    usuario.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    db.refresh(usuario)
    return usuario, nuevo_token, rol_nombre


def admin_cambiar_usuario(db: Session, id_usuario: int, data: UsuarioAdminUpdate) -> Usuario:
    """RF-009 / RN-008: cambio de estado o rol con motivo en auditoría."""
    if data.nuevo_estado is None and data.nuevo_rol is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debe indicar nuevoEstado y/o nuevoRol",
        )

    usuario = get_usuario_or_404(db, id_usuario)
    get_usuario_or_404(db, data.id_administrador)

    if data.nuevo_rol is not None and rol_service.get_rol(db, data.nuevo_rol) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="nuevoRol no existe en la colección roles",
        )

    ahora = datetime.now(timezone.utc)
    nuevo_estado_val = data.nuevo_estado.value if data.nuevo_estado else None
    if data.nuevo_estado is not None:
        usuario.estado = data.nuevo_estado.value
    if data.nuevo_rol is not None:
        usuario.id_rol = data.nuevo_rol
    usuario.actualizado_en = ahora

    auditoria = AuditoriaUsuario(
        id_usuario=id_usuario,
        nuevo_estado=nuevo_estado_val,
        nuevo_rol=data.nuevo_rol,
        id_administrador=data.id_administrador,
        fecha_cambio=ahora,
        motivo=data.motivo,
    )
    db.add(auditoria)
    db.commit()
    db.refresh(usuario)
    return usuario
