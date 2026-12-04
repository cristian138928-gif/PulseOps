---
name: postgres-timeseries
description: Aplica reglas de PostgreSQL 16 asíncrono (asyncpg), migraciones Alembic, particionamiento de ping_logs, índices y rollups horarios.
---

# Reglas de Base de Datos y Series Temporales (PulseOps)

- Usa conexiones asíncronas (`asyncpg` / SQLAlchemy async) y consultas parametrizadas.
- Mantén índices compuestos en `ping_logs(monitor_id, checked_at DESC)`, `incidents(monitor_id, status)`, `webhook_events(bin_id, received_at DESC)` y filtros por `workspace_id`.
- Gestiona particionamiento temporal de `ping_logs` y agregación a `hourly_rollups` mediante migraciones Alembic.
- Evita cargas sin paginación en listados de logs o eventos.
