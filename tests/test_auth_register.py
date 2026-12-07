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


def test_register_clave_sin_mayuscula_rechazada(client):
    response = client.post(
        REGISTER_PATH,
        json=_payload(documento="4004004004", correo="weak-upper@example.com", clave="clavesegura1"),
    )
    assert response.status_code == 422
    assert "mayúscula" in response.text.lower() or "mayuscula" in response.text.lower()


def test_register_clave_sin_minuscula_rechazada(client):
    response = client.post(
        REGISTER_PATH,
        json=_payload(documento="5005005005", correo="weak-lower@example.com", clave="CLAVESEGURA1"),
    )
    assert response.status_code == 422
    assert "minúscula" in response.text.lower() or "minuscula" in response.text.lower()


def test_register_clave_sin_numero_rechazada(client):
    response = client.post(
        REGISTER_PATH,
        json=_payload(documento="6006006006", correo="weak-digit@example.com", clave="ClaveSegura"),
    )
    assert response.status_code == 422
    assert "número" in response.text.lower() or "numero" in response.text.lower()


def test_register_clave_con_espacios_rechazada(client):
    response = client.post(
        REGISTER_PATH,
        json=_payload(documento="7007007007", correo="weak-space@example.com", clave="Clave Segura1"),
    )
    assert response.status_code == 422
    assert "espacios" in response.text.lower()
