---
name: observability-frontend
description: Aplica reglas de interfaz para la consola de observabilidad en React 18, TypeScript y Tailwind CSS en el puerto 5175.
---

# Reglas de Frontend de Observabilidad (PulseOps)

- Implementa reconexión WebSocket en `useRealtimeTelemetry.ts` con _exponential backoff + jitter_ aleatorio.
- Mantén la gráfica de latencia en vivo (`LatencyChart`) fluida en `emerald-600` y las barras (`UptimeBar`) con tooltip del estado histórico.
- En el inspector de webhooks, separa el flujo en tiempo real del visor JSON colapsable y el botón "Copiar como cURL".
- Expón `/status/{workspace_slug}` como vista pública sin autenticación.
