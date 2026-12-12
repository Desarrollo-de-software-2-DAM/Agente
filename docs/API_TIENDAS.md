# Conectar una tienda a Tienda IA

La API permite registrar varias tiendas en una misma instalación. Cada tienda tiene una clave privada, documentos e índice de búsqueda léxica aislados, nombre, color de marca, mensaje inicial y moneda. Los datos de la tienda se conservan en el volumen `tenant_data` y el agente genera respuestas con Gemini Flash-Lite.

## 1. Preparar la clave de administración

En el servidor define `PLATFORM_ADMIN_KEY` en `.env` con un secreto aleatorio. Esta clave administra altas y no debe compartirse con las tiendas. Ejemplo para generar una:

```bash
openssl rand -hex 32
```

## 2. Registrar una tienda

Usa la clave de administración desde un sistema de confianza. La API devuelve una clave privada nueva una sola vez:

```bash
curl -X POST https://api.ejemplo.com/v1/stores \
  -H "X-Platform-Key: $PLATFORM_ADMIN_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name":"Mercado Verde","slug":"mercado-verde","description":"Alimentos y hogar","currency":"COP","brand_color":"#246B4B","welcome_message":"¿Qué estás buscando hoy?"}'
```

Guarda `api_key` en el gestor de secretos del servidor de la tienda. La base de datos almacena únicamente el hash. No pongas esa clave en JavaScript público, HTML, una app móvil distribuida ni en Git. La API está pensada para que el backend de la tienda intermedie las llamadas.

## 3. Cargar catálogo y políticas

Acepta PDF, DOCX, XLSX, PPTX, Markdown, CSV, JSON y HTML. Cada archivo admite hasta 15 MB. El primer archivo de una tienda inicia su índice; los siguientes se agregan y reconstruyen el índice de esa tienda.

```bash
curl -X POST https://api.ejemplo.com/v1/stores/mercado-verde/documents \
  -H "X-Store-API-Key: $STORE_API_KEY" \
  -F "file=@catalogo.xlsx"
```

El agente extrae los datos de esos documentos. Mantén catálogo, precios, disponibilidad y políticas actualizados en esas fuentes. Si una carga no contiene texto compatible, la API la rechaza.

## 4. Consultar el agente

```bash
curl -X POST https://api.ejemplo.com/v1/stores/mercado-verde/chat \
  -H "X-Store-API-Key: $STORE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"prompt":"¿Cuánto cuesta el producto más económico?","chat_history":[]}'
```

La respuesta contiene `answer`, `sources` y el identificador de la tienda. Puedes enviar turnos anteriores como `chat_history`. Las rutas heredadas `/chat`, `/login` y `/history/{username}` se conservan para la aplicación Amershop.

Para mostrar texto a medida que llega, usa el endpoint SSE:

```bash
curl -N -X POST https://api.ejemplo.com/v1/stores/mercado-verde/chat/stream \
  -H "X-Store-API-Key: $STORE_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{"prompt":"¿Cuánto cuesta el producto más económico?","chat_history":[]}'
```

Cada evento SSE contiene JSON: `sources` enumera fuentes, `token` contiene un fragmento de texto, `done` finaliza el turno y `error` reporta un fallo. El endpoint JSON `/chat` sigue disponible para integraciones que prefieren recibir la respuesta completa.

El índice y los archivos se mantienen en el servidor; para generar una respuesta se envían a Gemini el prompt, el historial reciente y los fragmentos recuperados. Gemini API publica un nivel gratuito sujeto a cuotas y puede usar contenido del nivel gratuito para mejorar sus productos. No cargues información confidencial sin revisar las condiciones vigentes de Google y los acuerdos de tu tienda.

## Rutas

| Método y ruta | Acceso | Uso |
|---|---|---|
| `POST /v1/stores` | Clave maestra `X-Platform-Key` | Crear tienda y emitir clave privada |
| `GET /v1/stores` | Clave maestra `X-Platform-Key` | Listar tiendas |
| `POST /v1/stores/{slug}/rotate-key` | Clave maestra `X-Platform-Key` | Revocar y reemplazar la clave de tienda |
| `DELETE /v1/stores/{slug}` | Clave maestra `X-Platform-Key` | Desactivar tienda sin borrar sus datos |
| `GET /v1/stores/{slug}` | Público | Leer datos de marca |
| `POST /v1/stores/{slug}/documents` | Clave de tienda `X-Store-API-Key` | Cargar y volver a indexar documentos |
| `POST /v1/stores/{slug}/chat` | Clave de tienda `X-Store-API-Key` | Consultar el agente aislado |
| `POST /v1/stores/{slug}/chat/stream` | Clave de tienda `X-Store-API-Key` | Consultar el agente y recibir eventos SSE |
| `GET /v1/demo/store` | Público | Leer la ficha de Casa Nómada |
| `POST /v1/demo/chat` | Público | Probar el agente con documentos ficticios |
| `POST /v1/demo/chat/stream` | Público | Recibir la respuesta de demostración por SSE |
| `GET /docs` | Público | Swagger / OpenAPI |

La demostración es pública y usa solo datos ficticios. Para producción, protege la API de cada tienda desde el backend que integra la tienda; configura además firewall, TLS, límites de solicitudes y una política CORS ajustada a los dominios que uses.
