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


def login_security_email(
    nombre: str,
    when_local: str,
    ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, str, str]:
    """Aviso de nuevo inicio de sesión (fecha/hora America/Bogota)."""
    subject = "Nuevo inicio de sesión en VOY"
    safe_name = (nombre or "usuario").strip() or "usuario"
    ip_line = f"IP aproximada: {ip}\n" if ip else ""
    ua_line = f"Navegador: {user_agent[:180]}\n" if user_agent else ""
    text = (
        f"Hola {safe_name},\n\n"
        "Detectamos un nuevo inicio de sesión en tu cuenta VOY.\n"
        f"Fecha y hora (America/Bogota): {when_local}\n"
        f"{ip_line}{ua_line}\n"
        "Si fuiste tú, no necesitas hacer nada.\n"
        "Si no reconoces este acceso, cambia tu clave cuanto antes.\n"
    )
    extras = ""
    if ip:
        extras += f"<li>IP aproximada: {ip}</li>"
    if user_agent:
        ua_short = user_agent[:180]
        extras += f"<li>Navegador: {ua_short}</li>"
    extras_block = (
        f"<ul style='margin:12px 0;padding-left:18px;color:{EMERALD_MUTED};font-size:13px;'>{extras}</ul>"
        if extras
        else ""
    )
    html = _shell(
        "Nuevo inicio de sesión",
        f"""
        <p style="margin:0 0 12px;line-height:1.5;">Hola <strong>{safe_name}</strong>,</p>
        <p style="margin:0 0 12px;line-height:1.5;">
          Detectamos un nuevo inicio de sesión en tu cuenta VOY.
        </p>
        <p style="margin:0 0 8px;line-height:1.5;">
          <strong>Fecha y hora (America/Bogota):</strong> {when_local}
        </p>
        {extras_block}
        <p style="margin:12px 0 0;line-height:1.5;color:{EMERALD_MUTED};font-size:13px;">
          Si fuiste tú, no necesitas hacer nada. Si no reconoces este acceso, cambia tu clave cuanto antes.
        </p>
        """,
    )
    return subject, text, html
