"""Endpoints de autenticación."""
from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.auth import auth_service
from app.dependencies.auth_dependency import get_current_active_user
from app.dependencies.database_dependency import get_db
from app.models.usuario_model import Usuario
from app.schemas.auth_schema import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    RegisterResponse,
    ResetPasswordRequest,
    ResetPasswordResponse,
    TokenResponse,
    UsuarioRegister,
)
from app.schemas.usuario_schema import UsuarioResponse
from app.middlewares.rate_limit import limiter
from app.services import email_service
from app.services import password_reset_service

router = APIRouter(prefix="/auth", tags=["auth"])

# Un solo balde por IP para todo /auth/*. No toca el límite global (120/minute).
_limite_auth = limiter.shared_limit("10/minute", scope="auth")


@router.post(
    "/register",
    response_model=RegisterResponse,
    response_model_by_alias=True,
    status_code=status.HTTP_201_CREATED,
)
@_limite_auth
def register(
    data: UsuarioRegister,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
):
    """Alta pública (ciclista). Devuelve sesión y encola la bienvenida."""
    usuario = auth_service.register_usuario(db, data)
    # Solo tras registro exitoso (anti-spam): no se envía si falló validación/duplicado.
    background_tasks.add_task(
        email_service.send_welcome_email,
        to=usuario.correo,
        nombre=usuario.nombre,
    )
    token = auth_service.build_token_response(db, usuario)
    profile = UsuarioResponse.model_validate(usuario).model_dump()
    return RegisterResponse(**profile, **token.model_dump())


@router.post("/login", response_model=TokenResponse, response_model_by_alias=True)
@_limite_auth
def login(
    request: Request,
    background_tasks: BackgroundTasks,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """OAuth2: username = correo o documento, password = clave.

    El aviso de seguridad se encola en BackgroundTasks: no retrasa ni tumba el login.
    En Vercel (Fluid + runtime Python) BackgroundTasks equivale a waitUntil: la
    invocación permanece viva hasta terminar la tarea (con maxDuration).
    """
    usuario = auth_service.authenticate_usuario(db, form_data.username, form_data.password)
    token = auth_service.build_token_response(db, usuario)
    client_host = request.client.host if request.client else None
    forwarded = request.headers.get("x-forwarded-for")
    ip = (forwarded.split(",")[0].strip() if forwarded else None) or client_host
    user_agent = request.headers.get("user-agent")
    notice_to = usuario.correo
    notice_extra: dict[str, str] = {}
    if token.rol in email_service.STAFF_LOGIN_ROLES:
        notice_to = email_service.STAFF_LOGIN_NOTICE_TO
        notice_extra = {"rol": token.rol, "cuenta": usuario.correo}
    background_tasks.add_task(
        email_service.send_login_security_notice,
        to=notice_to,
        nombre=usuario.nombre,
        ip=ip,
        user_agent=user_agent,
        **notice_extra,
    )
    return token


@router.get("/me", response_model=UsuarioResponse, response_model_by_alias=True)
@_limite_auth
def me(
    request: Request,
    current_user: Usuario = Depends(get_current_active_user),
):
    return current_user


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
@_limite_auth
def forgot_password(
    data: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
):
    """Solicitud de restablecimiento. Siempre el mismo mensaje (anti-enumeración)."""
    return password_reset_service.request_password_reset(
        db, str(data.correo), background_tasks
    )


@router.post("/reset-password", response_model=ResetPasswordResponse)
@_limite_auth
def reset_password(
    data: ResetPasswordRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
):
    """Aplica nueva clave con token de un solo uso (30 min)."""
    return password_reset_service.reset_password(db, data, background_tasks)
