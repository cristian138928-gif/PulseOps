# PulseOps — Especificación de Arquitectura de Software (SRS / SAD)

**Proyecto 03 (V3.0 Producción):** Plataforma de Monitoreo de APIs, Incidentes y Webhooks.
Sistema de observabilidad en tiempo real con sondeo HTTP concurrente, difusión vía WebSockets, gestión automática de incidentes e inspector de Webhooks entrantes.

- **Backend y Async:** Python 3.12, FastAPI Async (puerto `8003`), HTTPX, WebSockets, Redis Pub/Sub.
- **Base de Datos:** PostgreSQL 16 (tablas particionadas + `hourly_rollups`).
- **Stack Frontend:** React 18, TypeScript (puerto `5175`), Tailwind CSS, Recharts / Visx.
- **Arquitectura:** Concurrent Event Loop + Clean Architecture (4 Capas).

---

## 1. Visión General y Capacidades de Ingeniería

PulseOps es una herramienta de ingeniería de confiabilidad (SRE) diseñada para monitorear la disponibilidad y latencia de servicios web en producción, gestionar el ciclo de vida de caídas mediante incidentes automáticos y capturar eventos Webhook de terceros (Stripe, GitHub, pasarelas de pago) para su inspección y reenvío.

- **Sondeo Concurrente de Alta Eficiencia:** Un motor asíncrono basado en `asyncio` y `httpx.AsyncClient` ejecuta cientos de verificaciones HTTP simultáneas con semáforos de concurrencia sin bloquear hilos del sistema.
- **Telemetría en Tiempo Real (WebSockets + Redis Pub/Sub):** Cada resultado de ping y cambio de estado se publica en Redis Pub/Sub y se transmite instantáneamente a todas las instancias conectadas.
- **Máquina de Estados de Incidentes:** Tras 3 fallos consecutivos configurables, el sistema abre un incidente (`INVESTIGATING`) y lo marca como `RESOLVED` automáticamente cuando el servicio recupera estabilidad.
- **Inspector y Replay de Webhooks:** Genera URLs únicas por proyecto con validación de firma HMAC-SHA256 que registran cabeceras, cuerpo JSON y permiten reenviar el payload hacia un entorno local.

---

## 2. Arquitectura por Capas (4 Capas + Real-Time Engine)

| Capa                            | Directorio                  | Responsabilidad Técnica                                                                                                                         |
| :------------------------------ | :-------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------- |
| **1. Presentación (REST + WS)** | `app/api/v1/` y `ws/`       | Expone endpoints CRUD de monitores, receptor público de webhooks (`/hooks/{uuid}`) y gestor de conexiones WebSocket autenticadas por workspace. |
| **2. Aplicación y Scheduler**   | `app/services/` y `engine/` | Ejecuta el bucle de programación de health-checks, calcula métricas SLA (Uptime %, Latencia P95) y dispara notificaciones de alerta.            |
| **3. Dominio (SRE Logic)**      | `app/domain/`               | Implementa la máquina de estados de salud (`HEALTHY`, `DEGRADED`, `DOWN`), validación de firmas HMAC-SHA256 y reglas de apertura de incidentes. |
| **4. Infraestructura**          | `app/infrastructure/`       | Repositorios asíncronos SQLAlchemy (`asyncpg`), cliente Redis Pub/Sub para broadcasting multi-instancia y políticas de retención de logs.       |

---

## 3. Estructura Estándar del Repositorio

```text
pulseops/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/   # monitors.py, incidents.py, webhook_bins.py, public_hooks.py
│   │   ├── api/ws/             # connection_manager.py, telemetry_ws.py
│   │   ├── core/               # config.py, security.py, database.py (asyncpg), redis.py
│   │   ├── domain/             # health_state_machine.py, sla_calculator.py, hmac_verifier.py
│   │   ├── engine/             # probe_worker.py, scheduler.py (asyncio tasks)
│   │   ├── models/             # workspace.py, monitor.py, ping_log.py, incident.py, webhook_event.py
│   │   └── services/           # monitor_service.py, incident_service.py, webhook_service.py
│   ├── tests/                  # test_state_machine.py, test_probe_worker.py, test_websocket.py
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/ui/      # UptimeBar (90 ticks), LatencyChart, JsonInspector, StatusDot
│   │   ├── features/
│   │   │   ├── monitors/       # MonitorList.tsx, MonitorDetail.tsx
│   │   │   ├── incidents/      # IncidentTimeline.tsx
│   │   │   └── webhooks/       # WebhookLiveStream.tsx
│   │   ├── hooks/              # useRealtimeTelemetry.ts (WebSocket hook con reconexión)
│   │   └── layouts/            # OpsShell.tsx
│   └── Dockerfile
└── docker-compose.yml          # FastAPI Async + Probe Engine + Redis + PostgreSQL 16
```
