"""Endpoints del recurso reservas."""
from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.dependencies.auth_dependency import exigir_permiso, get_current_active_user, nombre_rol
from app.dependencies.database_dependency import get_db
from app.models.espacio_model import Espacio
from app.models.rol_model import Rol
from app.models.usuario_model import Usuario
from app.schemas.reserva_schema import EstadoReserva, ReservaCreate, ReservaResponse
from app.services import email_service, reserva_service

router = APIRouter(prefix="/reservas", tags=["reservas"])

# El vigilante sigue leyendo reservas ajenas: el ingreso con reserva lo usa así.
_ROLES_LECTURA = frozenset({"administrador", "vigilante", "ciclista"})


def _puede_leer(rol: str, user_id: int, id_usuario_reserva: int) -> bool:
    if rol in ("administrador", "vigilante"):
        return True
    return rol == "ciclista" and user_id == id_usuario_reserva


def _puede_cancelar(rol: str, user_id: int, id_usuario_reserva: int) -> bool:
    if rol == "administrador":
        return True
    # Dueño (el ciclista que la creó). Un vigilante no cancela la de otro.
    return user_id == id_usuario_reserva


@router.get("", response_model=list[ReservaResponse], response_model_by_alias=True)
def listar_reservas(
    estado: EstadoReserva | None = None,
    idUsuario: int | None = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    rol = nombre_rol(db, current_user)
    exigir_permiso(rol in _ROLES_LECTURA)
    if rol == "ciclista":
        exigir_permiso(idUsuario is None or idUsuario == current_user.id_usuario)
        idUsuario = current_user.id_usuario
    return reserva_service.list_reservas(db, estado=estado, id_usuario=idUsuario)


@router.get("/{idReserva}", response_model=ReservaResponse, response_model_by_alias=True)
def obtener_reserva(
    idReserva: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    reserva = reserva_service.get_reserva_or_404(db, idReserva)
    rol = nombre_rol(db, current_user)
    exigir_permiso(_puede_leer(rol, current_user.id_usuario, reserva.id_usuario))
    return reserva


@router.post(
    "",
    response_model=ReservaResponse,
    response_model_by_alias=True,
    status_code=status.HTTP_201_CREATED,
)
def crear_reserva(
    data: ReservaCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    data = data.model_copy(update={"id_usuario": current_user.id_usuario})
    reserva = reserva_service.create_reserva(db, data)
    rol = db.query(Rol).filter(Rol.id_rol == current_user.id_rol).first()
    if rol is not None and rol.nombre == "ciclista":
        espacio = db.query(Espacio).filter(Espacio.id_espacio == reserva.id_espacio).first()
        codigo = espacio.codigo if espacio is not None else str(reserva.id_espacio)
        # Después del commit. Si Brevo falla, send_email no tumba la reserva.
        background_tasks.add_task(
            email_service.send_reservation_email,
            to=current_user.correo,
            nombre=current_user.nombre,
            espacio=codigo,
            fecha_reserva=reserva.fecha_reserva,
            fecha_expiracion=reserva.fecha_expiracion,
        )
    return reserva


@router.patch(
    "/{idReserva}/cancelar",
    response_model=ReservaResponse,
    response_model_by_alias=True,
)
def cancelar_reserva(
    idReserva: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_active_user),
):
    reserva = reserva_service.get_reserva_or_404(db, idReserva)
    rol = nombre_rol(db, current_user)
    exigir_permiso(_puede_cancelar(rol, current_user.id_usuario, reserva.id_usuario))
    return reserva_service.cancelar_reserva(db, idReserva)
