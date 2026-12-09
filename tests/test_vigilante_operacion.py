"""Vigilante: ingreso con o sin reserva, e incidentes visibles también para el admin."""
from app.auth.security import get_password_hash
from app.models.espacio_model import Espacio
from app.models.usuario_model import Usuario

CLAVE_OK = "ClaveSegura1"


def _registrar(client, documento: str, correo: str) -> dict:
    response = client.post(
        "/auth/register",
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


def _staff(db_session, roles, *, rol: str, documento: str, correo: str, nombre: str) -> None:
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


def _login(client, correo: str) -> str:
    response = client.post("/auth/login", data={"username": correo, "password": CLAVE_OK})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_vigilante_ingresa_sin_reserva_o_con_reserva_activa(client, db_session, roles):
    ciclista = _registrar(client, "4404404401", "ciclo.ingreso@example.com")
    _staff(
        db_session,
        roles,
        rol="vigilante",
        documento="4404404402",
        correo="vig.ingreso@example.com",
        nombre="Vig Ingreso",
    )
    token_c = ciclista["access_token"]
    token_v = _login(client, "vig.ingreso@example.com")

    for codigo in ("B-01", "B-02"):
        db_session.add(Espacio(codigo=codigo, estado="libre", activo=True))
    db_session.commit()
    espacio_reserva = db_session.query(Espacio).filter(Espacio.codigo == "B-01").one()

    bici_reserva = client.post(
        "/bicicletas",
        json={
            "idPropietario": ciclista["idUsuario"],
            "marca": "Trek",
            "modelo": "FX",
            "color": "verde",
            "numeroSerie": "SER-RES-01",
        },
        headers=_auth(token_c),
    )
    assert bici_reserva.status_code == 201, bici_reserva.text
    bici_suelta = client.post(
        "/bicicletas",
        json={
            "idPropietario": ciclista["idUsuario"],
            "marca": "Giant",
            "modelo": "Escape",
            "color": "negro",
            "numeroSerie": "SER-SOL-01",
        },
        headers=_auth(token_c),
    )
    assert bici_suelta.status_code == 201, bici_suelta.text

    reserva = client.post(
        "/reservas",
        json={"idEspacio": espacio_reserva.id_espacio, "idUsuario": ciclista["idUsuario"]},
        headers=_auth(token_c),
    )
    assert reserva.status_code == 201, reserva.text
    id_reserva = reserva.json()["idReserva"]

    activas = client.get("/reservas", params={"estado": "activa"}, headers=_auth(token_v))
    assert activas.status_code == 200, activas.text
    assert id_reserva in [item["idReserva"] for item in activas.json()]

    con_reserva = client.post(
        "/ingresos",
        json={
            "idBicicleta": bici_reserva.json()["idBicicleta"],
            "idVigilante": 1,
            "idReserva": id_reserva,
        },
        headers=_auth(token_v),
    )
    assert con_reserva.status_code == 201, con_reserva.text
    assert con_reserva.json()["idReserva"] == id_reserva
    assert con_reserva.json()["idEspacio"] == espacio_reserva.id_espacio

    sin_reserva = client.post(
        "/ingresos",
        json={
            "idBicicleta": bici_suelta.json()["idBicicleta"],
            "idVigilante": 1,
            "idReserva": None,
        },
        headers=_auth(token_v),
    )
    assert sin_reserva.status_code == 201, sin_reserva.text
    assert sin_reserva.json()["idReserva"] is None


def test_vigilante_crea_y_ve_incidentes_y_admin_tambien(client, db_session, roles):
    ciclista = _registrar(client, "4404404411", "ciclo.inc@example.com")
    _staff(
        db_session,
        roles,
        rol="vigilante",
        documento="4404404412",
        correo="vig.inc@example.com",
        nombre="Vig Inc",
    )
    _staff(
        db_session,
        roles,
        rol="administrador",
        documento="4404404413",
        correo="admin.inc@example.com",
        nombre="Admin Inc",
    )
    token_c = ciclista["access_token"]
    token_v = _login(client, "vig.inc@example.com")
    token_a = _login(client, "admin.inc@example.com")

    assert client.get("/incidentes", headers=_auth(token_c)).status_code == 403
    assert client.get("/usuarios", headers=_auth(token_c)).status_code == 403

    usuarios = client.get("/usuarios", params={"estado": "activo"}, headers=_auth(token_v))
    assert usuarios.status_code == 200, usuarios.text
    assert ciclista["idUsuario"] in [item["idUsuario"] for item in usuarios.json()]

    creado = client.post(
        "/incidentes",
        json={
            "tipo": "otro",
            "descripcion": "Prueba de acceso del vigilante",
            "idResponsable": 1,
            "idUsuarioInvolucrado": ciclista["idUsuario"],
        },
        headers=_auth(token_v),
    )
    assert creado.status_code == 201, creado.text
    id_incidente = creado.json()["idIncidente"]
    assert creado.json()["estado"] == "abierto"

    vistos = client.get("/incidentes", headers=_auth(token_v))
    assert vistos.status_code == 200, vistos.text
    assert id_incidente in [item["idIncidente"] for item in vistos.json()]

    informe = client.get("/incidentes", headers=_auth(token_a))
    assert informe.status_code == 200, informe.text
    assert id_incidente in [item["idIncidente"] for item in informe.json()]
