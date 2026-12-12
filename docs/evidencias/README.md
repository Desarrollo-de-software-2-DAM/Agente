# Evidencias de ejecución — Amershop

Esta carpeta conserva capturas de una ejecución anterior del proyecto. No
deben usarse para afirmar que la versión actual de Gemini se probó en Docker.

## Capturas disponibles

| Archivo | Descripción |
|---|---|
| Docker_compose_up.png | Construcción de la versión anterior con Ollama y FAISS. |
| Docker_compose_ps.png | Estado de contenedores de la versión anterior. |
| Login.png | Interfaz de autenticación; la pantalla sigue vigente. |
| ChatAgente.png | Interfaz de chat; la captura no muestra streaming de Gemini. |
| Docker_pytest.png | Ejecución antigua; no representa el target Docker actual. |
| arquitectura_actual.png | Diagrama actualizado de Streamlit, FastAPI, búsqueda local y Gemini. |

La ejecución actual debe capturarse desde Jenkins y la VPS después de probar
la rama integrada.
