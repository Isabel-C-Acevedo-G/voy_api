"""Restablecimiento de contraseña: anti-enumeración, token un solo uso, expiración."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.models.password_reset_model import PasswordResetToken
from app.schemas.auth_schema import FORGOT_PASSWORD_MESSAGE
from app.services.password_reset_service import TOKEN_TTL_MINUTES, _hash_token

REGISTER_PATH = "/auth/register"
FORGOT_PATH = "/auth/forgot-password"
RESET_PATH = "/auth/reset-password"
CLAVE_OK = "ClaveSegura1"
CLAVE_NUEVA = "NuevaClave9"


def _register(client, correo: str, documento: str):
    response = client.post(
        REGISTER_PATH,
        json={
            "nombre": "Reset User",
            "tipoDocumento": "CC",
            "documento": documento,
            "correo": correo,
            "clave": CLAVE_OK,
            "aceptaTratamientoDatos": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_forgot_mismo_mensaje_si_existe_o_no(client):
    _register(client, "reset.existe@example.com", "9109109101")
    with patch("app.services.email_service.send_password_reset_email") as send:
        ok = client.post(FORGOT_PATH, json={"correo": "reset.existe@example.com"})
        missing = client.post(FORGOT_PATH, json={"correo": "no.existe@example.com"})
    assert ok.status_code == 200
    assert missing.status_code == 200
    assert ok.json()["message"] == FORGOT_PASSWORD_MESSAGE
    assert missing.json()["message"] == FORGOT_PASSWORD_MESSAGE
    send.assert_called_once()


def test_forgot_dispara_correo_con_enlace(client):
    _register(client, "reset.mail@example.com", "9109109102")
    with patch("app.services.email_service.send_password_reset_email") as send:
        response = client.post(FORGOT_PATH, json={"correo": "Reset.Mail@Example.com"})
    assert response.status_code == 200
    kwargs = send.call_args.kwargs
    assert kwargs["to"] == "reset.mail@example.com"
    assert "/restablecer-clave?token=" in kwargs["reset_url"]
    assert kwargs["minutes"] == TOKEN_TTL_MINUTES


def test_reset_exitoso_invalida_token_y_cambia_login(client, db_session):
    user = _register(client, "reset.ok@example.com", "9109109103")
    with patch("app.services.email_service.send_password_reset_email") as send:
        assert client.post(FORGOT_PATH, json={"correo": "reset.ok@example.com"}).status_code == 200
    raw = send.call_args.kwargs["reset_url"].split("token=")[1]

    with patch("app.services.email_service.send_password_changed_notice") as changed:
        response = client.post(
            RESET_PATH,
            json={"token": raw, "clave": CLAVE_NUEVA, "claveConfirmacion": CLAVE_NUEVA},
        )
    assert response.status_code == 200, response.text
    changed.assert_called_once()

    # Token no reutilizable
    again = client.post(
        RESET_PATH,
        json={"token": raw, "clave": CLAVE_NUEVA, "claveConfirmacion": CLAVE_NUEVA},
    )
    assert again.status_code == 400

    # Login con clave vieja falla; nueva OK
    old = client.post(
        "/auth/login",
        data={"username": "reset.ok@example.com", "password": CLAVE_OK},
    )
    assert old.status_code == 401
    new = client.post(
        "/auth/login",
        data={"username": "reset.ok@example.com", "password": CLAVE_NUEVA},
    )
    assert new.status_code == 200
    assert new.json()["rol"] == "ciclista"
    assert user["idUsuario"]


def test_reset_token_expirado(client, db_session):
    _register(client, "reset.exp@example.com", "9109109104")
    with patch("app.services.email_service.send_password_reset_email") as send:
        assert client.post(FORGOT_PATH, json={"correo": "reset.exp@example.com"}).status_code == 200
    raw = send.call_args.kwargs["reset_url"].split("token=")[1]
    row = (
        db_session.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == _hash_token(raw))
        .one()
    )
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    response = client.post(
        RESET_PATH,
        json={"token": raw, "clave": CLAVE_NUEVA, "claveConfirmacion": CLAVE_NUEVA},
    )
    assert response.status_code == 400
    assert "expir" in response.json()["detail"].lower()


def test_reset_clave_debil_422(client):
    _register(client, "reset.weak@example.com", "9109109105")
    with patch("app.services.email_service.send_password_reset_email") as send:
        assert client.post(FORGOT_PATH, json={"correo": "reset.weak@example.com"}).status_code == 200
    raw = send.call_args.kwargs["reset_url"].split("token=")[1]
    response = client.post(
        RESET_PATH,
        json={"token": raw, "clave": "debileee1", "claveConfirmacion": "debileee1"},
    )
    assert response.status_code == 422


def test_forgot_fallo_envio_igual_responde_generico(client, monkeypatch):
    """Si el proveedor falla, send_email traga el error y el endpoint sigue con el mensaje genérico."""
    _register(client, "reset.failmail@example.com", "9109109106")

    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    with patch(
        "app.services.email_service._send_resend",
        side_effect=RuntimeError("resend down"),
    ):
        response = client.post(FORGOT_PATH, json={"correo": "reset.failmail@example.com"})
    assert response.status_code == 200
    assert response.json()["message"] == FORGOT_PASSWORD_MESSAGE


def test_provider_brevo_antes_que_resend(monkeypatch):
    from app.services import email_service

    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    assert email_service._provider() == "brevo"


def test_brevo_no_usa_smtp_from(monkeypatch):
    """SMTP_FROM de Gmail no debe pisar el remitente verificado en Brevo."""
    from app.services import email_service

    monkeypatch.setenv("SMTP_FROM", "VOY <parqueaderovoy@gmail.com>")
    monkeypatch.delenv("BREVO_FROM", raising=False)
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    assert email_service._from_address(provider="brevo") == "VOY <facumaiki@gmail.com>"


def test_brevo_from_explicito(monkeypatch):
    from app.services import email_service

    monkeypatch.setenv("BREVO_FROM", "VOY <otro-verificado@example.com>")
    monkeypatch.setenv("SMTP_FROM", "VOY <parqueaderovoy@gmail.com>")
    assert email_service._from_address(provider="brevo") == "VOY <otro-verificado@example.com>"
