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


def test_register_normaliza_correo_minusculas(client):
    response = client.post(
        REGISTER_PATH,
        json=_payload(
            documento="8008008008",
            correo="Ana.Ciclista@Example.COM",
        ),
    )
    assert response.status_code == 201, response.text
    assert response.json()["correo"] == "ana.ciclista@example.com"


def test_register_luego_login_con_correo_y_documento(client):
    assert client.post(REGISTER_PATH, json=_payload()).status_code == 201

    by_email = client.post(
        "/auth/login",
        data={"username": "ana@example.com", "password": CLAVE_OK},
    )
    assert by_email.status_code == 200, by_email.text
    assert by_email.json()["rol"] == "ciclista"

    by_doc = client.post(
        "/auth/login",
        data={"username": "1001001001", "password": CLAVE_OK},
    )
    assert by_doc.status_code == 200, by_doc.text
    assert by_doc.json()["rol"] == "ciclista"


def test_login_correo_case_insensitive_tras_registro(client):
    assert (
        client.post(
            REGISTER_PATH,
            json=_payload(documento="9009009009", correo="Mixed.Case@Example.COM"),
        ).status_code
        == 201
    )
    response = client.post(
        "/auth/login",
        data={"username": "mixed.case@example.com", "password": CLAVE_OK},
    )
    assert response.status_code == 200, response.text
    assert response.json()["rol"] == "ciclista"

    response_upper = client.post(
        "/auth/login",
        data={"username": "Mixed.Case@Example.COM", "password": CLAVE_OK},
    )
    assert response_upper.status_code == 200, response_upper.text


def test_register_login_clave_10_chars(client):
    """Regresión: clave de 10 caracteres (caso reportado) registra y autentica."""
    clave = "Abcdefg1Xy"
    assert len(clave) == 10
    correo = "diez.chars@example.com"
    assert (
        client.post(
            REGISTER_PATH,
            json=_payload(documento="1010101010", correo=correo, clave=clave),
        ).status_code
        == 201
    )
    login = client.post("/auth/login", data={"username": correo, "password": clave})
    assert login.status_code == 200, login.text
    assert login.json()["rol"] == "ciclista"


def test_login_falla_si_correo_tiene_typo_respecto_al_registro(client):
    """Regresión APP-54: registrado sivecat13…, login con sivercat13… → 401."""
    registrado = "sivecat13@example.com"
    typo_login = "sivercat13@example.com"
    assert (
        client.post(
            REGISTER_PATH,
            json=_payload(documento="1313131313", correo=registrado, clave="ClaveSegura1"),
        ).status_code
        == 201
    )
    bad = client.post(
        "/auth/login",
        data={"username": typo_login, "password": "ClaveSegura1"},
    )
    assert bad.status_code == 401
    good = client.post(
        "/auth/login",
        data={"username": registrado, "password": "ClaveSegura1"},
    )
    assert good.status_code == 200, good.text


def test_login_acepta_correo_legado_con_mayusculas(client, db_session):
    """Legados en BD con mayúsculas siguen pudiendo iniciar sesión (sin migrar filas)."""
    from app.auth.security import get_password_hash
    from app.models.usuario_model import Usuario

    legacy = Usuario(
        nombre="Legacy",
        tipo_documento="CC",
        documento="1414141414",
        correo="USERCODE.LEGACY@Example.COM",
        telefono=None,
        clave_hash=get_password_hash(CLAVE_OK),
        id_rol=1,
        estado="activo",
        acepta_tratamiento_datos=True,
    )
    db_session.add(legacy)
    db_session.commit()

    response = client.post(
        "/auth/login",
        data={"username": "usercode.legacy@example.com", "password": CLAVE_OK},
    )
    assert response.status_code == 200, response.text
    assert response.json()["rol"] == "ciclista"


def test_register_devuelve_token_de_sesion(client):
    response = client.post(
        REGISTER_PATH,
        json=_payload(documento="1515151515", correo="token.registro@example.com"),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["rol"] == "ciclista"
    assert body["access_token"]
    me = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200, me.text
    assert me.json()["correo"] == "token.registro@example.com"
    assert me.json()["idUsuario"] == body["idUsuario"]
