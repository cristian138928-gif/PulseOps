---

## 2. Qué Skills armar en `.opencode/skills/` antes de programar

En OpenCode, las *skills* se guardan en `.opencode/skills/<nombre-skill>/SKILL.md` y el agente las lee cuando coincide con la tarea, evitando cargar reglas innecesarias en todo momento[cite: 11]. Para **PulseOps** conviene crear estas tres:

1. **`.opencode/skills/sre-backend-async/SKILL.md`:** Reglas para `app/domain/` (sin dependencias de FastAPI, Redis ni SQLAlchemy), `httpx.AsyncClient` con semáforos `asyncio`, `time.perf_counter()`, máquina de estados con `N` fallos consecutivos, errores RFC 7807 y Redis Pub/Sub para WebSockets.
2. **`.opencode/skills/postgres-timeseries/SKILL.md`:** Reglas para PostgreSQL 16 con `asyncpg`, migraciones Alembic, particionamiento de `ping_logs`, índices `(monitor_id, checked_at DESC)` / `(bin_id, received_at DESC)` / `workspace_id`, y compactación a `hourly_rollups`[cite: 16].
3. **`.opencode/skills/observability-frontend/SKILL.md`:** Reglas para React 18 + TypeScript en puerto `5175`, `useRealtimeTelemetry.ts` con *exponential backoff + jitter*, `UptimeBar`, `LatencyChart` en `emerald-600`, inspector de webhooks con *"Copiar como cURL"* y ruta pública `/status/{workspace_slug}`[cite: 16].

### Plantillas listas para `SKILL.md`

**`.opencode/skills/sre-backend-async/SKILL.md`**
```markdown
---

name: sre-backend-async
description: Aplica reglas de Clean Architecture (4 capas), concurrencia asyncio, máquina de estados SRE, WebSockets con Redis Pub/Sub y RFC 7807 en el backend de PulseOps.

---

# Reglas de Backend SRE Asíncrono (PulseOps)

- Mantén `app/domain/` puro y aislado: sin imports de FastAPI, Redis, SQLAlchemy ni `httpx`.
- Usa `time.perf_counter()` para medir latencia de sondas HTTP y `asyncio.Semaphore` para limitar concurrencia.
- Aplica el umbral de `N` fallos consecutivos antes de abrir un incidente (`INVESTIGATING`) y resuélvelo automáticamente al estabilizarse.
- Publica eventos de telemetría y cambios de estado en Redis Pub/Sub para que el `ConnectionManager` los reenvíe por WebSocket.
- Devuelve errores HTTP consistentes en formato RFC 7807 y valida firmas HMAC-SHA256 de forma segura en webhooks.
