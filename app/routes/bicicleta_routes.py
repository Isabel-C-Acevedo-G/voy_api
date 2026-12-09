"""Endpoints del recurso bicicletas."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.dependencies.auth_dependency import (
    exigir_permiso,
    get_current_active_user,
    nombre_rol,
    require_admin,
)
from app.dependencies.database_dependency import get_db
from app.models.usuario_model import Usuario
from app.schemas.bicicleta_schema import (
    BicicletaCreate,
    BicicletaEstadoUpdate,
    BicicletaResponse,
    BicicletaUpdate,
    EstadoBicicleta,
)
from app.services import bicicleta_service, usuario_service

router = APIRouter(prefix="/bicicletas", tags=["bicicletas"])

_ROLES_LECTURA = frozenset({"administrador", "vigilante", "ciclista"})


def _puede_leer(rol: str, user_id: int, id_propietario: int) -> bool:
    if rol in ("administrador", "vigilante"):
        return True
    return rol == "ciclista" and user_id == id_propietario


def _puede_editar(rol: str, user_id: int, id_propietario: int) -> bool:
    if rol == "administrador":
        return True
    return rol == "ciclista" and user_id == id_propietario


@router.get("", response_model=list[BicicletaResponse], response_model_by_alias=True)
def listar_bicicletas(
    idPropietario: int | None = None,
    estado: EstadoBicicleta | None = None,
    numeroSerie: str | None = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    rol = nombre_rol(db, current_user)
    exigir_permiso(rol in _ROLES_LECTURA)
    if rol == "ciclista":
        exigir_permiso(idPropietario is None or idPropietario == current_user.id_usuario)
        idPropietario = current_user.id_usuario
    return bicicleta_service.list_bicicletas(
        db,
        id_propietario=idPropietario,
        estado=estado,
        numero_serie=numeroSerie,
    )


@router.get("/{idBicicleta}", response_model=BicicletaResponse, response_model_by_alias=True)
def obtener_bicicleta(
    idBicicleta: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    bicicleta = bicicleta_service.get_bicicleta_or_404(db, idBicicleta)
    rol = nombre_rol(db, current_user)
    exigir_permiso(_puede_leer(rol, current_user.id_usuario, bicicleta.id_propietario))
    return bicicleta


@router.post(
    "",
    response_model=BicicletaResponse,
    response_model_by_alias=True,
    status_code=status.HTTP_201_CREATED,
)
def crear_bicicleta(
    data: BicicletaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    rol = nombre_rol(db, current_user)
    if rol in ("ciclista", "administrador"):
        data = data.model_copy(update={"id_propietario": current_user.id_usuario})
    elif rol == "vigilante":
        propietario = usuario_service.get_usuario_or_404(db, data.id_propietario)
        if nombre_rol(db, propietario) != "ciclista":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El propietario debe ser un ciclista",
            )
    else:
        exigir_permiso(False)
    return bicicleta_service.create_bicicleta(db, data)


@router.patch("/{idBicicleta}", response_model=BicicletaResponse, response_model_by_alias=True)
def actualizar_bicicleta(
    idBicicleta: int,
    data: BicicletaUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    bicicleta = bicicleta_service.get_bicicleta_or_404(db, idBicicleta)
    rol = nombre_rol(db, current_user)
    exigir_permiso(_puede_editar(rol, current_user.id_usuario, bicicleta.id_propietario))
    return bicicleta_service.update_bicicleta(db, idBicicleta, data)


@router.patch(
    "/{idBicicleta}/estado",
    response_model=BicicletaResponse,
    response_model_by_alias=True,
)
def cambiar_estado_bicicleta(
    idBicicleta: int,
    data: BicicletaEstadoUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    return bicicleta_service.update_estado_bicicleta(db, idBicicleta, data)
