"""Restablecimiento de contraseña: tokens hasheados, un solo uso, 30 min."""
from __future__ import annotations

import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.security import get_password_hash
from app.models.password_reset_model import PasswordResetToken
from app.models.usuario_model import Usuario
from app.schemas.auth_schema import (
    FORGOT_PASSWORD_MESSAGE,
    ForgotPasswordResponse,
    ResetPasswordRequest,
    ResetPasswordResponse,
)
from app.services import email_service
from app.services.correo_validation import normalize_correo

logger = logging.getLogger("voy.password_reset")

TOKEN_TTL_MINUTES = 30
GENERIC_FORGOT = ForgotPasswordResponse()


def _frontend_base() -> str:
    return (
        os.getenv("FRONTEND_URL")
        or os.getenv("WEB_URL")
        or "https://voy-web-pi.vercel.app"
    ).rstrip("/")


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def request_password_reset(
    db: Session,
    correo: str,
    background_tasks: BackgroundTasks,
) -> ForgotPasswordResponse:
    """Siempre responde el mismo mensaje. Si el usuario existe, encola el correo."""
    correo_n = normalize_correo(str(correo))
    usuario = (
        db.query(Usuario)
        .filter(func.lower(Usuario.correo) == correo_n, Usuario.estado == "activo")
        .first()
    )
    if usuario is None:
        return GENERIC_FORGOT

    # Invalidar tokens previos no usados.
    ahora = datetime.now(timezone.utc)
    pendientes = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.id_usuario == usuario.id_usuario,
            PasswordResetToken.used_at.is_(None),
        )
        .all()
    )
    for row in pendientes:
        row.used_at = ahora

    raw = secrets.token_urlsafe(32)
    row = PasswordResetToken(
        id_usuario=usuario.id_usuario,
        token_hash=_hash_token(raw),
        expires_at=ahora + timedelta(minutes=TOKEN_TTL_MINUTES),
        creado_en=ahora,
    )
    db.add(row)
    db.commit()

    reset_url = f"{_frontend_base()}/restablecer-clave?token={raw}"
    background_tasks.add_task(
        email_service.send_password_reset_email,
        to=usuario.correo,
        nombre=usuario.nombre,
        reset_url=reset_url,
        minutes=TOKEN_TTL_MINUTES,
    )
    return GENERIC_FORGOT


def reset_password(
    db: Session,
    data: ResetPasswordRequest,
    background_tasks: BackgroundTasks,
) -> ResetPasswordResponse:
    if data.clave != data.clave_confirmacion:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Las contraseñas no coinciden",
        )

    token_hash = _hash_token(data.token.strip())
    row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .first()
    )
    ahora = datetime.now(timezone.utc)
    if row is None or row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El enlace no es válido o ya fue usado. Solicita uno nuevo.",
        )
    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < ahora:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El enlace expiró. Solicita uno nuevo para restablecer tu contraseña.",
        )

    usuario = db.query(Usuario).filter(Usuario.id_usuario == row.id_usuario).first()
    if usuario is None or usuario.estado != "activo":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El enlace no es válido o ya fue usado. Solicita uno nuevo.",
        )

    usuario.clave_hash = get_password_hash(data.clave.strip())
    usuario.actualizado_en = ahora
    row.used_at = ahora
    # Invalidar otros tokens del mismo usuario.
    otros = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.id_usuario == usuario.id_usuario,
            PasswordResetToken.id != row.id,
            PasswordResetToken.used_at.is_(None),
        )
        .all()
    )
    for otro in otros:
        otro.used_at = ahora
    db.commit()

    background_tasks.add_task(
        email_service.send_password_changed_notice,
        to=usuario.correo,
        nombre=usuario.nombre,
    )
    return ResetPasswordResponse()
