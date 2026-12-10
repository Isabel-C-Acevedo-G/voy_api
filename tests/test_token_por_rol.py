"""Cada rol recibe un JWT con audiencia propia y no reutiliza el de otro rol."""
from jose import jwt

from app.auth.security import ALGORITHM, AUDIENCE_POR_ROL, SECRET_KEY
from app.models.usuario_model import Usuario

CLAVE_OK = "ClaveSegura1"
REGISTER_PATH = "/auth/register"


def _payload(**overrides):
    base = {
        "nombre": "Ana Ciclista",
        "tipoDocumento": "CC",
        "documento": "7107107101",
        "correo": "token.rol@example.com",
        "telefono": "3001234567",
        "clave": CLAVE_OK,
        "aceptaTratamientoDatos": True,
    }
    base.update(overrides)
    return base


def _claims(token: str) -> dict:
    return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM], options={"verify_aud": False})


def _staff(db_session, roles, *, rol: str, documento: str, correo: str):
    from app.auth.security import get_password_hash

    db_session.add(
        Usuario(
            nombre=rol.title(),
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


def _login(client, correo: str) -> dict:
    response = client.post("/auth/login", data={"username": correo, "password": CLAVE_OK})
    assert response.status_code == 200, response.text
    return response.json()


def test_cada_rol_firma_una_audiencia_distinta(client, db_session, roles):
    assert client.post(REGISTER_PATH, json=_payload()).status_code == 201
    _staff(db_session, roles, rol="vigilante", documento="7107107102", correo="vig.token@example.com")
    _staff(db_session, roles, rol="administrador", documento="7107107103", correo="admin.token@example.com")

    tokens = {
        "ciclista": _login(client, "token.rol@example.com")["access_token"],
        "vigilante": _login(client, "vig.token@example.com")["access_token"],
        "administrador": _login(client, "admin.token@example.com")["access_token"],
    }
    assert len(set(tokens.values())) == 3

    for rol, token in tokens.items():
        claims = _claims(token)
        assert claims["rol"] == rol
        assert claims["aud"] == AUDIENCE_POR_ROL[rol]
        me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200


def test_token_de_otro_rol_deja_de_servir(client, db_session, roles):
    registro = client.post(REGISTER_PATH, json=_payload(documento="7107107104", correo="cambia.rol@example.com"))
    assert registro.status_code == 201, registro.text
    usuario_id = registro.json()["idUsuario"]
    token_ciclista = _login(client, "cambia.rol@example.com")["access_token"]

    usuario = db_session.query(Usuario).filter(Usuario.id_usuario == usuario_id).one()
    usuario.id_rol = roles["vigilante"]
    db_session.commit()

    rechazado = client.get("/auth/me", headers={"Authorization": f"Bearer {token_ciclista}"})
    assert rechazado.status_code == 401
    assert "rol" in rechazado.json()["detail"].lower()

    nuevo = _login(client, "cambia.rol@example.com")
    assert nuevo["rol"] == "vigilante"
    assert _claims(nuevo["access_token"])["aud"] == "voy-vigilante"
    assert nuevo["access_token"] != token_ciclista
    ok = client.get("/auth/me", headers={"Authorization": f"Bearer {nuevo['access_token']}"})
    assert ok.status_code == 200
