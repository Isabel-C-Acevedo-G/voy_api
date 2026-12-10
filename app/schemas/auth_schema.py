"""Schemas de autenticación."""
import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.usuario_schema import TipoDocumento, UsuarioResponse


class UsuarioRegister(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    nombre: str = Field(..., min_length=1, max_length=100)
    tipo_documento: TipoDocumento = Field(..., alias="tipoDocumento")
    documento: str = Field(..., min_length=1, max_length=20)
    correo: EmailStr = Field(..., max_length=120)
    telefono: str | None = Field(default=None, max_length=20)
    clave: str = Field(..., min_length=8, max_length=72, alias="clave")
    # Registro público: nunca aceptar idRol (escalada de privilegios). Rol = ciclista en servidor.
    acepta_tratamiento_datos: bool = Field(..., alias="aceptaTratamientoDatos")

    @field_validator("clave")
    @classmethod
    def password_segura(cls, value: str) -> str:
        if " " in value:
            raise ValueError("La contraseña no puede contener espacios")
        if not re.search(r"[A-Z]", value):
            raise ValueError("La contraseña debe incluir una mayúscula")
        if not re.search(r"[a-z]", value):
            raise ValueError("La contraseña debe incluir una minúscula")
        if not re.search(r"\d", value):
            raise ValueError("La contraseña debe incluir un número")
        return value

    @field_validator("acepta_tratamiento_datos")
    @classmethod
    def debe_aceptar(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("aceptaTratamientoDatos debe ser true")
        return value


class UsuarioAltaCiclista(UsuarioRegister):
    """Alta hecha por staff. El rol lo fija el servidor: siempre ciclista."""

    id_rol: int | None = Field(default=None, alias="idRol")

    @field_validator("telefono")
    @classmethod
    def telefono_diez_digitos(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip()
        if text == "":
            return None
        if len(text) != 10 or not text.isdigit():
            raise ValueError("telefono debe tener 10 dígitos")
        return text


class TokenResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    access_token: str
    token_type: str = "bearer"
    rol: str
    expira_en: datetime = Field(serialization_alias="expiraEn")


class RegisterResponse(UsuarioResponse):
    """Usuario recién creado más la sesión, para entrar sin otro login."""

    access_token: str
    token_type: str = "bearer"
    rol: str
    expira_en: datetime = Field(serialization_alias="expiraEn")


class TokenData(BaseModel):
    sub: str | None = None
    rol: str | None = None


FORGOT_PASSWORD_MESSAGE = (
    "Si el correo está registrado en nuestro sistema, recibirás un enlace "
    "para restablecer tu contraseña"
)


class ForgotPasswordRequest(BaseModel):
    correo: EmailStr = Field(..., max_length=120)


class ForgotPasswordResponse(BaseModel):
    message: str = FORGOT_PASSWORD_MESSAGE


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    token: str = Field(..., min_length=20, max_length=200)
    clave: str = Field(..., min_length=8, max_length=72)
    clave_confirmacion: str = Field(..., min_length=8, max_length=72, alias="claveConfirmacion")

    @field_validator("clave")
    @classmethod
    def password_segura(cls, value: str) -> str:
        if " " in value:
            raise ValueError("La contraseña no puede contener espacios")
        if not re.search(r"[A-Z]", value):
            raise ValueError("La contraseña debe incluir una mayúscula")
        if not re.search(r"[a-z]", value):
            raise ValueError("La contraseña debe incluir una minúscula")
        if not re.search(r"\d", value):
            raise ValueError("La contraseña debe incluir un número")
        return value


class ResetPasswordResponse(BaseModel):
    message: str = "Contraseña actualizada. Ya puedes iniciar sesión."

