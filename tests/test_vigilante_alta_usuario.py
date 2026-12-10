"""El vigilante crea ciclistas. No crea admin ni vigilante. Teléfono de 10 dígitos."""
from app.auth.security import get_password_hash
from app.models.usuario_model import Usuario

CLAVE_OK = "ClaveSegura1"


def _staff(db_session, roles, *, rol: str, documento: str, correo: str) -> None:
    db_session.add(
        Usuario(
            nombre="Staff",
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


def _login(client, correo: str, clave: str = CLAVE_OK) -> str:
    response = client.post("/auth/login", data={"username": correo, "password": clave})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _alta(**extra) -> dict:
    body = {
        "nombre": "Nuevo Ciclista",
        "tipoDocumento": "CC",
        "documento": "6106106101",
        "correo": "nuevo.ciclista@example.com",
        "clave": CLAVE_OK,
        "aceptaTratamientoDatos": True,
    }
    body.update(extra)
    return body


def test_vigilante_crea_ciclista_y_rechaza_otros_roles(client, db_session, roles):
    _staff(
        db_session,
        roles,
        rol="vigilante",
        documento="6106106100",
        correo="vig.alta@example.com",
    )
    token = _login(client, "vig.alta@example.com")
    headers = _auth(token)

    creado = client.post(
        "/usuarios",
        json=_alta(telefono="3001234567"),
        headers=headers,
    )
    assert creado.status_code == 201, creado.text
    body = creado.json()
    assert body["idRol"] == roles["ciclista"]
    assert body["telefono"] == "3001234567"
    assert "clave" not in body
    assert _login(client, "nuevo.ciclista@example.com")

    sin_tel = client.post(
        "/usuarios",
        json=_alta(documento="6106106102", correo="sin.tel@example.com", telefono=""),
        headers=headers,
    )
    assert sin_tel.status_code == 201, sin_tel.text
    assert sin_tel.json()["telefono"] is None
    assert sin_tel.json()["idRol"] == roles["ciclista"]

    con_rol = client.post(
        "/usuarios",
        json=_alta(
            documento="6106106103",
            correo="con.rol@example.com",
            idRol=roles["ciclista"],
        ),
        headers=headers,
    )
    assert con_rol.status_code == 201, con_rol.text
    assert con_rol.json()["idRol"] == roles["ciclista"]

    for rol, documento, correo in (
        ("administrador", "6106106104", "no.admin@example.com"),
        ("vigilante", "6106106105", "no.vig@example.com"),
    ):
        antes = db_session.query(Usuario).count()
        rechazo = client.post(
            "/usuarios",
            json=_alta(documento=documento, correo=correo, idRol=roles[rol]),
            headers=headers,
        )
        assert rechazo.status_code == 403, rechazo.text
        db_session.expire_all()
        assert db_session.query(Usuario).count() == antes
        assert (
            client.post("/auth/login", data={"username": correo, "password": CLAVE_OK}).status_code
            == 401
        )

    corto = client.post(
        "/usuarios",
        json=_alta(documento="6106106106", correo="tel.corto@example.com", telefono="300123456"),
        headers=headers,
    )
    assert corto.status_code == 422
    assert "10" in corto.text


def test_ciclista_y_anonimo_no_crean_usuario(client, roles):
    registro = client.post(
        "/auth/register",
        json={
            "nombre": "Ciclista",
            "tipoDocumento": "CC",
            "documento": "6106106199",
            "correo": "ciclo.alta@example.com",
            "clave": CLAVE_OK,
            "aceptaTratamientoDatos": True,
        },
    )
    assert registro.status_code == 201, registro.text
    token = registro.json()["access_token"]

    como_ciclista = client.post(
        "/usuarios",
        json=_alta(documento="6106106198", correo="otro.alta@example.com"),
        headers=_auth(token),
    )
    assert como_ciclista.status_code == 403

    anonimo = client.post(
        "/usuarios",
        json=_alta(documento="6106106197", correo="anon.alta@example.com"),
    )
    assert anonimo.status_code == 401
    assert roles["ciclista"]
