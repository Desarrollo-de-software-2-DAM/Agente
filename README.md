# Amershop — agente de atención para tiendas

Aplicación multi-tienda con interfaz Streamlit, API FastAPI, historial PostgreSQL y recuperación documental por tienda. El agente usa Gemini Flash-Lite y transmite las respuestas al chat conforme llegan. La búsqueda documental se ejecuta localmente, sin descargar modelos de embeddings.

## Componentes

| Componente | Tecnología | Función |
|---|---|---|
| Interfaz | Streamlit | Landing, chat y demo de Casa Nómada |
| API | FastAPI y Uvicorn | Chat, autenticación, historial e integración de tiendas |
| Generación | Gemini 3.1 Flash-Lite | Genera respuestas breves a partir del contexto |
| Búsqueda | Índice léxico TF-IDF local | Recupera fragmentos por términos normalizados y sinónimos |
| Persistencia | PostgreSQL, SQLAlchemy | Usuarios e historial |
| Despliegue | Docker Compose y Jenkins | Ejecuta servicios, validaciones en contenedor y despliegue |

## Cómo responde

```text
Streamlit ──HTTP/SSE──> FastAPI ──> índice léxico local ──> fragmentos relevantes
                               └──> Gemini Flash-Lite ──SSE──> chat
                     PostgreSQL guarda usuarios e historial
```

El índice se construye desde los documentos y se guarda por tienda. No requiere descargar un modelo local al iniciar. Las rutas de chat transmiten el texto progresivamente; el endpoint JSON anterior sigue disponible para clientes que no usan streaming.

El modelo gratuito es una opción para reducir el costo, no una promesa de respuesta en menos de tres segundos. La latencia depende de la red, la carga y las cuotas del proveedor. La salida se limita a 128 tokens y se usa un contexto corto para favorecer respuestas rápidas. Gemini API indica que el contenido del nivel gratuito puede utilizarse para mejorar sus productos; no envíes información sensible sin revisar las condiciones vigentes de Google.

## Inicio con Docker

Requisitos: Git, Docker y Docker Compose v2. Obtén una clave en [Google AI Studio](https://aistudio.google.com/app/apikey), clona el repositorio y configura el entorno:

```bash
git clone https://github.com/Desarrollo-de-software-2-DAM/Agente.git
cd Agente
git switch develop
git pull origin develop
cp .env.example .env
```

En Windows PowerShell, usa `Copy-Item .env.example .env` en lugar de `cp`.

Completa en `.env` `GOOGLE_API_KEY`, las contraseñas y `PLATFORM_ADMIN_KEY`. Luego inicia:

```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 backend frontend
```

La primera construcción descarga las imágenes y paquetes de la aplicación, pero no descarga modelos de lenguaje ni embeddings. Direcciones locales: interfaz `http://localhost:8501`, API `http://localhost:8000`, estado `http://localhost:8000/status` y Swagger `http://localhost:8000/docs`.

## Variables principales

| Variable | Predeterminado | Uso |
|---|---|---|
| `GOOGLE_API_KEY` | Vacío | Clave requerida para generar respuestas |
| `LLM_MODEL_AGENT` | `gemini-3.1-flash-lite` | Modelo de Gemini |
| `GEMINI_TIMEOUT_SECONDS` | `2.5` | Límite corto de espera para priorizar la respuesta rápida |
| `GEMINI_MAX_OUTPUT_TOKENS` | `128` | Limita la longitud de la respuesta |
| `SEARCH_K` | `3` | Máximo de fragmentos para el contexto |
| `MAX_CHAT_HISTORY_MESSAGES` | `4` | Mensajes previos añadidos al prompt |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `500` / `80` | Tamaño y solapamiento de los fragmentos |
| `INDEX_PERSIST_DIR` | `./keyword_index` | Índice de la tienda principal |
| `TENANT_DATA_DIR` | `./tenant_data` | Documentos e índices de tiendas conectadas |

No subas `.env` ni claves de tienda al repositorio. Cambia las credenciales de ejemplo antes de desplegar.

## API de chat

| Método | Ruta | Respuesta |
|---|---|---|
| `POST` | `/chat` | JSON del chat de Amershop |
| `POST` | `/chat/stream` | Eventos SSE del chat autenticado o invitado |
| `POST` | `/v1/demo/chat` | JSON de la demo aislada |
| `POST` | `/v1/demo/chat/stream` | Eventos SSE de la demo |
| `POST` | `/v1/stores/{slug}/chat` | JSON, requiere `X-Store-API-Key` |
| `POST` | `/v1/stores/{slug}/chat/stream` | SSE, requiere `X-Store-API-Key` |

La API multi-tienda también ofrece registro de comercios, carga de documentos y rotación de claves. Consulta [docs/API_TIENDAS.md](docs/API_TIENDAS.md).

## Pruebas automatizadas

Jenkins construye el target Docker `test` e instala ahí las dependencias de pruebas. Tanto `backend/tests` como `test` se montan en el contenedor y se ejecutan allí; el target `runtime` no incluye pytest ni las pruebas. No se ejecutan pruebas fuera de Docker.

El pipeline compila backend y frontend, revisa la configuración de Compose, ejecuta las pruebas en Docker y construye las imágenes. Consulta el resultado de Jenkins en el Pull Request para confirmar el estado de esta rama.

## Documentación

- [Arquitectura y rendimiento](docs/ARQUITECTURA_Y_RENDIMIENTO.md)
- [Despliegue en VPS con Docker y Jenkins](docs/DEPLOY_VPS.md)
- [Guía ilustrada en PDF](docs/GUIA_ILUSTRADA_IMPLEMENTACION_VPS_JENKINS.pdf)
- [Guía ilustrada en Word](docs/GUIA_ILUSTRADA_IMPLEMENTACION_VPS_JENKINS.docx)
- [Integración multi-tienda](docs/API_TIENDAS.md)
- [Registro de contradicciones documentales](docs/CONTRADICCIONES.md)
- [Contribución y Pull Requests](docs/CONTRIBUTION.md)
- [Evidencias visuales](docs/evidencias/README.md)

## Desarrollo y entrega

Las ramas de trabajo se integran en `develop` mediante Pull Request. Jenkins corre las validaciones usando Docker y solo despliega desde `develop` con las credenciales SSH configuradas.
