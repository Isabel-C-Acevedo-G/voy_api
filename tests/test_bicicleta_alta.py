"""Alta de bicicleta: modelo opcional y tipo «otra» con texto corto."""

CLAVE_OK = "ClaveSegura1"


def _token(client) -> str:
    response = client.post(
        "/auth/register",
        json={
            "nombre": "Ana Ciclista",
            "tipoDocumento": "CC",
            "documento": "5305305301",
            "correo": "alta.bici@example.com",
            "telefono": "3001234567",
            "clave": CLAVE_OK,
            "aceptaTratamientoDatos": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def _alta(client, token: str, **extra):
    body = {
        "idPropietario": 0,
        "marca": "GW",
        "color": "rojo",
        "numeroSerie": extra.pop("numeroSerie"),
    }
    body.update(extra)
    return client.post(
        "/bicicletas",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
    )


def test_alta_sin_modelo_y_tipo_otra_con_texto(client):
    token = _token(client)

    sin_modelo = _alta(client, token, numeroSerie="SER-SIN-MOD")
    assert sin_modelo.status_code == 201, sin_modelo.text
    assert sin_modelo.json()["modelo"] is None
    assert sin_modelo.json()["tipoOtro"] is None

    en_blanco = _alta(client, token, numeroSerie="SER-MOD-VACIO", modelo="   ")
    assert en_blanco.status_code == 201, en_blanco.text
    assert en_blanco.json()["modelo"] is None

    otra = _alta(
        client,
        token,
        numeroSerie="SER-OTRA-1",
        tipo="otra",
        tipoOtro="  patinete  ",
    )
    assert otra.status_code == 201, otra.text
    body = otra.json()
    assert body["tipo"] == "otra"
    assert body["tipoOtro"] == "patinete"
    assert body["modelo"] is None

    con_modelo = _alta(client, token, numeroSerie="SER-CON-MOD", modelo="FX")
    assert con_modelo.status_code == 201, con_modelo.text
    assert con_modelo.json()["modelo"] == "FX"

    ajeno = _alta(client, token, numeroSerie="SER-TIPO-MAL", tipo="urbana", tipoOtro="patinete")
    assert ajeno.status_code == 422
    assert "tipoOtro" in ajeno.text

    largo = _alta(client, token, numeroSerie="SER-OTRA-LARGO", tipo="otra", tipoOtro="x" * 51)
    assert largo.status_code == 422


def test_patch_tipo_otra_guarda_texto_y_otro_tipo_lo_limpia(client):
    token = _token(client)
    creada = _alta(client, token, numeroSerie="SER-PATCH-OTRA", modelo="FX", tipo="urbana")
    assert creada.status_code == 201, creada.text
    id_bici = creada.json()["idBicicleta"]
    headers = {"Authorization": f"Bearer {token}"}

    a_otra = client.patch(
        f"/bicicletas/{id_bici}",
        json={"tipo": "otra", "tipoOtro": "triciclo"},
        headers=headers,
    )
    assert a_otra.status_code == 200, a_otra.text
    assert a_otra.json()["tipo"] == "otra"
    assert a_otra.json()["tipoOtro"] == "triciclo"

    a_ruta = client.patch(
        f"/bicicletas/{id_bici}",
        json={"tipo": "ruta"},
        headers=headers,
    )
    assert a_ruta.status_code == 200, a_ruta.text
    assert a_ruta.json()["tipo"] == "ruta"
    assert a_ruta.json()["tipoOtro"] is None
