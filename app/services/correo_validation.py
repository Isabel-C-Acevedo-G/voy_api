"""Validación de correo con deliverability (DNS MX/A) segura ante fallos de red."""
from __future__ import annotations

import logging
import os

from email_validator import (
    EmailSyntaxError,
    EmailUndeliverableError,
    ValidatedEmail,
    validate_email,
)
from fastapi import HTTPException, status

logger = logging.getLogger("voy.correo")

# Código estable para el front (registro / perfil).
EMAIL_INVALID_CODE = "EMAIL_INVALID"
EMAIL_INVALID_MESSAGE = (
    "No se puede registrar con este correo electrónico porque es inválido o no existe"
)

# Timeout DNS corto (segundos). email-validator aplica lifetime al resolver.
_DEFAULT_DNS_TIMEOUT = 3


def _deliverability_enabled() -> bool:
    """VOY_EMAIL_CHECK_DELIVERABILITY=0 desactiva MX/A (útil en pytest)."""
    return os.getenv("VOY_EMAIL_CHECK_DELIVERABILITY", "1").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }


def _dns_timeout() -> int:
    raw = os.getenv("VOY_EMAIL_DNS_TIMEOUT", str(_DEFAULT_DNS_TIMEOUT)).strip()
    try:
        return max(1, int(float(raw)))
    except ValueError:
        return _DEFAULT_DNS_TIMEOUT


def _invalid_http() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": EMAIL_INVALID_CODE, "message": EMAIL_INVALID_MESSAGE},
    )


def normalize_correo(value: str) -> str:
    return value.strip().lower()


def validate_correo_registrable(value: str) -> str:
    """Normaliza y valida formato + deliverability.

    Política DNS:
    - Formato inválido o dominio inexistente / sin MX|A (NXDOMAIN, undeliverable)
      → 422 con code EMAIL_INVALID (fail-closed). Nunca 500.
    - Timeout DNS o NoNameservers: email-validator ya hace fail-open (no lanza);
      el correo se acepta. Si el resolver lanza otra excepción de infra,
      nosotros también fallamos abierto + log.
    """
    correo = normalize_correo(value)
    if not correo:
        raise _invalid_http()

    check = _deliverability_enabled()
    try:
        result: ValidatedEmail = validate_email(
            correo,
            check_deliverability=check,
            timeout=_dns_timeout() if check else None,
        )
    except EmailSyntaxError:
        raise _invalid_http() from None
    except EmailUndeliverableError:
        # NXDOMAIN, sin MX/A, dominios special-use, etc. (fail-closed).
        raise _invalid_http() from None
    except Exception as exc:  # noqa: BLE001 — nunca tumbar la app por DNS/red
        logger.warning(
            "Validación de correo: error de infraestructura (%s); fail-open: %s",
            type(exc).__name__,
            correo,
        )
        return correo

    return normalize_correo(str(result.normalized))
