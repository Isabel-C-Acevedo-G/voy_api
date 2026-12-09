"""Correo asíncrono al crear una reserva de ciclista. No tumba el alta."""
from unittest.mock import patch

from app.models.espacio_model import Espacio

REGISTER_PATH = "/auth/register"
CLAVE_OK = "ClaveSegura1"


def _registrar(client, documento: str, correo: str) -> dict:
    response = client.post(
        REGISTER_PATH,
        json={
            "nombre": "Ana Ciclista",
            "tipoDocumento": "CC",
            "documento": documento,
            "correo": correo,
            "telefono": "3001234567",
            "clave": CLAVE_OK,
            "aceptaTratamientoDatos": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _espacio_libre(db_session) -> Espacio:
    espacio = Espacio(codigo="A-01", estado="libre", activo=True)
    db_session.add(espacio)
    db_session.commit()
    db_session.refresh(espacio)
    return espacio


def test_reserva_ciclista_encola_aviso(client, db_session):
    body = _registrar(client, "1616161616", "reserva.mail@example.com")
    espacio = _espacio_libre(db_session)
    captured: dict = {}

    def fake_send(*, to, subject, text, html):
        captured.update(to=to, subject=subject, text=text, html=html)

    with patch("app.services.email_service.send_email", side_effect=fake_send):
        response = client.post(
            "/reservas",
            json={"idEspacio": espacio.id_espacio, "idUsuario": 999},
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
    assert response.status_code == 201, response.text
    assert response.json()["idUsuario"] == body["idUsuario"]
    assert captured["to"] == "reserva.mail@example.com"
    assert captured["subject"] == "Reserva creada en el parqueadero VOY"
    assert "Realizaste una reserva en el parqueadero VOY." in captured["text"]
    assert "Parqueadero: VOY" in captured["text"]
    assert "Espacio: A-01" in captured["text"]
    assert "Fecha y hora (America/Medellin):" in captured["text"]
    assert "Válida hasta (America/Medellin):" in captured["text"]


def test_reserva_se_crea_si_el_correo_falla(client, db_session, monkeypatch):
    body = _registrar(client, "1717171717", "reserva.fail@example.com")
    espacio = _espacio_libre(db_session)
    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test")
    with patch(
        "app.services.email_service._send_brevo",
        side_effect=RuntimeError("brevo down"),
    ):
        response = client.post(
            "/reservas",
            json={"idEspacio": espacio.id_espacio, "idUsuario": body["idUsuario"]},
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
    assert response.status_code == 201, response.text
    assert response.json()["estado"] == "activa"
    assert response.json()["idEspacio"] == espacio.id_espacio
