"""Endpoints del recurso usuarios."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.dependencies.auth_dependency import (
    get_current_active_user,
    require_admin,
    require_admin_o_vigilante,
)
from app.dependencies.database_dependency import get_db
from app.models.usuario_model import Usuario
from app.schemas.auditoria_schema import UsuarioAdminUpdate
from app.schemas.auth_schema import UsuarioAltaCiclista
from app.schemas.usuario_schema import (
    EstadoUsuario,
    UsuarioResponse,
    UsuarioUpdate,
    UsuarioUpdateResponse,
)
from app.services import rol_service, usuario_service

router = APIRouter(prefix="/usuarios", tags=["usuarios"])


def _es_admin(db: Session, user: Usuario) -> bool:
    rol = rol_service.get_rol(db, user.id_rol)
    return bool(rol and rol.nombre == "administrador")


@router.get("", response_model=list[UsuarioResponse], response_model_by_alias=True)
def listar_usuarios(
    estado: EstadoUsuario | None = None,
    idRol: int | None = None,
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_admin_o_vigilante),
):
    """Listado de staff. El vigilante lo usa al registrar un incidente."""
    return usuario_service.list_usuarios(db, estado=estado, id_rol=idRol)


@router.get("/{idUsuario}", response_model=UsuarioResponse, response_model_by_alias=True)
def obtener_usuario(
    idUsuario: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    if current_user.id_usuario != idUsuario and not _es_admin(db, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado")
    return usuario_service.get_usuario_or_404(db, idUsuario)


@router.post(
    "",
    response_model=UsuarioResponse,
    response_model_by_alias=True,
    status_code=status.HTTP_201_CREATED,
)
def crear_usuario_ciclista(
    data: UsuarioAltaCiclista,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin_o_vigilante),
):
    """El vigilante (o el admin) crea un ciclista. Otro rol en idRol no se crea."""
    return usuario_service.crear_ciclista_staff(db, data, creado_por=current_user.id_usuario)


# Alta pública: POST /auth/register (siempre ciclista).
# Alta de admin/vigilante: promover con PATCH …/gestion (require_admin).


@router.patch(
    "/{idUsuario}",
    response_model=UsuarioUpdateResponse,
    response_model_by_alias=True,
)
def actualizar_usuario(
    idUsuario: int,
    data: UsuarioUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    """Perfil propio (o admin editando nombre/teléfono de otro). Sin idRol/estado aquí."""
    if current_user.id_usuario != idUsuario and not _es_admin(db, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado")
    usuario, access_token, rol = usuario_service.update_usuario(
        db, idUsuario, data, actor=current_user
    )
    # No model_validate(usuario) directo: el ORM tiene relationship `rol` (objeto Rol).
    base = UsuarioResponse.model_validate(usuario)
    return UsuarioUpdateResponse(
        **base.model_dump(),
        access_token=access_token,
        token_type="bearer" if access_token else None,
        rol=rol,
    )


@router.patch(
    "/{idUsuario}/gestion",
    response_model=UsuarioResponse,
    response_model_by_alias=True,
)
def gestionar_usuario_admin(
    idUsuario: int,
    data: UsuarioAdminUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_admin),
):
    """Cambio de estado/rol con auditoría. Único camino legítimo para staff (admin/vigilante)."""
    data = data.model_copy(update={"id_administrador": current_user.id_usuario})
    return usuario_service.admin_cambiar_usuario(db, idUsuario, data)
