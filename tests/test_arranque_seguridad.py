"""S6–S8: límite de /auth/*, SECRET_KEY fuera de local, CORS sin * con credenciales."""
import pytest

from app.auth.security import resolve_secret_key
from app.main import _cors_origins


def test_auth_limite_10_por_minuto_no_baja_el_resto(client):
    for _ in range(10):
        response = client.post(
            "/auth/login",
            data={"username": "nadie@example.com", "password": "NoExiste1"},
        )
        assert response.status_code == 401, response.text
    blocked = client.post(
        "/auth/login",
        data={"username": "nadie@example.com", "password": "NoExiste1"},
    )
    assert blocked.status_code == 429
    # El límite global del resto sigue en su ruta (GET / es 60/minute, no 10).
    assert client.get("/").status_code == 200


def test_secret_key_falla_en_vercel_si_falta(monkeypatch):
    monkeypatch.setenv("VOY_FORCE_SECRET_CHECK", "1")
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        resolve_secret_key()


def test_secret_key_fallback_en_local_sin_variable(monkeypatch):
    monkeypatch.setenv("VOY_FORCE_SECRET_CHECK", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    for name in ("VERCEL", "VERCEL_ENV", "ENVIRONMENT", "APP_ENV", "VOY_ENV", "ENV"):
        monkeypatch.delenv(name, raising=False)
    assert resolve_secret_key() == "clave-insegura-solo-desarrollo"


def test_secret_key_configurada_se_usa_fuera_de_local(monkeypatch):
    monkeypatch.setenv("VOY_FORCE_SECRET_CHECK", "1")
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("SECRET_KEY", "clave-de-prueba")
    assert resolve_secret_key() == "clave-de-prueba"


def test_cors_rechaza_comodin_con_credenciales(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        _cors_origins()


def test_cors_rechaza_comodin_mezclado(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://voy-web-pi.vercel.app, *")
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        _cors_origins()


def test_cors_acepta_origen_explicito(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://voy-web-pi.vercel.app, http://localhost:4200",
    )
    origins = _cors_origins()
    assert "*" not in origins
    assert "https://voy-web-pi.vercel.app" in origins
    assert "http://localhost:4200" in origins
