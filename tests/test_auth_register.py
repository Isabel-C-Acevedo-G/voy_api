"""Regresión: POST /auth/register no permite escalada de privilegios vía idRol."""

REGISTER_PATH = "/auth/register"
CLAVE_OK = "ClaveSegura1"


def _payload(**overrides):
    base = {
        "nombre": "Ana Ciclista",
        "tipoDocumento": "CC",
        "documento": "1001001001",
        "correo": "ana@example.com",
        "telefono": "3001234567",
        "clave": CLAVE_OK,
        "aceptaTratamientoDatos": True,
    }
    base.update(overrides)
    return base


def test_register_normal_asigna_ciclista(client, roles):
    response = client.post(REGISTER_PATH, json=_payload())
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["idRol"] == roles["ciclista"]
    assert body["correo"] == "ana@example.com"
    assert body["estado"] == "activo"


def test_register_con_id_rol_admin_termina_como_ciclista(client, roles):
    response = client.post(
        REGISTER_PATH,
        json=_payload(
            documento="2002002002",
            correo="falso-admin@example.com",
            idRol=roles["administrador"],
        ),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["idRol"] == roles["ciclista"]
    assert body["idRol"] != roles["administrador"]


def test_register_con_id_rol_vigilante_termina_como_ciclista(client, roles):
    response = client.post(
        REGISTER_PATH,
        json=_payload(
            documento="3003003003",
            correo="falso-vigilante@example.com",
            idRol=roles["vigilante"],
        ),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["idRol"] == roles["ciclista"]
    assert body["idRol"] != roles["vigilante"]


def test_register_duplicado_correo_conflicto(client):
    assert client.post(REGISTER_PATH, json=_payload()).status_code == 201
    response = client.post(
        REGISTER_PATH,
        json=_payload(documento="9999999999", correo="ana@example.com"),
    )
    assert response.status_code == 409
