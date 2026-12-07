"""Regresión: cambio de correo en perfil propio con claveActual; sin idRol/IDOR."""

CLAVE_OK = "ClaveSegura1"
REGISTER_PATH = "/auth/register"


def _register(client, **overrides):
    base = {
        "nombre": "Perfil User",
        "tipoDocumento": "CC",
        "documento": "5555555555",
        "correo": "perfil.user@example.com",
        "telefono": "3001112233",
        "clave": CLAVE_OK,
        "aceptaTratamientoDatos": True,
    }
    base.update(overrides)
    response = client.post(REGISTER_PATH, json=base)
    assert response.status_code == 201, response.text
    return response.json()


def _login(client, username: str, password: str = CLAVE_OK):
    response = client.post("/auth/login", data={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_perfil_cambia_correo_con_clave_y_reemite_token(client):
    user = _register(client)
    token = _login(client, "perfil.user@example.com")["access_token"]
    nuevo = "perfil.nuevo@example.com"

    response = client.patch(
        f"/usuarios/{user['idUsuario']}",
        json={"correo": nuevo, "claveActual": CLAVE_OK, "nombre": "Perfil User"},
        headers=_auth_headers(token),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["correo"] == nuevo
    assert body.get("accessToken")
    assert body.get("rol") == "ciclista"

    # login con correo nuevo OK; viejo falla
    assert _login(client, nuevo)["rol"] == "ciclista"
    bad = client.post(
        "/auth/login",
        data={"username": "perfil.user@example.com", "password": CLAVE_OK},
    )
    assert bad.status_code == 401

    # sesión con token reemitido sigue válida (/auth/me)
    me = client.get("/auth/me", headers=_auth_headers(body["accessToken"]))
    assert me.status_code == 200
    assert me.json()["correo"] == nuevo


def test_perfil_correo_duplicado_409(client):
    _register(client, documento="6666666666", correo="ya.existe@example.com")
    user = _register(client, documento="7777777777", correo="otro.perfil@example.com")
    token = _login(client, "otro.perfil@example.com")["access_token"]

    response = client.patch(
        f"/usuarios/{user['idUsuario']}",
        json={"correo": "ya.existe@example.com", "claveActual": CLAVE_OK},
        headers=_auth_headers(token),
    )
    assert response.status_code == 409
    assert "correo" in response.json()["detail"].lower()


def test_perfil_clave_actual_incorrecta(client):
    user = _register(client, documento="8888888888", correo="clave.mala@example.com")
    token = _login(client, "clave.mala@example.com")["access_token"]

    response = client.patch(
        f"/usuarios/{user['idUsuario']}",
        json={"correo": "clave.nueva@example.com", "claveActual": "ClaveIncorrecta1"},
        headers=_auth_headers(token),
    )
    assert response.status_code == 401
    assert "clave" in response.json()["detail"].lower()


def test_perfil_patch_ignora_id_rol_y_estado(client, roles):
    user = _register(client, documento="9999000001", correo="sin.escalar@example.com")
    token = _login(client, "sin.escalar@example.com")["access_token"]
    admin_id = roles["administrador"]

    response = client.patch(
        f"/usuarios/{user['idUsuario']}",
        json={"nombre": "Sin Escalar", "idRol": admin_id, "estado": "inactivo"},
        headers=_auth_headers(token),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["idRol"] == roles["ciclista"]
    assert body["estado"] == "activo"
    assert body["nombre"] == "Sin Escalar"


def test_perfil_otro_usuario_no_cambia_correo_ajeno(client):
    victima = _register(client, documento="9999000002", correo="victima@example.com")
    _register(client, documento="9999000003", correo="atacante@example.com")
    token_atacante = _login(client, "atacante@example.com")["access_token"]

    response = client.patch(
        f"/usuarios/{victima['idUsuario']}",
        json={"correo": "hackeado@example.com", "claveActual": CLAVE_OK},
        headers=_auth_headers(token_atacante),
    )
    assert response.status_code == 403


def test_perfil_token_viejo_sigue_valido_por_uid_tras_cambio(client):
    """Tras cambiar correo, el JWT anterior (con uid) aún autentica."""
    user = _register(client, documento="9999000004", correo="uid.viejo@example.com")
    old = _login(client, "uid.viejo@example.com")
    old_token = old["access_token"]

    patched = client.patch(
        f"/usuarios/{user['idUsuario']}",
        json={"correo": "uid.nuevo@example.com", "claveActual": CLAVE_OK},
        headers=_auth_headers(old_token),
    )
    assert patched.status_code == 200, patched.text

    me = client.get("/auth/me", headers=_auth_headers(old_token))
    assert me.status_code == 200
    assert me.json()["correo"] == "uid.nuevo@example.com"
