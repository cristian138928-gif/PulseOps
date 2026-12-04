---
name: sre-testing-runtime
description: Reglas de pruebas automatizadas, errores RFC 7807, limites de memoria Docker y verificacion por fases en PulseOps.
---

# Reglas de Pruebas y Runtime (PulseOps)

- Mantén y amplía las suites clave en `backend/tests/`: `test_state_machine.py`, `test_probe_worker.py` y `test_websocket.py`.
- Formatea las respuestas de error API bajo RFC 7807 y exige paginación estricta en consultas de logs y eventos.
- Respeta los límites de RAM en `docker-compose.yml` (pensados para WSL2/producción) y los puertos `8003` (API) y `5175` (Frontend).
- Antes de dar por cerrada una fase o tarea no trivial, ejecuta pruebas y linters pertinentes y resume los cambios realizados.
