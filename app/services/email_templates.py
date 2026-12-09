"""Plantillas HTML + texto plano (español, estilo Emerald). Sin datos sensibles."""
from __future__ import annotations

EMERALD = "#10b981"
EMERALD_DARK = "#064e3b"
EMERALD_MUTED = "#047857"


def _shell(title: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8"><title>{title}</title></head>
<body style="margin:0;padding:0;background:#ecfdf5;font-family:Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{EMERALD_DARK};">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#ecfdf5;padding:24px 12px;">
    <tr><td align="center">
      <table role="presentation" width="100%" style="max-width:520px;background:#ffffff;border-radius:16px;border:1px solid #d1fae5;overflow:hidden;">
        <tr><td style="background:{EMERALD};padding:16px 24px;">
          <span style="display:inline-block;background:#fff;color:{EMERALD};font-weight:800;padding:4px 10px;border-radius:8px;">VOY</span>
        </td></tr>
        <tr><td style="padding:24px;">
          <h1 style="margin:0 0 12px;font-size:20px;color:{EMERALD_DARK};">{title}</h1>
          {body_html}
          <p style="margin:24px 0 0;font-size:12px;color:{EMERALD_MUTED};">Mensaje automático de VOY · parqueaderos de bicicletas.</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


def welcome_email(nombre: str) -> tuple[str, str, str]:
    """Asunto, texto, HTML de bienvenida tras registro."""
    subject = "Bienvenido/a a VOY"
    safe_name = (nombre or "ciclista").strip() or "ciclista"
    text = (
        f"Hola {safe_name},\n\n"
        "Tu cuenta de ciclista en VOY se creó correctamente.\n"
        "Ya puedes iniciar sesión con el correo que registraste.\n\n"
        "Si no creaste esta cuenta, ignora este mensaje.\n"
    )
    html = _shell(
        "Bienvenido/a a VOY",
        f"""
        <p style="margin:0 0 12px;line-height:1.5;">Hola <strong>{safe_name}</strong>,</p>
        <p style="margin:0 0 12px;line-height:1.5;">
          Tu cuenta de ciclista se creó correctamente. Ya puedes iniciar sesión con el correo que registraste.
        </p>
        <p style="margin:0;line-height:1.5;color:{EMERALD_MUTED};font-size:13px;">
          Si no creaste esta cuenta, ignora este mensaje.
        </p>
        """,
    )
    return subject, text, html


def password_reset_email(nombre: str, reset_url: str, minutes: int = 30) -> tuple[str, str, str]:
    """Enlace de restablecimiento (expira en `minutes`)."""
    subject = "Restablece tu contraseña de VOY"
    safe_name = (nombre or "usuario").strip() or "usuario"
    text = (
        f"Hola {safe_name},\n\n"
        "Recibimos una solicitud para restablecer tu contraseña de VOY.\n"
        f"Abre este enlace (válido {minutes} minutos):\n{reset_url}\n\n"
        "Si no pediste este cambio, ignora este mensaje.\n"
    )
    html = _shell(
        "Restablece tu contraseña",
        f"""
        <p style="margin:0 0 12px;line-height:1.5;">Hola <strong>{safe_name}</strong>,</p>
        <p style="margin:0 0 16px;line-height:1.5;">
          Recibimos una solicitud para restablecer tu contraseña de VOY.
          El enlace es válido durante <strong>{minutes} minutos</strong>.
        </p>
        <p style="margin:0 0 16px;">
          <a href="{reset_url}"
             style="display:inline-block;background:{EMERALD};color:#fff;text-decoration:none;
                    font-weight:700;padding:12px 18px;border-radius:12px;">
            Restablecer contraseña
          </a>
        </p>
        <p style="margin:0;line-height:1.5;color:{EMERALD_MUTED};font-size:13px;word-break:break-all;">
          Si el botón no funciona, copia este enlace:<br/>{reset_url}
        </p>
        <p style="margin:16px 0 0;line-height:1.5;color:{EMERALD_MUTED};font-size:13px;">
          Si no pediste este cambio, ignora este mensaje.
        </p>
        """,
    )
    return subject, text, html


def password_changed_email(nombre: str) -> tuple[str, str, str]:
    """Aviso opcional tras cambio de clave exitoso."""
    subject = "Tu contraseña de VOY fue actualizada"
    safe_name = (nombre or "usuario").strip() or "usuario"
    text = (
        f"Hola {safe_name},\n\n"
        "Tu contraseña de VOY se actualizó correctamente.\n"
        "Si no fuiste tú, contacta al administrador del sistema.\n"
    )
    html = _shell(
        "Contraseña actualizada",
        f"""
        <p style="margin:0 0 12px;line-height:1.5;">Hola <strong>{safe_name}</strong>,</p>
        <p style="margin:0 0 12px;line-height:1.5;">
          Tu contraseña de VOY se actualizó correctamente.
        </p>
        <p style="margin:0;line-height:1.5;color:{EMERALD_MUTED};font-size:13px;">
          Si no fuiste tú, contacta al administrador del sistema.
        </p>
        """,
    )
    return subject, text, html


def login_security_email(
    nombre: str,
    when_local: str,
    ip: str | None = None,
    user_agent: str | None = None,
    rol: str | None = None,
    cuenta: str | None = None,
) -> tuple[str, str, str]:
    """Aviso de nuevo inicio de sesión (fecha/hora America/Medellin, UTC-5).

    ip/user_agent se aceptan por compatibilidad pero no se muestran.
    rol/cuenta identifican el acceso de administrador o vigilante.
    """
    _ = (ip, user_agent)
    subject = "Nuevo inicio de sesión en VOY"
    safe_name = (nombre or "usuario").strip() or "usuario"
    safe_rol = (rol or "").strip()
    safe_cuenta = (cuenta or "").strip()
    detalle = ""
    if safe_rol:
        detalle += f"Rol: {safe_rol}\n"
    if safe_cuenta:
        detalle += f"Cuenta: {safe_cuenta}\n"
    text = (
        f"Hola {safe_name},\n\n"
        "Detectamos un nuevo inicio de sesión en tu cuenta VOY.\n"
        f"{detalle}"
        f"Fecha y hora (America/Medellin): {when_local}\n\n"
        "Si fuiste tú, no necesitas hacer nada.\n"
        "Si no reconoces este acceso, cambia tu clave cuanto antes.\n"
    )
    html_detalle = ""
    if safe_rol:
        html_detalle += (
            f'<p style="margin:0 0 8px;line-height:1.5;"><strong>Rol:</strong> {safe_rol}</p>'
        )
    if safe_cuenta:
        html_detalle += (
            f'<p style="margin:0 0 8px;line-height:1.5;"><strong>Cuenta:</strong> {safe_cuenta}</p>'
        )
    html = _shell(
        "Nuevo inicio de sesión",
        f"""
        <p style="margin:0 0 12px;line-height:1.5;">Hola <strong>{safe_name}</strong>,</p>
        <p style="margin:0 0 12px;line-height:1.5;">
          Detectamos un nuevo inicio de sesión en tu cuenta VOY.
        </p>
        {html_detalle}
        <p style="margin:0 0 8px;line-height:1.5;">
          <strong>Fecha y hora (America/Medellin):</strong> {when_local}
        </p>
        <p style="margin:12px 0 0;line-height:1.5;color:{EMERALD_MUTED};font-size:13px;">
          Si fuiste tú, no necesitas hacer nada. Si no reconoces este acceso, cambia tu clave cuanto antes.
        </p>
        """,
    )
    return subject, text, html


def reservation_email(
    nombre: str,
    espacio: str,
    cuando: str,
    vence: str,
) -> tuple[str, str, str]:
    """Aviso de reserva creada. Horas ya en America/Medellin."""
    subject = "Reserva creada en el parqueadero VOY"
    safe_name = (nombre or "ciclista").strip() or "ciclista"
    safe_espacio = (espacio or "").strip() or "—"
    text = (
        f"Hola {safe_name},\n\n"
        "Realizaste una reserva en el parqueadero VOY.\n"
        "Parqueadero: VOY\n"
        f"Espacio: {safe_espacio}\n"
        f"Fecha y hora (America/Medellin): {cuando}\n"
        f"Válida hasta (America/Medellin): {vence}\n\n"
        "Si no fuiste tú, ignora este mensaje.\n"
    )
    html = _shell(
        "Reserva creada",
        f"""
        <p style="margin:0 0 12px;line-height:1.5;">Hola <strong>{safe_name}</strong>,</p>
        <p style="margin:0 0 12px;line-height:1.5;">
          Realizaste una reserva en el parqueadero VOY.
        </p>
        <p style="margin:0 0 8px;line-height:1.5;"><strong>Parqueadero:</strong> VOY</p>
        <p style="margin:0 0 8px;line-height:1.5;"><strong>Espacio:</strong> {safe_espacio}</p>
        <p style="margin:0 0 8px;line-height:1.5;">
          <strong>Fecha y hora (America/Medellin):</strong> {cuando}
        </p>
        <p style="margin:0 0 8px;line-height:1.5;">
          <strong>Válida hasta (America/Medellin):</strong> {vence}
        </p>
        <p style="margin:12px 0 0;line-height:1.5;color:{EMERALD_MUTED};font-size:13px;">
          Si no fuiste tú, ignora este mensaje.
        </p>
        """,
    )
    return subject, text, html
