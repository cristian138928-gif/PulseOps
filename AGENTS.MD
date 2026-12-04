# PulseOps

Plataforma de observabilidad y confiabilidad (SRE) en tiempo real para monitoreo HTTP concurrente, difusión de telemetría vía WebSockets y Redis Pub/Sub, gestión automática de incidentes e inspección/replay de Webhooks entrantes.

## Stack

- **Backend:** Python 3.12, FastAPI Async (puerto `8003`), `httpx.AsyncClient`, WebSockets, Redis Pub/Sub.
- **Base de datos:** PostgreSQL 16 (`asyncpg`), SQLAlchemy asíncrono, Alembic, particionamiento temporal de series (`ping_logs`) y promedios horarios (`hourly_rollups`).
- **Frontend:** React 18, TypeScript (puerto `5175`), Tailwind CSS, Recharts / Visx.
- **Calidad y runtime:** `pytest`, Ruff, pre-commit, Docker Compose con límites de memoria para WSL2/producción.

## Comandos

- `docker compose up --build`: levanta API (puerto `8003`), PostgreSQL 16 y Redis.
- `pytest`: ejecuta pruebas unitarias y de integración (`test_state_machine.py`, `test_probe_worker.py`, `test_websocket.py`, etc.).
- `ruff check . && ruff format --check .`: valida linting y formato en código Python.
- `alembic upgrade head`: aplica migraciones de esquema y particionamiento en PostgreSQL.

## Estructura del proyecto

- `backend/app/api/v1/endpoints/`: endpoints REST v1 (`monitors.py`, `incidents.py`, `webhook_bins.py`, `public_hooks.py`).
- `backend/app/api/ws/`: gestión de conexiones WebSocket autenticadas por workspace (`connection_manager.py`, `telemetry_ws.py`).
- `backend/app/core/`: configuración (`config.py`), seguridad (`security.py`), base de datos async (`database.py`) y Redis (`redis.py`).
- `backend/app/domain/`: máquina de estados (`health_state_machine.py`), cálculo SLA/P95 (`sla_calculator.py`) y verificación HMAC-SHA256 (`hmac_verifier.py`).
- `backend/app/engine/`: bucle de programación (`scheduler.py`) y workers de sondeo (`probe_worker.py`) con `asyncio` y semáforos.
- `backend/app/models/`: modelos de datos (`workspace.py`, `monitor.py`, `ping_log.py`, `incident.py`, `webhook_event.py`).
- `backend/app/services/`: lógica de aplicación y orquestación (`monitor_service.py`, `incident_service.py`, `webhook_service.py`).
- `backend/tests/`: suites de pruebas automatizadas.
- `frontend/src/components/ui/`: `UptimeBar`, `LatencyChart`, `JsonInspector`, `StatusDot`.
- `frontend/src/features/`: módulos de `monitors/`, `incidents/` y `webhooks/`.
- `frontend/src/hooks/`: hooks de tiempo real (`useRealtimeTelemetry.ts`).
- `frontend/src/layouts/`: shell de consola (`OpsShell.tsx`).
- `docs/`: especificaciones técnicas (`architecture-srs.md`) y bitácora corta de sesiones/tareas (`docs/sessions/`).

## Convenciones

- **Arquitectura de 4 capas + Real-Time Engine:** mantén estricta separación entre presentación (`api/v1`, `api/ws`), aplicación/motor (`services`, `engine`), dominio (`domain`) e infraestructura (`infrastructure` / `models` / `core`).
- **Medición de latencia y concurrencia:** mide tiempos de petición HTTP con `time.perf_counter()` y limita la concurrencia de sondeos con semáforos `asyncio`.
- **Contratos y datos:** responde errores HTTP bajo estándar RFC 7807; aplica paginación estricta en logs; incluye índices compuestos por `workspace_id` y marcas de tiempo en consultas series-temporales.
- **Frontend de observabilidad:** mantén la gráfica de latencia en vivo fluida en `emerald-600`, barras de disponibilidad (60/90 bloques con tooltip), visor JSON colapsable con "Copiar como cURL" y página pública `/status/{workspace_slug}` sin autenticación.
- **Higiene de contexto:** conserva este archivo conciso (<500 líneas) y registra avances o decisiones largas en `docs/sessions/`.

## No hagas

- No instales dependencias nuevas sin indicarlo explícitamente ni subas secretos o archivos `.env*` al repositorio.
- No importes FastAPI, clientes Redis ni detalles de persistencia dentro de `backend/app/domain/`.
- No abras incidentes por un único fallo aislado; respeta el umbral de `N` fallos consecutivos configurables y cierra automáticamente al recuperar estabilidad.
- No omitas el _exponential backoff + jitter_ en la reconexión de WebSockets ni uses `any` sin justificar en TypeScript.
- No modifiques archivos fuera del alcance de la tarea actual sin avisar.

## Flujo de trabajo

- Antes de tareas no triviales, refactors o cambios multi-archivo, presenta un plan breve y espera confirmación (usa Plan Mode cuando aplique).
- Ejecuta una tarea o fase a la vez, corre las pruebas/verificaciones pertinentes y resume qué archivos creaste o modificaste.
- Si un requisito es ambiguo o falta contexto crítico, pregunta en lugar de suponer.

## Documentación

- Especificación técnica base del proyecto: `docs/architecture-srs.md`.
- Bitácora de progreso por sesión: `docs/sessions/`.
