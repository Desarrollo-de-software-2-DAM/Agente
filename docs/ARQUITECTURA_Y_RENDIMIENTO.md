# Arquitectura y rendimiento

Esta guía documenta la arquitectura que está en la rama actual del proyecto, su flujo de conversación y los cambios aplicados para reducir el tiempo visible de respuesta y el tamaño del backend.

## Arquitectura actual

```text
Navegador
   |
   v
Streamlit (interfaz, chat y demo)
   | HTTP; eventos SSE para chat
   v
FastAPI (API, tiendas, autenticación e historial)
   |                    |                         |
   v                    v                         v
PostgreSQL         Índice léxico local       Gemini Flash-Lite
usuarios e         fragmentos por tienda     generación en streaming
historial
```

| Componente | Responsabilidad |
|---|---|
| Streamlit | Presenta las tiendas, el chat y los tokens a medida que llegan |
| FastAPI | Valida la solicitud, selecciona la tienda y coordina la búsqueda y generación |
| Índice léxico | Normaliza términos, aplica sinónimos y ordena fragmentos mediante TF-IDF |
| Gemini 3.1 Flash-Lite | Genera la respuesta en español usando el contexto recuperado |
| PostgreSQL | Persiste cuentas e historial de chat |
| Docker Compose | Ejecuta base de datos, backend y frontend |
| Jenkins | Compila, verifica y prueba dentro de contenedores; entrega desde `develop` |

## Flujo de una pregunta

1. El frontend envía la pregunta y un historial reciente a FastAPI.
2. FastAPI determina el índice aislado de Amershop, Casa Nómada o la tienda autenticada.
3. La búsqueda local puntúa hasta `SEARCH_K` fragmentos mediante frecuencia de términos e inversa de frecuencia documental. La normalización quita diferencias de mayúsculas y tildes y expande sinónimos definidos en el proyecto.
4. El agente limita historial, contexto y salida, y solicita la respuesta a Gemini.
5. El endpoint SSE envía fuentes y fragmentos de texto en cuanto llegan. Streamlit los muestra progresivamente; las rutas JSON continúan disponibles para integraciones actuales.
6. El historial autenticado guarda pregunta y respuesta al terminar el flujo.

Los saludos o preguntas sin fragmentos relevantes reciben una respuesta local sin llamar al modelo. Así se evitan llamadas innecesarias para esos casos.

## Cambios para reducir latencia y tamaño

### Se retiró Ollama del camino de inicio

Compose ya no levanta un servidor Ollama ni una tarea que descargue y precargue `llama3.2`. El contenedor backend no descarga un modelo de lenguaje en su primera ejecución. La generación ocurre en Gemini usando `GOOGLE_API_KEY`.

### Se retiraron embeddings y FAISS

La ruta de búsqueda usa un índice léxico local y guarda fragmentos y metadatos por tienda. Se eliminaron las dependencias de FAISS, FastEmbed, LangChain Ollama, el cliente Gemini antiguo y los scripts que ya no se usan. La recuperación es más liviana y no tiene una carga de modelo de embeddings; a cambio, la búsqueda léxica puede recuperar peor que una búsqueda semántica cuando la consulta utiliza términos distintos a los documentos.

### Se transmite la respuesta

`/chat/stream`, `/v1/demo/chat/stream` y `/v1/stores/{slug}/chat/stream` responden con Server-Sent Events. La interfaz deja de esperar el texto completo antes de mostrarlo. La primera palabra visible depende del tiempo de búsqueda, conexión y primer token de Gemini.

### Se acotó el trabajo de cada turno

La configuración predeterminada usa tres fragmentos, cuatro mensajes históricos y hasta 128 tokens de salida. `GEMINI_TIMEOUT_SECONDS` configura el timeout del cliente. Los logs del agente registran búsqueda, generación, duración total, documentos y longitudes para ayudar a localizar demoras.

### Se separó el target de pruebas del runtime

El target Docker `runtime` no instala pytest ni copia las suites. Jenkins usa `backend/Dockerfile --target test`, monta ambas suites y las ejecuta dentro del contenedor. Así las pruebas no se instalan en la imagen desplegada ni se corren localmente fuera de Docker.

## Configuración de rapidez

```env
GOOGLE_API_KEY=tu_clave_de_google_ai_studio
LLM_MODEL_AGENT=gemini-3.1-flash-lite
GEMINI_TIMEOUT_SECONDS=2.5
GEMINI_MAX_OUTPUT_TOKENS=128
SEARCH_K=3
MAX_CHAT_HISTORY_MESSAGES=4
CHUNK_SIZE=500
CHUNK_OVERLAP=80
```

Para empezar, crea una clave en [Google AI Studio](https://aistudio.google.com/app/apikey) y guárdala en `.env`, nunca en el código fuente. Los valores de ejemplo se encuentran en `.env.example`.

## Latencia: qué se puede esperar

La configuración reduce la carga local, limita reintentos y muestra contenido incremental, pero el proyecto no puede garantizar que Gemini devuelva una respuesta completa en menos de tres segundos. La latencia depende de la red, la ubicación, la disponibilidad del modelo, la carga del servicio, los límites de cuenta y la longitud de la salida. Un timeout solo limita cuánto espera el cliente; no acelera al proveedor.

La integración fija el nivel de pensamiento en `minimal`. Google lo describe como el nivel que usa la menor cantidad de tokens de razonamiento posible para esta familia de modelos; el nivel reduce trabajo de razonamiento, pero no fija una latencia de servicio.

La ficha oficial describe `gemini-3.1-flash-lite` como un modelo orientado a tareas de alto volumen y costo eficiente. La tarifa estándar publicada incluye uso gratuito de entrada y salida, sujeto a cuotas. Google indica que el contenido del nivel gratuito puede utilizarse para mejorar sus productos. Revisa las condiciones actuales antes de enviar catálogos con información sensible: [precios y condiciones de Gemini API](https://ai.google.dev/gemini-api/docs/pricing).

## Ejecutar y observar

Prepara `.env` desde `.env.example`, completa `GOOGLE_API_KEY` y los secretos, y levanta los servicios:

```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 backend frontend
```

El inicio descarga dependencias de contenedor, pero no un modelo de lenguaje ni de embeddings. Los endpoints de estado son `http://localhost:8000/` y `http://localhost:8000/status`. Para ver los tiempos por etapa, consulta los logs del backend y busca `RAG Gemini`.

## Estructura principal

| Ruta | Contenido |
|---|---|
| `backend/main.py` | Rutas HTTP, SSE y coordinación de tiendas |
| `backend/agents/rag_agent.py` | Prompt, contexto, Gemini y streaming |
| `backend/retrieval/keyword_store.py` | Fragmentación, índice léxico y persistencia |
| `backend/loaders/` | Carga de documentos PDF, DOCX, XLSX, PPTX, CSV, JSON, Markdown y HTML |
| `backend/documents/` | Documentos de muestra de Amershop |
| `backend/demo_store/documents/` | Fuentes aisladas para Casa Nómada |
| `frontend/app.py` | Interfaz principal y streaming del chat |
| `frontend/landing.py` | Landing y chat de demostración |
| `docker-compose.yml` | PostgreSQL, backend, frontend y volúmenes |
| `Jenkinsfile` | Validación y entrega automatizada |
| `docs/DEPLOY_VPS.md` | Instalación y operación en una VPS |

## Pruebas y límites del entorno

Jenkins construye la imagen de pruebas e invoca pytest dentro de Docker. El target runtime excluye esos paquetes y archivos de prueba. En esta estación Windows no está instalado Docker ni WSL, por lo que no se ha ejecutado aquí el stack ni la suite. No se reporta una medición real de latencia ni una prueba integral contra Gemini.

## Documentación relacionada

- [README e inicio con Docker](../README.md)
- [Guía de VPS y Jenkins](DEPLOY_VPS.md)
- [Integración multi-tienda](API_TIENDAS.md)
- [Guía ilustrada PDF](GUIA_ILUSTRADA_IMPLEMENTACION_VPS_JENKINS.pdf)
- [Contribución y Pull Requests](CONTRIBUTION.md)
