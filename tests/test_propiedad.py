"""Propiedad: ciclista ajeno 403, propio permitido, admin permitido, anónimo 401."""
from app.auth.security import get_password_hash
from app.models.espacio_model import Espacio
from app.models.usuario_model import Usuario

CLAVE_OK = "ClaveSegura1"


def _registrar(client, documento: str, correo: str) -> dict:
    response = client.post(
        "/auth/register",
        json={
            "nombre": "Ciclista Prueba",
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


def _bici(client, token: str, serie: str) -> dict:
    response = client.post(
        "/bicicletas",
        json={
            "idPropietario": 0,
            "marca": "Trek",
            "modelo": "FX",
            "color": "verde",
            "numeroSerie": serie,
        },
        headers=_auth(token),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_bicicletas_solo_propias_para_ciclista_admin_todas_vigilante_lee(client, db_session, roles):
    dueno = _registrar(client, "5205205201", "dueno.bici@example.com")
    ajeno = _registrar(client, "5205205202", "ajeno.bici@example.com")
    _staff(
        db_session,
        roles,
        rol="administrador",
        documento="5205205203",
        correo="admin.bici@example.com",
        nombre="Admin Bici",
    )
    _staff(
        db_session,
        roles,
        rol="vigilante",
        documento="5205205204",
        correo="vig.bici@example.com",
        nombre="Vig Bici",
    )
    token_dueno = dueno["access_token"]
    token_ajeno = ajeno["access_token"]
    token_admin = _login(client, "admin.bici@example.com")
    token_vig = _login(client, "vig.bici@example.com")
    bici = _bici(client, token_dueno, "SER-PROP-01")
    id_bici = bici["idBicicleta"]

    assert client.get(f"/bicicletas/{id_bici}").status_code == 401
    assert client.patch(f"/bicicletas/{id_bici}", json={"color": "rojo"}).status_code == 401

    ajeno_get = client.get(f"/bicicletas/{id_bici}", headers=_auth(token_ajeno))
    assert ajeno_get.status_code == 403
    ajeno_patch = client.patch(
        f"/bicicletas/{id_bici}",
        json={"color": "rojo"},
        headers=_auth(token_ajeno),
    )
    assert ajeno_patch.status_code == 403
    ajeno_lista = client.get(
        "/bicicletas",
        params={"idPropietario": dueno["idUsuario"]},
        headers=_auth(token_ajeno),
    )
    assert ajeno_lista.status_code == 403
    suyas = client.get("/bicicletas", headers=_auth(token_ajeno))
    assert suyas.status_code == 200
    assert id_bici not in [item["idBicicleta"] for item in suyas.json()]

    propia = client.get(f"/bicicletas/{id_bici}", headers=_auth(token_dueno))
    assert propia.status_code == 200
    editada = client.patch(
        f"/bicicletas/{id_bici}",
        json={"color": "azul"},
        headers=_auth(token_dueno),
    )
    assert editada.status_code == 200, editada.text
    assert editada.json()["color"] == "azul"

    assert client.get(f"/bicicletas/{id_bici}", headers=_auth(token_admin)).status_code == 200
    admin_patch = client.patch(
        f"/bicicletas/{id_bici}",
        json={"color": "negro"},
        headers=_auth(token_admin),
    )
    assert admin_patch.status_code == 200, admin_patch.text
    assert admin_patch.json()["color"] == "negro"
    todas = client.get("/bicicletas", headers=_auth(token_admin))
    assert todas.status_code == 200
    assert id_bici in [item["idBicicleta"] for item in todas.json()]

    assert client.get(f"/bicicletas/{id_bici}", headers=_auth(token_vig)).status_code == 200
    vig_lista = client.get("/bicicletas", headers=_auth(token_vig))
    assert vig_lista.status_code == 200
    assert id_bici in [item["idBicicleta"] for item in vig_lista.json()]
    assert (
        client.patch(
            f"/bicicletas/{id_bici}",
            json={"color": "blanco"},
            headers=_auth(token_vig),
        ).status_code
        == 403
    )
    creada_por_vig = client.post(
        "/bicicletas",
        json={
            "idPropietario": dueno["idUsuario"],
            "marca": "Giant",
            "modelo": "Escape",
            "color": "gris",
            "numeroSerie": "SER-VIG-SI",
        },
        headers=_auth(token_vig),
    )
    assert creada_por_vig.status_code == 201, creada_por_vig.text
    assert creada_por_vig.json()["idPropietario"] == dueno["idUsuario"]

    no_ciclista = client.post(
        "/bicicletas",
        json={
            "idPropietario": 0,
            "marca": "Giant",
            "modelo": "Escape",
            "color": "gris",
            "numeroSerie": "SER-VIG-NO",
        },
        headers=_auth(token_vig),
    )
    assert no_ciclista.status_code == 404

    admin_row = db_session.query(Usuario).filter(Usuario.correo == "admin.bici@example.com").one()
    dueno_staff = client.post(
        "/bicicletas",
        json={
            "idPropietario": admin_row.id_usuario,
            "marca": "Giant",
            "modelo": "Escape",
            "color": "gris",
            "numeroSerie": "SER-VIG-STAFF",
        },
        headers=_auth(token_vig),
    )
    assert dueno_staff.status_code == 422

    ajeno_crea = client.post(
        "/bicicletas",
        json={
            "idPropietario": dueno["idUsuario"],
            "marca": "Specialized",
            "modelo": "Sirrus",
            "color": "azul",
            "numeroSerie": "SER-AJENO-PROPIA",
        },
        headers=_auth(token_ajeno),
    )
    assert ajeno_crea.status_code == 201, ajeno_crea.text
    assert ajeno_crea.json()["idPropietario"] == ajeno["idUsuario"]


def test_reservas_ciclista_solo_las_suyas_admin_todas(client, db_session, roles):
    dueno = _registrar(client, "5205205211", "dueno.res@example.com")
    ajeno = _registrar(client, "5205205212", "ajeno.res@example.com")
    _staff(
        db_session,
        roles,
        rol="administrador",
        documento="5205205213",
        correo="admin.res@example.com",
        nombre="Admin Res",
    )
    _staff(
        db_session,
        roles,
        rol="vigilante",
        documento="5205205214",
        correo="vig.res@example.com",
        nombre="Vig Res",
    )
    token_dueno = dueno["access_token"]
    token_ajeno = ajeno["access_token"]
    token_admin = _login(client, "admin.res@example.com")
    token_vig = _login(client, "vig.res@example.com")

    espacio = Espacio(codigo="R-01", estado="libre", activo=True)
    otro = Espacio(codigo="R-02", estado="libre", activo=True)
    db_session.add_all([espacio, otro])
    db_session.commit()

    creada = client.post(
        "/reservas",
        json={"idEspacio": espacio.id_espacio, "idUsuario": dueno["idUsuario"]},
        headers=_auth(token_dueno),
    )
    assert creada.status_code == 201, creada.text
    id_reserva = creada.json()["idReserva"]

    assert client.get(f"/reservas/{id_reserva}").status_code == 401
    assert client.patch(f"/reservas/{id_reserva}/cancelar").status_code == 401

    assert client.get(f"/reservas/{id_reserva}", headers=_auth(token_ajeno)).status_code == 403
    assert (
        client.patch(f"/reservas/{id_reserva}/cancelar", headers=_auth(token_ajeno)).status_code
        == 403
    )
    assert (
        client.get(
            "/reservas",
            params={"idUsuario": dueno["idUsuario"]},
            headers=_auth(token_ajeno),
        ).status_code
        == 403
    )
    ajenas = client.get("/reservas", headers=_auth(token_ajeno))
    assert ajenas.status_code == 200
    assert id_reserva not in [item["idReserva"] for item in ajenas.json()]

    assert client.get(f"/reservas/{id_reserva}", headers=_auth(token_dueno)).status_code == 200
    assert client.get(f"/reservas/{id_reserva}", headers=_auth(token_admin)).status_code == 200
    admin_lista = client.get("/reservas", headers=_auth(token_admin))
    assert admin_lista.status_code == 200
    assert id_reserva in [item["idReserva"] for item in admin_lista.json()]
    assert client.get(f"/reservas/{id_reserva}", headers=_auth(token_vig)).status_code == 200

    cancel_ajeno_vig = client.patch(
        f"/reservas/{id_reserva}/cancelar",
        headers=_auth(token_vig),
    )
    assert cancel_ajeno_vig.status_code == 403

    cancel_admin = client.patch(
        f"/reservas/{id_reserva}/cancelar",
        headers=_auth(token_admin),
    )
    assert cancel_admin.status_code == 200, cancel_admin.text
    assert cancel_admin.json()["estado"] == "cancelada"

    propia = client.post(
        "/reservas",
        json={"idEspacio": otro.id_espacio, "idUsuario": dueno["idUsuario"]},
        headers=_auth(token_dueno),
    )
    assert propia.status_code == 201, propia.text
    id_propia = propia.json()["idReserva"]
    cancel_propia = client.patch(
        f"/reservas/{id_propia}/cancelar",
        headers=_auth(token_dueno),
    )
    assert cancel_propia.status_code == 200, cancel_propia.text
    assert cancel_propia.json()["estado"] == "cancelada"


def test_ingreso_y_salida_por_id_staff_o_dueno(client, db_session, roles):
    dueno = _registrar(client, "5205205221", "dueno.mov@example.com")
    ajeno = _registrar(client, "5205205222", "ajeno.mov@example.com")
    _staff(
        db_session,
        roles,
        rol="administrador",
        documento="5205205223",
        correo="admin.mov@example.com",
        nombre="Admin Mov",
    )
    _staff(
        db_session,
        roles,
        rol="vigilante",
        documento="5205205224",
        correo="vig.mov@example.com",
        nombre="Vig Mov",
    )
    token_dueno = dueno["access_token"]
    token_ajeno = ajeno["access_token"]
    token_admin = _login(client, "admin.mov@example.com")
    token_vig = _login(client, "vig.mov@example.com")

    db_session.add(Espacio(codigo="M-01", estado="libre", activo=True))
    db_session.commit()
    bici = _bici(client, token_dueno, "SER-MOV-01")

    ingreso = client.post(
        "/ingresos",
        json={"idBicicleta": bici["idBicicleta"], "idVigilante": 1, "idReserva": None},
        headers=_auth(token_vig),
    )
    assert ingreso.status_code == 201, ingreso.text
    id_ingreso = ingreso.json()["idIngreso"]

    assert client.get(f"/ingresos/{id_ingreso}").status_code == 401
    assert client.get(f"/ingresos/{id_ingreso}", headers=_auth(token_ajeno)).status_code == 403
    assert client.get(f"/ingresos/{id_ingreso}", headers=_auth(token_dueno)).status_code == 200
    assert client.get(f"/ingresos/{id_ingreso}", headers=_auth(token_admin)).status_code == 200
    assert client.get(f"/ingresos/{id_ingreso}", headers=_auth(token_vig)).status_code == 200

    salida = client.post(
        "/salidas",
        json={
            "idIngreso": id_ingreso,
            "idVigilante": 1,
            "verificacionMarca": True,
            "verificacionColor": True,
            "verificacionSerie": True,
        },
        headers=_auth(token_vig),
    )
    assert salida.status_code == 201, salida.text
    id_salida = salida.json()["idSalida"]

    assert client.get(f"/salidas/{id_salida}").status_code == 401
    assert client.get(f"/salidas/{id_salida}", headers=_auth(token_ajeno)).status_code == 403
    assert client.get(f"/salidas/{id_salida}", headers=_auth(token_dueno)).status_code == 200
    assert client.get(f"/salidas/{id_salida}", headers=_auth(token_admin)).status_code == 200
    assert client.get(f"/salidas/{id_salida}", headers=_auth(token_vig)).status_code == 200
