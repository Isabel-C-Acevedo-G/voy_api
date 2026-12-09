"""Envío de correo provider-agnóstico (Brevo / Resend / SMTP / modo desarrollo).

Sin credenciales: solo log ("modo desarrollo") — nunca falla el flujo de auth.
Timeouts cortos; errores solo a log.
"""
from __future__ import annotations

import logging
import os
import re
import smtplib
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from zoneinfo import ZoneInfo

from app.services import email_templates

logger = logging.getLogger("voy.email")

# IANA solo tiene America/Bogota (UTC-5). La etiqueta visible es America/Medellin.
_LOCAL_TZ = ZoneInfo("America/Bogota")
_SEND_TIMEOUT_SEC = 8

_RESEND_DEFAULT_FROM = "VOY <onboarding@resend.dev>"
# Remitente Brevo verificado en la cuenta gratuita (Isabel).
_BREVO_DEFAULT_FROM = "VOY <facumaiki@gmail.com>"
# admin@voy.app y vigilante@voy.app no son buzones. El aviso de acceso va aquí.
STAFF_LOGIN_NOTICE_TO = "parqueaderovoy@gmail.com"
STAFF_LOGIN_ROLES = frozenset({"administrador", "vigilante"})


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _provider() -> str:
    """brevo | resend | smtp | log. BREVO_API_KEY tiene prioridad."""
    if _env("BREVO_API_KEY"):
        return "brevo"
    if _env("RESEND_API_KEY"):
        return "resend"
    if _env("SMTP_HOST"):
        return "smtp"
    return "log"


def _from_address(*, provider: str | None = None) -> str:
    """Remitente según proveedor.

    Brevo: remitente verificado (default facumaiki@gmail.com).
    No usa SMTP_FROM: esa cuenta es del SMTP clásico y Brevo la rechaza
    si no está verificada, aunque el POST responda 201.
    Resend sin dominio verificado solo acepta onboarding@resend.dev.
    """
    provider = provider or _provider()
    if provider == "brevo":
        return _env("BREVO_FROM") or _env("EMAIL_FROM") or _BREVO_DEFAULT_FROM
    if provider == "resend":
        explicit = _env("RESEND_FROM") or _env("EMAIL_FROM")
        if explicit and "resend.dev" in explicit.lower():
            return explicit
        smtp_from = _env("SMTP_FROM")
        if smtp_from and "resend.dev" in smtp_from.lower():
            return smtp_from
        return _RESEND_DEFAULT_FROM
    return _env("SMTP_FROM") or _env("EMAIL_FROM") or "VOY <noreply@voy.local>"


def _parse_from(raw: str) -> tuple[str, str]:
    """Devuelve (nombre, email) a partir de 'Nombre <correo>' o solo correo."""
    name, email = parseaddr(raw)
    email = (email or "").strip()
    if not email and "@" in raw:
        email = raw.strip()
    name = (name or "").strip() or "VOY"
    if not email or "@" not in email:
        raise ValueError(f"Remitente inválido: {raw!r}")
    return name, email


def _send_timeout() -> float:
    raw = _env("SMTP_TIMEOUT", str(_SEND_TIMEOUT_SEC))
    try:
        return max(2.0, float(raw))
    except ValueError:
        return float(_SEND_TIMEOUT_SEC)


def send_email(*, to: str, subject: str, text: str, html: str) -> None:
    """Envía un correo. Nunca propaga excepciones al caller."""
    try:
        provider = _provider()
        if provider == "log":
            logger.info(
                "[VOY email · modo desarrollo] to=%s subject=%s\n%s",
                to,
                subject,
                text,
            )
            return
        if provider == "brevo":
            _send_brevo(to=to, subject=subject, text=text, html=html)
            return
        if provider == "resend":
            _send_resend(to=to, subject=subject, text=text, html=html)
            return
        _send_smtp(to=to, subject=subject, text=text, html=html)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Fallo al enviar correo a %s (%s): %s", to, type(exc).__name__, exc)


def _send_brevo(*, to: str, subject: str, text: str, html: str) -> None:
    import json

    api_key = _env("BREVO_API_KEY")
    name, email = _parse_from(_from_address(provider="brevo"))
    payload = json.dumps(
        {
            "sender": {"name": name, "email": email},
            "to": [{"email": to}],
            "subject": subject,
            "htmlContent": html,
            "textContent": text,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=payload,
        method="POST",
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "voy-api/1.0 (Brevo; +https://voy-api.vercel.app)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_send_timeout()) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            # No loguear api-key; body de Brevo suele traer messageId.
            safe = re.sub(r"(?i)(api[_-]?key|authorization)[\"']?\s*[:=]\s*[\"']?[^\"'\s,}]+", r"\1=REDACTED", body)
            logger.info(
                "Brevo OK to=%s from=%s status=%s body=%s",
                to,
                email,
                resp.status,
                safe[:200],
            )
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        logger.error("Brevo HTTP %s to=%s: %s", exc.code, to, detail)
    except Exception:
        raise


def _send_resend(*, to: str, subject: str, text: str, html: str) -> None:
    import json

    api_key = _env("RESEND_API_KEY")
    from_addr = _from_address(provider="resend")
    payload = json.dumps(
        {
            "from": from_addr,
            "to": [to],
            "subject": subject,
            "text": text,
            "html": html,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            # Cloudflare (frente a api.resend.com) rechaza el UA por defecto de urllib (1010).
            "User-Agent": "voy-api/1.0 (Resend; +https://voy-api.vercel.app)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_send_timeout()) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            logger.info("Resend OK to=%s status=%s body=%s", to, resp.status, body[:200])
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        logger.error("Resend HTTP %s to=%s: %s", exc.code, to, detail)
    except Exception:
        raise


def _send_smtp(*, to: str, subject: str, text: str, html: str) -> None:
    host = _env("SMTP_HOST")
    port = int(_env("SMTP_PORT", "587") or "587")
    user = _env("SMTP_USER")
    password = _env("SMTP_PASSWORD")
    starttls = _env("SMTP_STARTTLS", "1").lower() not in {"0", "false", "no", "off"}

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = _from_address(provider="smtp")
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    timeout = _send_timeout()
    if starttls:
        with smtplib.SMTP(host, port, timeout=timeout) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
            if user:
                smtp.login(user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl.create_default_context()) as smtp:
            if user:
                smtp.login(user, password)
            smtp.send_message(msg)
    logger.info("SMTP OK to=%s host=%s", to, host)


def send_welcome_email(*, to: str, nombre: str) -> None:
    subject, text, html = email_templates.welcome_email(nombre)
    send_email(to=to, subject=subject, text=text, html=html)


def send_password_reset_email(*, to: str, nombre: str, reset_url: str, minutes: int = 30) -> None:
    subject, text, html = email_templates.password_reset_email(nombre, reset_url, minutes=minutes)
    send_email(to=to, subject=subject, text=text, html=html)


def send_password_changed_notice(*, to: str, nombre: str) -> None:
    subject, text, html = email_templates.password_changed_email(nombre)
    send_email(to=to, subject=subject, text=text, html=html)


def send_login_security_notice(
    *,
    to: str,
    nombre: str,
    ip: str | None = None,
    user_agent: str | None = None,
    when: datetime | None = None,
    rol: str | None = None,
    cuenta: str | None = None,
) -> None:
    moment = when or datetime.now(_LOCAL_TZ)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_LOCAL_TZ)
    else:
        moment = moment.astimezone(_LOCAL_TZ)
    # Solo la hora; la plantilla añade la etiqueta America/Medellin.
    when_local = moment.strftime("%d/%m/%Y %H:%M:%S")
    subject, text, html = email_templates.login_security_email(
        nombre,
        when_local,
        ip=ip,
        user_agent=user_agent,
        rol=rol,
        cuenta=cuenta,
    )
    send_email(to=to, subject=subject, text=text, html=html)


def _format_medellin(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    else:
        moment = moment.astimezone(_LOCAL_TZ)
    return moment.strftime("%d/%m/%Y %H:%M")


def send_reservation_email(
    *,
    to: str,
    nombre: str,
    espacio: str,
    fecha_reserva: datetime,
    fecha_expiracion: datetime,
) -> None:
    """Aviso de reserva. send_email traga fallos: la reserva ya quedó creada."""
    subject, text, html = email_templates.reservation_email(
        nombre,
        espacio,
        _format_medellin(fecha_reserva),
        _format_medellin(fecha_expiracion),
    )
    send_email(to=to, subject=subject, text=text, html=html)
