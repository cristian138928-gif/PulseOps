---
name: webhook-security-replay
description: Reglas para captura universal de webhooks, validacion HMAC-SHA256, Rate Limiting y replay via cURL en PulseOps.
---

# Reglas de Webhooks y Replay (PulseOps)

- Expón `/api/v1/hooks/{bin_uuid}` como receptor público sin JWT, validando que el `webhook_bin` exista y esté activo.
- Verifica firmas HMAC-SHA256 de forma segura (comparación en tiempo constante) cuando aplique y registra método HTTP, cabeceras, payload JSON y `source_ip`.
- Aplica Rate Limiting para proteger el receptor y notifica los eventos entrantes vía Redis Pub/Sub / WebSockets.
- Construye la generación de `cURL` y el reenvío (`replay`) de forma determinista y sin exponer secretos innecesarios.
