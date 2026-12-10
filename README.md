# voy_api

API REST del sistema **VOY** — gestión de parqueaderos de bicicletas (Medellín).

Stack: **FastAPI** · **Pydantic v2** · **SQLAlchemy** · **Alembic** · **JWT (OAuth2)** · **bcrypt**.

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

## Instalación

```bash
uv sync
copy .env.example .env   # Windows; ajusta SECRET_KEY
uv run alembic upgrade head
```

## Ejecución

```bash
uv run uvicorn app.main:app --reload
```

- API: http://127.0.0.1:8000  
- Swagger: http://127.0.0.1:8000/docs  

Al arrancar se crean (si no existen) los roles: `ciclista`, `vigilante`, `administrador`.

## Autenticación

| Método | Path | Notas |
|--------|------|--------|
| `POST` | `/auth/register` | Alta pública con `clave` (se guarda solo el hash). **Siempre** rol `ciclista` (ignora `idRol` del body). |
| `POST` | `/usuarios` | Alta de un ciclista por vigilante o admin. `idRol` distinto de ciclista responde 403 y no crea. Teléfono, si viene, 10 dígitos. Staff: `PATCH /usuarios/{id}/gestion` (admin). |
| `POST` | `/auth/login` | Form OAuth2: `username` = correo o documento, `password` = clave. JWT **30 min**, con audiencia distinta por rol (`voy-ciclista`, `voy-vigilante`, `voy-administrador`). Si el rol de la cuenta cambia, ese token deja de servir. |
| `POST` | `/auth/forgot-password` | `{ correo }`. Siempre el mismo mensaje (anti-enumeración). Enlace 30 min si existe. |
| `POST` | `/auth/reset-password` | `{ token, clave, claveConfirmacion }`. Un solo uso. |
| `GET` | `/auth/me` | Usuario del token (`Authorization: Bearer …`). |

**Alta pública:** `POST /auth/register` (siempre ciclista). **Alta de ciclista por vigilante o admin:** `POST /usuarios` (no crea admin ni vigilante). Staff: `PATCH /usuarios/{id}/gestion`.

### Roles

| Rol | Uso típico |
|-----|------------|
| `ciclista` | Registro, bicicletas propias, reservas |
| `vigilante` | Ingresos, salidas, incidentes, alta de ciclistas (`POST /usuarios`) |
| `administrador` | Usuarios, espacios, notas, reportes, desactivar bicicletas |

## Endpoints principales

| Recurso | Paths |
|---------|--------|
| Roles | `GET/POST /roles` |
| Usuarios | `GET/PATCH /usuarios`, `PATCH /usuarios/{id}/gestion` |
| Espacios | `GET/POST/PATCH /espacios` |
| Bicicletas | `GET/POST/PATCH /bicicletas`, `PATCH …/estado` |
| Ingresos | `GET/POST /ingresos`, `PATCH /ingresos/{id}/salida` |
| Salidas | `GET/POST /salidas` |
| Reservas | `GET/POST /reservas`, `PATCH …/cancelar` |
| Incidentes | `GET/POST/PATCH /incidentes` |
| Notas | `GET/POST /notas` |
| Reportes | `GET /reportes?tipo=&fechaDesde=&fechaHasta=&formato=` |

JSON en **camelCase** (`idUsuario`, `numeroSerie`, …).

## Variables de entorno (`.env`)

Copia `.env.example` → `.env`. Sin secrets reales en Git.

```env
DATABASE_URL=sqlite:///./voy.db
SECRET_KEY=cambia-esta-clave-en-produccion
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
CORS_ORIGINS=http://localhost:4200,http://127.0.0.1:4200,http://localhost:5173,http://localhost:3000

# Correo (opcional). Sin credenciales → modo desarrollo (log en consola del API).
# BREVO_API_KEY=   # prioridad sobre Resend/SMTP (remitente verificado en Brevo)
# BREVO_FROM=VOY <facumaiki@gmail.com>
# RESEND_API_KEY=
# SMTP_HOST= SMTP_PORT=587 SMTP_USER= SMTP_PASSWORD=
# SMTP_FROM=VOY <noreply@tudominio.com> SMTP_STARTTLS=1
# VOY_EMAIL_CHECK_DELIVERABILITY=1
# VOY_EMAIL_DNS_TIMEOUT=3
```

### Correo (bienvenida / aviso de login)

| Variable | Uso |
|----------|-----|
| `BREVO_API_KEY` | Si está, **tiene prioridad** y envía vía API Brevo (recomendado en Vercel) |
| `BREVO_FROM` / `EMAIL_FROM` | Remitente Brevo verificado (default `VOY <facumaiki@gmail.com>`). No usa `SMTP_FROM` |
| `RESEND_API_KEY` | Si no hay Brevo, envía vía API Resend |
| `RESEND_FROM` | Remitente Resend (default sandbox: `VOY <onboarding@resend.dev>`; ignora `SMTP_FROM` de Gmail) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` / `SMTP_STARTTLS` | SMTP clásico (p. ej. Gmail; suele fallar desde Functions de Vercel) |
| `SMTP_TIMEOUT` | Timeout de envío (default 8s) |
| `VOY_EMAIL_CHECK_DELIVERABILITY` | `1` (default) valida MX/A del dominio al registrar / cambiar correo; `0` solo sintaxis |
| `VOY_EMAIL_DNS_TIMEOUT` | Timeout DNS en segundos (default 3) |

Sin `BREVO_API_KEY`, `RESEND_API_KEY` ni `SMTP_HOST`, el servicio **no falla**: escribe el correo en el log (`[VOY email · modo desarrollo]`).

**Async en Vercel:** `BackgroundTasks` de FastAPI (runtime Python / Fluid) actúa como `waitUntil`: la invocación sigue viva hasta terminar la tarea tras enviar la respuesta, dentro de `maxDuration`. Los envíos usan timeout corto y nunca tumban login/registro.

**Política DNS:** dominio inexistente / sin MX|A → `422` `{ code: EMAIL_INVALID }`. Timeout o fallo de nameservers locales → fail-open + log (no `500`).

### Dual DB (SQLite local / Postgres Neon)

| Entorno | `DATABASE_URL` | Notas |
|---------|----------------|--------|
| Local | ausente, vacío o `sqlite:///./voy.db` | Flujo actual; `start-voy` / uvicorn sin cambios |
| Prod (Neon) | `postgresql+psycopg://…` (también acepta `postgres://` / `postgresql://`) | La app normaliza al driver **psycopg3**; pool `NullPool` (serverless) |

```bash
# Local (SQLite)
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# Contra Neon (cuando exista el string; no hace falta deploy Vercel aún)
# En .env: DATABASE_URL=postgresql+psycopg://USER:PASS@HOST/DB?sslmode=require
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Las migraciones Alembic existentes son **dialect-agnostic** (`batch` solo en SQLite). En una BD Neon vacía basta `alembic upgrade head` — no hay rama de migración aparte ni dump SQLite→Postgres en este flujo (solo si se pide migración de datos).

Entrypoint Vercel: `app` en `app/main.py` (`[tool.vercel] entrypoint = "app.main:app"`). Local sigue con `uvicorn app.main:app`.

No se versionan scripts de seed de usuarios; el arranque solo asegura roles base y espacios de ejemplo si la BD está vacía.

## Git / versiones

Trabajo en `develop`; entrega en `main` con tag **`v1.0.0`**. Tags intermedios `v0.1` … `v6.4` siguen el plan de implementación por fases.
