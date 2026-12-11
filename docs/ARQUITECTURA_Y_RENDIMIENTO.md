# Amershop: guía técnica, arquitectura y rendimiento

Esta guía resume el funcionamiento del proyecto y documenta los cambios que reducen la latencia y el trabajo repetido. Para instalación paso a paso, consulta también el [README](../README.md); para operaciones multi-tienda, la [guía de API](API_TIENDAS.md).

## Índice

1. [Propósito](#propósito)
2. [Arquitectura](#arquitectura)
3. [Flujo de una consulta](#flujo-de-una-consulta)
4. [Componentes del repositorio](#componentes-del-repositorio)
5. [Servicios y datos persistentes](#servicios-y-datos-persistentes)
6. [Configuración principal](#configuración-principal)
7. [Cambios de rendimiento](#cambios-de-rendimiento)
8. [Instalación y ejecución](#instalación-y-ejecución)
9. [Diagnóstico de latencia](#diagnóstico-de-latencia)
10. [Validación y límites](#validación-y-límites)
11. [Documentación relacionada](#documentación-relacionada)

## Propósito

Amershop es una aplicación académica para atención de tiendas mediante un agente RAG (*Retrieval-Augmented Generation*). Incluye una tienda de demostración y una API multi-tienda: cada tienda puede cargar su catálogo y sus políticas, y mantiene su propia clave, documentos e índice de búsqueda. La interfaz Streamlit sirve como landing, acceso al chat y demostración.

El proveedor local predeterminado es Ollama. Gemini se puede configurar como alternativa mediante `LLM_PROVIDER=gemini` y `GOOGLE_API_KEY`. El agente responde con base en los documentos recuperados; si no encuentra contexto, devuelve una respuesta de abstención en vez de inventar datos.

## Arquitectura

```text
Navegador
   |
   v
Streamlit (frontend: landing y chat)
   | HTTP
   v
FastAPI (backend: API, autenticación, tiendas y RAG)
   |                     |                         |
   v                     v                         v
PostgreSQL/SQLite     FAISS + FastEmbed          Ollama
usuarios e historial  índices por tienda         generación local
```

### Servicios de la aplicación

| Parte | Tecnología | Responsabilidad |
|---|---|---|
| Interfaz | Streamlit | Landing, autenticación, chat y demostración pública |
| API | FastAPI y Uvicorn | Rutas de salud, usuarios, historial, tiendas, documentos y chat |
| Agente | LangChain | Prompt, historial reciente y conexión al modelo de lenguaje |
| Generación local | Ollama | Cargar y ejecutar el modelo configurado en el servidor |
| Búsqueda semántica | FastEmbed y FAISS | Crear embeddings y recuperar fragmentos relevantes |
| Búsqueda léxica | Normalización y utilidades propias | Complementar la búsqueda vectorial con términos y sinónimos |
| Persistencia relacional | PostgreSQL, SQLAlchemy y psycopg | Usuarios, contraseñas cifradas e historial registrado |
| Pruebas | pytest, pytest-asyncio y HTTPX | Verificar API, agente, cargas, búsqueda e índices |
| Despliegue | Docker Compose y Jenkins | Levantar servicios, ejecutar CI y desplegar desde `develop` |

## Flujo de una consulta

1. Streamlit envía la pregunta al backend. Las rutas heredadas sirven la instalación Amershop; `/v1/stores/{slug}/chat` resuelve una tienda conectada y `/v1/demo/chat` utiliza datos ficticios.
2. El backend selecciona el agente y el índice que corresponden a la tienda. Los documentos de una tienda no se mezclan con los de otra.
3. El vector store busca fragmentos con FAISS y búsqueda léxica. El sistema limita el número de fragmentos configurado en `SEARCH_K`.
4. El agente arma el contexto, agrega hasta `MAX_CHAT_HISTORY_MESSAGES` mensajes recientes y envía la consulta al modelo configurado.
5. La respuesta vuelve con sus fuentes. Las rutas del chat registrado guardan la conversación según el usuario; el acceso invitado no crea un historial de usuario persistente.
6. Si la búsqueda no encuentra documentos, el agente contesta sin llamar al modelo generativo.

## Componentes del repositorio

| Ruta | Contenido |
|---|---|
| `backend/main.py` | Aplicación FastAPI, salud, autenticación, conversación e integración multi-tienda |
| `backend/agents/` | Agente RAG y evaluación de documentos recuperados |
| `backend/vectorstore/` | Índice FAISS, embeddings, carga y búsqueda |
| `backend/loaders/` | Lectura de PDF, DOCX, XLSX, PPTX, CSV, JSON, Markdown y HTML |
| `backend/documents/` | Fuentes de ejemplo de catálogo, preguntas, políticas y datos oficiales |
| `backend/tests/` | Pruebas automatizadas del backend |
| `frontend/app.py` | Aplicación Streamlit del chat y autenticación |
| `frontend/landing.py` | Landing, estado de servicios y demostración de otra tienda |
| `docker-compose.yml` | Red, servicios, dependencias, comprobaciones de salud y volúmenes |
| `Jenkinsfile` | Validación, pruebas, construcción y entrega de la rama `develop` |
| `.env.example` | Plantilla de configuración; copiar a `.env` antes de iniciar |
| `docs/` | Guías de API, VPS, contribución, criterios y evidencias |

## Servicios y datos persistentes

Docker Compose declara los siguientes servicios:

- `db`: PostgreSQL 16 para usuarios e historial.
- `ollama`: servidor local del modelo.
- `ollama-pull`: tarea de una sola ejecución que descarga y precarga el modelo antes de iniciar el backend. Puede quedar en estado `Exited` tras terminar correctamente.
- `backend`: API FastAPI y lógica RAG.
- `frontend`: interfaz Streamlit.

Los volúmenes conservan la información al reconstruir contenedores:

| Volumen | Contenido |
|---|---|
| `pgdata` | Base de datos PostgreSQL |
| `ollama_data` | Modelos descargados de Ollama |
| `faiss_data` | Índices locales de FAISS |
| `tenant_data` | Documentos e índices aislados por tienda conectada |
| `fastembed_cache` | Archivos descargados del modelo de embeddings |

`docker compose down` conserva estos volúmenes. `docker compose down -v` los borra; úsalo solo si también deseas eliminar esos datos.

## Configuración principal

Copia `.env.example` a `.env` y revisa sus credenciales. En un `.env` existente hay que actualizar de forma explícita el modelo y los límites: los valores escritos allí prevalecen sobre los predeterminados del código.

| Variable | Valor predeterminado | Efecto |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | Proveedor local; `gemini` requiere `GOOGLE_API_KEY` |
| `OLLAMA_BASE_URL` | `http://ollama:11434` en Compose | Dirección del servidor Ollama |
| `OLLAMA_MODEL` | `llama3.2:1b` | Modelo de 1B parámetros para reducir memoria y tiempo de generación; `llama3.2` de 3B puede ofrecer más calidad a mayor coste |
| `OLLAMA_KEEP_ALIVE` | `-1m` | Valor negativo: conserva el modelo cargado mientras Ollama siga activo; ocupa memoria |
| `OLLAMA_NUM_PREDICT` | `192` | Máximo de tokens generados por respuesta |
| `SEARCH_K` | `4` | Fragmentos recuperados para construir el contexto |
| `MAX_CHAT_HISTORY_MESSAGES` | `6` | Mensajes anteriores que acompañan cada consulta, hasta tres turnos de usuario y asistente |
| `EMBEDDING_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Modelo multilingüe usado al crear y consultar índices |
| `EMBEDDING_CACHE_DIR` | `/app/fastembed_cache` en Compose | Ruta del caché persistido para FastEmbed |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `600` / `100` caracteres | Tamaño de fragmentos; los cambios pueden requerir reconstruir los índices |
| `FAISS_PERSIST_DIR` | `./faiss_db` | Ubicación del índice de la tienda principal |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Valores de `.env.example` | Acceso de PostgreSQL; cambiar las credenciales antes de desplegar |
| `CORS_ORIGINS` | `*` | Orígenes admitidos por la API; restringir en despliegues públicos |

No subas `.env`, claves privadas de tiendas ni credenciales de despliegue a Git.

## Cambios de rendimiento

### Modelo y primera consulta

- El valor predeterminado cambia de `llama3.2` a `llama3.2:1b`. Es más pequeño y puede generar con menos recursos; la calidad de una respuesta puede ser inferior a la versión de 3B.
- `ollama-pull` descarga el modelo y realiza una generación mínima antes de que el backend quede disponible. Así la carga del modelo ocurre durante el inicio del servicio, en vez de esperar a la primera pregunta.
- `OLLAMA_KEEP_ALIVE=-1m` evita descargar el modelo de memoria entre consultas. El servidor conserva la memoria que necesita hasta detenerse.
- `OLLAMA_NUM_PREDICT=192` limita la longitud generada para evitar respuestas innecesariamente extensas.

### Menos contexto por consulta

- `SEARCH_K` baja de 8 a 4 para recuperar menos fragmentos y enviar menos texto al modelo.
- `MAX_CHAT_HISTORY_MESSAGES=6` limita el historial a tres turnos recientes y evita que cada pregunta arrastre toda la conversación.
- La medición del agente registra tiempo de recuperación, tiempo de generación, tiempo total, número de documentos y caracteres de contexto y respuesta. El registro permite saber si la espera se concentra en búsqueda o en el modelo.

### Caché y dependencias

- `fastembed_cache` conserva los archivos del modelo de embeddings y evita volver a descargarlos después de reconstruir el backend. La primera ejecución todavía debe descargarlo.
- Se eliminan dependencias directas que no se usan: el paquete agregado `langchain` en backend y `python-dotenv` en frontend. El backend mantiene `python-dotenv`, donde sí se carga `.env`.

## Instalación y ejecución

La guía detallada está en el [README](../README.md). El recorrido mínimo es:

```bash
cp .env.example .env
# Editar las contraseñas y secretos de .env
docker compose up -d --build
docker compose ps
```

En PowerShell, copia la plantilla con `Copy-Item .env.example .env`. Si ya tienes un `.env`, configura al menos:

```env
OLLAMA_MODEL=llama3.2:1b
OLLAMA_KEEP_ALIVE=-1m
OLLAMA_NUM_PREDICT=192
SEARCH_K=4
MAX_CHAT_HISTORY_MESSAGES=6
```

La primera ejecución necesita descargar las imágenes, el modelo de lenguaje, dependencias y embeddings, e indexar los documentos. El tiempo depende de la red, CPU/GPU, RAM y volumen del catálogo. La precarga evita la carga fría del modelo al consultar, pero no hace instantáneas las descargas iniciales ni garantiza una duración fija de respuesta.

Para actualizar una instalación existente después de cambiar código o dependencias:

```bash
git pull origin develop
docker compose up -d --build
```

La página principal y la API se publican localmente en `http://localhost:8501` y `http://localhost:8000`. La documentación interactiva de FastAPI se encuentra en `http://localhost:8000/docs`.

## Diagnóstico de latencia

Estado y logs:

```bash
docker compose ps
docker compose logs --tail=100 ollama ollama-pull backend
docker compose logs -f backend
```

El backend registra líneas `RAG completado` con `recuperacion`, `generacion` y `total`. Si la generación concentra el tiempo, revisa el modelo, los recursos disponibles y que Ollama siga activo con:

```bash
docker compose exec ollama ollama ps
docker compose exec ollama ollama list
```

Si la recuperación tarda o el backend vuelve a descargar embeddings al reconstruirse, verifica el volumen `fastembed_cache` y `EMBEDDING_CACHE_DIR`. Para cambiar a un modelo de 3B, configura `OLLAMA_MODEL=llama3.2` y reconstruye; su descarga y consumo de memoria serán mayores.

## Validación y límites

La validación automatizada del backend se ejecuta con:

```bash
docker compose run --rm --build --no-deps backend pytest -q
```

El pipeline Jenkins definido por `Jenkinsfile` revisa la configuración Compose, compila backend y frontend, ejecuta pytest y construye sus imágenes. Solo despliega automáticamente desde `develop` con las credenciales SSH configuradas para el VPS.

La aplicación no tiene un SLA fijo de respuesta: el rendimiento final depende del equipo que ejecute Ollama, de la carga, de la temperatura térmica, del estado del modelo y de la red durante las descargas. El modelo 1B y la reducción del contexto favorecen rapidez y memoria, con un posible coste de precisión. El primer arranque seguirá siendo más lento por las descargas e indexación iniciales.

La suite completa del backend se ejecutó en el entorno Python local: `45 passed, 3 warnings in 195.00s`. La configuración YAML también se analizó correctamente. Estas pruebas no ejercitan un servidor Ollama real. No se ejecutó el stack completo en Docker en el equipo de desarrollo: la máquina Windows disponible no tiene WSL habilitado y dispone de menos memoria que la requerida por Docker Desktop. Por eso no se publica aquí una medición real de respuesta extremo a extremo con Ollama.

## Documentación relacionada

- [README: instalación, API, pruebas y solución de problemas](../README.md)
- [API multi-tienda y claves](API_TIENDAS.md)
- [Despliegue en VPS con Docker y Jenkins](DEPLOY_VPS.md)
- [Guía ilustrada completa en PDF](GUIA_ILUSTRADA_IMPLEMENTACION_VPS_JENKINS.pdf)
- [Guía ilustrada completa en Word (DOCX)](GUIA_ILUSTRADA_IMPLEMENTACION_VPS_JENKINS.docx)
- [Guía ilustrada compatible con Word (DOC/RTF)](GUIA_ILUSTRADA_IMPLEMENTACION_VPS_JENKINS.doc)
- [Flujo para contribuir y abrir PR](CONTRIBUTION.md)
- [Decisiones sobre contradicciones documentales](CONTRADICCIONES.md)
- [Checklist de entregas](ENTREGA_CICD_CHECKLIST.md)
- [Evidencias visuales y de ejecución](evidencias/README.md)
