"""Validación deliverability + correos de bienvenida/login (mocks, sin red)."""
from unittest.mock import patch

import pytest
from email_validator import EmailSyntaxError, EmailUndeliverableError
from fastapi import BackgroundTasks

from app.services import email_service
from app.services.correo_validation import (
    EMAIL_INVALID_CODE,
    EMAIL_INVALID_MESSAGE,
    validate_correo_registrable,
)

REGISTER_PATH = "/auth/register"
CLAVE_OK = "ClaveSegura1"


def _payload(**overrides):
    base = {
        "nombre": "Correo Tester",
        "tipoDocumento": "CC",
        "documento": "2202202202",
        "correo": "correo.tester@example.com",
        "telefono": "3001234567",
        "clave": CLAVE_OK,
        "aceptaTratamientoDatos": True,
    }
    base.update(overrides)
    return base


def test_formato_invalido_422(monkeypatch):
    monkeypatch.setenv("VOY_EMAIL_CHECK_DELIVERABILITY", "1")

    def boom(email, **kwargs):
        raise EmailSyntaxError("bad")

    with patch("app.services.correo_validation.validate_email", side_effect=boom):
        with pytest.raises(Exception) as excinfo:
            validate_correo_registrable("no-es-correo")
    assert excinfo.value.status_code == 422
    assert excinfo.value.detail["code"] == EMAIL_INVALID_CODE


def test_dominio_inexistente_mock_dns_422(monkeypatch):
    monkeypatch.setenv("VOY_EMAIL_CHECK_DELIVERABILITY", "1")

    def boom(email, **kwargs):
        raise EmailUndeliverableError("The domain name does not exist.")

    with patch("app.services.correo_validation.validate_email", side_effect=boom):
        with pytest.raises(Exception) as excinfo:
            validate_correo_registrable("user@dominio-que-no-existe.invalid")
    assert excinfo.value.status_code == 422
    assert excinfo.value.detail["code"] == EMAIL_INVALID_CODE
    assert EMAIL_INVALID_MESSAGE in excinfo.value.detail["message"]


def test_fallo_dns_infra_no_tumba_fail_open(monkeypatch):
    monkeypatch.setenv("VOY_EMAIL_CHECK_DELIVERABILITY", "1")

    def boom(email, **kwargs):
        raise RuntimeError("resolver broken")

    with patch("app.services.correo_validation.validate_email", side_effect=boom):
        assert validate_correo_registrable("User@Algo.COM") == "user@algo.com"


def test_register_dominio_inexistente_via_api(client, monkeypatch):
    monkeypatch.setenv("VOY_EMAIL_CHECK_DELIVERABILITY", "1")

    def boom(email, **kwargs):
        raise EmailUndeliverableError("NXDOMAIN")

    # Dominio con sintaxis OK para EmailStr; deliverability se mockea.
    with patch("app.services.correo_validation.validate_email", side_effect=boom):
        response = client.post(
            REGISTER_PATH,
            json=_payload(documento="2202202204", correo="a@nodns-xyzabc.com"),
        )
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert isinstance(detail, dict)
    assert detail["code"] == EMAIL_INVALID_CODE


def test_register_exitoso_dispara_bienvenida(client):
    with patch("app.services.email_service.send_welcome_email") as welcome:
        response = client.post(
            REGISTER_PATH,
            json=_payload(documento="2202202205", correo="bienvenida@example.com"),
        )
        assert response.status_code == 201, response.text
        welcome.assert_called_once()
        assert welcome.call_args.kwargs["to"] == "bienvenida@example.com"


def test_login_exitoso_dispara_aviso_con_fecha(client):
    assert (
        client.post(
            REGISTER_PATH,
            json=_payload(documento="2202202206", correo="login.aviso@example.com"),
        ).status_code
        == 201
    )
    with patch("app.services.email_service.send_login_security_notice") as notice:
        response = client.post(
            "/auth/login",
            data={"username": "login.aviso@example.com", "password": CLAVE_OK},
            headers={"User-Agent": "VoyTestBrowser/1.0"},
        )
        assert response.status_code == 200, response.text
        notice.assert_called_once()
        kwargs = notice.call_args.kwargs
        assert kwargs["to"] == "login.aviso@example.com"
        assert kwargs.get("user_agent") == "VoyTestBrowser/1.0"
        subject, text, html = __import__(
            "app.services.email_templates", fromlist=["login_security_email"]
        ).login_security_email(
            "X",
            "07/12/2026 01:00:00",
            ip="1.2.3.4",
            user_agent="Mozilla/5.0",
        )
        assert "America/Medellin" in text
        assert "America/Bogota" not in text
        assert "IP aproximada" not in text and "IP aproximada" not in html
        assert "Navegador" not in text and "Navegador" not in html
        assert "Nuevo inicio" in subject


def test_login_fallido_no_envia_correo(client):
    assert (
        client.post(
            REGISTER_PATH,
            json=_payload(documento="2202202207", correo="login.fail@example.com"),
        ).status_code
        == 201
    )
    with patch("app.services.email_service.send_login_security_notice") as notice:
        bad = client.post(
            "/auth/login",
            data={"username": "login.fail@example.com", "password": "ClaveMala99"},
        )
        assert bad.status_code == 401
        notice.assert_not_called()


def test_smtp_timeout_no_impide_registro_ni_login(client):
    """Fallo/timeout de SMTP no tumba registro ni login; wrappers tragan errores."""
    with patch.object(email_service, "_provider", return_value="smtp"):
        with patch.object(email_service, "_send_smtp", side_effect=TimeoutError("slow")):
            email_service.send_welcome_email(to="a@example.com", nombre="Ana")
            email_service.send_login_security_notice(to="a@example.com", nombre="Ana")

    with patch("app.services.email_service.send_welcome_email") as welcome:
        welcome.return_value = None
        assert (
            client.post(
                REGISTER_PATH,
                json=_payload(documento="2202202208", correo="smtp.fail@example.com"),
            ).status_code
            == 201
        )

    with patch("app.services.email_service.send_login_security_notice") as notice:
        notice.return_value = None
        ok = client.post(
            "/auth/login",
            data={"username": "smtp.fail@example.com", "password": CLAVE_OK},
        )
        assert ok.status_code == 200


def test_login_no_espera_al_envio(client):
    """Login responde aunque la tarea de correo no se ejecute (solo se encola)."""
    assert (
        client.post(
            REGISTER_PATH,
            json=_payload(documento="2202202209", correo="async.login@example.com"),
        ).status_code
        == 201
    )

    enqueued: list = []

    def capture_add(self, func, *args, **kwargs):
        enqueued.append((func, args, kwargs))
        # No ejecutar: simula que el envío ocurre después de la respuesta.

    with patch("app.services.email_service.send_login_security_notice") as notice:
        with patch.object(BackgroundTasks, "add_task", capture_add):
            response = client.post(
                "/auth/login",
                data={"username": "async.login@example.com", "password": CLAVE_OK},
            )
        assert response.status_code == 200
        assert response.json()["rol"] == "ciclista"
        notice.assert_not_called()
        assert len(enqueued) == 1
        assert enqueued[0][0] is email_service.send_login_security_notice


def _usuario_staff(db_session, roles, *, rol: str, documento: str, correo: str, nombre: str):
    from app.auth.security import get_password_hash
    from app.models.usuario_model import Usuario

    db_session.add(
        Usuario(
            nombre=nombre,
            tipo_documento="CC",
            documento=documento,
            correo=correo,
            telefono=None,
            clave_hash=get_password_hash(CLAVE_OK),
            id_rol=roles[rol],
            estado="activo",
            acepta_tratamiento_datos=True,
        )
    )
    db_session.commit()


def test_login_staff_avisa_a_correo_voy(client, db_session, roles):
    """admin/vigilante no tienen buzón: el aviso va a parqueaderovoy, con rol y cuenta."""
    _usuario_staff(
        db_session,
        roles,
        rol="administrador",
        documento="3303303301",
        correo="admin.staff@example.com",
        nombre="Admin VOY",
    )
    _usuario_staff(
        db_session,
        roles,
        rol="vigilante",
        documento="3303303302",
        correo="vigilante.staff@example.com",
        nombre="Vigilante VOY",
    )
    captured: list[dict] = []

    def fake_send(*, to, subject, text, html):
        captured.append({"to": to, "subject": subject, "text": text, "html": html})

    with patch("app.services.email_service.send_email", side_effect=fake_send):
        admin = client.post(
            "/auth/login",
            data={"username": "admin.staff@example.com", "password": CLAVE_OK},
            headers={"User-Agent": "VoyTestBrowser/1.0"},
        )
        vig = client.post(
            "/auth/login",
            data={"username": "vigilante.staff@example.com", "password": CLAVE_OK},
            headers={"User-Agent": "VoyTestBrowser/1.0"},
        )
    assert admin.status_code == 200, admin.text
    assert vig.status_code == 200, vig.text
    assert [item["to"] for item in captured] == [
        "parqueaderovoy@gmail.com",
        "parqueaderovoy@gmail.com",
    ]
    assert "Rol: administrador" in captured[0]["text"]
    assert "Cuenta: admin.staff@example.com" in captured[0]["text"]
    assert "Rol: vigilante" in captured[1]["text"]
    assert "Cuenta: vigilante.staff@example.com" in captured[1]["text"]
    for item in captured:
        assert "America/Medellin" in item["text"]
        assert "America/Bogota" not in item["text"]
        assert "IP" not in item["text"] and "IP" not in item["html"]
        assert "Navegador" not in item["text"] and "Navegador" not in item["html"]
        assert "VoyTestBrowser" not in item["text"] and "VoyTestBrowser" not in item["html"]


def test_login_staff_entra_si_brevo_falla(client, db_session, roles, monkeypatch):
    _usuario_staff(
        db_session,
        roles,
        rol="administrador",
        documento="3303303303",
        correo="admin.failmail@example.com",
        nombre="Admin Fail",
    )
    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test")
    with patch("app.services.email_service._send_brevo", side_effect=RuntimeError("brevo down")):
        response = client.post(
            "/auth/login",
            data={"username": "admin.failmail@example.com", "password": CLAVE_OK},
        )
    assert response.status_code == 200, response.text
    assert response.json()["rol"] == "administrador"


def test_perfil_patch_correo_invalido_misma_validacion(client, monkeypatch):
    # Registro con deliverability off (conftest); luego se activa solo para el PATCH.
    reg = client.post(
        REGISTER_PATH,
        json=_payload(documento="2202202210", correo="perfil.val@example.com"),
    )
    assert reg.status_code == 201, reg.text
    token = client.post(
        "/auth/login",
        data={"username": "perfil.val@example.com", "password": CLAVE_OK},
    ).json()["access_token"]
    uid = reg.json()["idUsuario"]

    monkeypatch.setenv("VOY_EMAIL_CHECK_DELIVERABILITY", "1")

    def boom(email, **kwargs):
        raise EmailUndeliverableError("NXDOMAIN")

    with patch("app.services.correo_validation.validate_email", side_effect=boom):
        response = client.patch(
            f"/usuarios/{uid}",
            json={"correo": "x@nodns-xyzabc.com", "claveActual": CLAVE_OK},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == EMAIL_INVALID_CODE
