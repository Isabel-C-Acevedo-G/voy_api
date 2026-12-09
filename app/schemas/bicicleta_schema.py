"""Esquemas Pydantic para bicicletas (RF-003)."""
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class TipoBicicleta(str, Enum):
    urbana = "urbana"
    montana = "montaña"
    ruta = "ruta"
    electrica = "eléctrica"
    otra = "otra"


class EstadoBicicleta(str, Enum):
    activa = "activa"
    inactiva = "inactiva"


def _texto_opcional(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


class BicicletaCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id_propietario: int = Field(..., alias="idPropietario")
    marca: str = Field(..., min_length=1, max_length=50)
    modelo: str | None = Field(default=None, max_length=50)
    color: str = Field(..., min_length=1, max_length=50)
    tipo: TipoBicicleta | None = None
    tipo_otro: str | None = Field(default=None, max_length=50, alias="tipoOtro")
    numero_serie: str = Field(..., min_length=1, max_length=40, alias="numeroSerie")
    foto: str | None = Field(default=None, max_length=255)

    @field_validator("modelo", "tipo_otro")
    @classmethod
    def texto_en_blanco_es_ausente(cls, value: str | None) -> str | None:
        return _texto_opcional(value)

    @model_validator(mode="after")
    def tipo_otro_solo_con_otra(self) -> "BicicletaCreate":
        if self.tipo_otro and self.tipo != TipoBicicleta.otra:
            raise ValueError("tipoOtro solo se acepta cuando tipo es otra")
        return self

    @field_validator("foto")
    @classmethod
    def foto_jpg_png(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        lower = value.lower()
        if not (lower.endswith(".jpg") or lower.endswith(".jpeg") or lower.endswith(".png")):
            raise ValueError("foto debe ser ruta .jpg o .png")
        return value


class BicicletaUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    marca: str | None = Field(default=None, min_length=1, max_length=50)
    modelo: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, min_length=1, max_length=50)
    tipo: TipoBicicleta | None = None
    tipo_otro: str | None = Field(default=None, max_length=50, alias="tipoOtro")
    foto: str | None = Field(default=None, max_length=255)

    @field_validator("modelo", "tipo_otro")
    @classmethod
    def texto_en_blanco_es_ausente(cls, value: str | None) -> str | None:
        return _texto_opcional(value)

    @model_validator(mode="after")
    def tipo_otro_solo_con_otra(self) -> "BicicletaUpdate":
        if self.tipo_otro and "tipo" in self.model_fields_set and self.tipo != TipoBicicleta.otra:
            raise ValueError("tipoOtro solo se acepta cuando tipo es otra")
        return self

    @field_validator("foto")
    @classmethod
    def foto_jpg_png(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        lower = value.lower()
        if not (lower.endswith(".jpg") or lower.endswith(".jpeg") or lower.endswith(".png")):
            raise ValueError("foto debe ser ruta .jpg o .png")
        return value


class BicicletaEstadoUpdate(BaseModel):
    estado: EstadoBicicleta


class BicicletaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id_bicicleta: int = Field(serialization_alias="idBicicleta")
    id_propietario: int = Field(serialization_alias="idPropietario")
    marca: str
    modelo: str | None = None
    color: str
    tipo: TipoBicicleta | None = None
    tipo_otro: str | None = Field(default=None, serialization_alias="tipoOtro")
    numero_serie: str = Field(serialization_alias="numeroSerie")
    foto: str | None = None
    estado: EstadoBicicleta
    creado_en: datetime = Field(serialization_alias="creadoEn")
    actualizado_en: datetime | None = Field(default=None, serialization_alias="actualizadoEn")
