# Checklist de entrega según el PDF

Estados:
- **Preparado en el repositorio**: el código o la guía está en esta rama.
- **Se completa en la VPS**: requiere ejecutar los pasos con credenciales del equipo.
- **Actividad del equipo**: requiere datos, responsables o exposición que no están dentro del repositorio.

## Entrega 1 · Contenedores

- [x] Código organizado, Dockerfiles, Compose, variables y manual técnico.
- [x] Tienda demo con su agente y API multi-tienda.
- [x] Persistencia PostgreSQL, índice léxico local y documentos por tienda.
- [ ] Capturar evidencia de la versión final ejecutándose con Compose en la VPS.
- [ ] Actualizar el tablero del equipo con responsables y tareas.
- [ ] Preparar la presentación de avance.

## Entrega 2 · CI/CD

- [x] Definición reproducible del pipeline en `Jenkinsfile`.
- [x] Etapas de checkout, build, pruebas, Docker build y delivery a `develop`.
- [x] Suite de pytest conectada al pipeline y ejecutada dentro del target Docker `test`.
- [x] Guía de Jenkins, webhook, credenciales y despliegue en [DEPLOY_VPS.md](DEPLOY_VPS.md).
- [ ] Instalar/desbloquear Jenkins en una VPS e integrar el repositorio.
- [ ] Guardar credenciales de despliegue y configurar el webhook de GitHub.
- [ ] Ejecutar al menos un build completo y confirmar 5 o más pruebas aprobadas en Jenkins.
- [ ] Confirmar que Delivery actualiza la app y revisar `docker compose ps`.
- [ ] Guardar capturas del pipeline verde, webhook recibido, servicios Compose saludables y demo atendiendo preguntas.
- [ ] Actualizar el tablero de equipo con trabajo/encargados y preparar la sustentación.

## Evidencias que conviene guardar

Guárdalas en `docs/evidencias/` sin incluir contraseñas, claves API ni pantallas con secretos:

1. Jenkins con las etapas completadas.
2. Resultado de pytest en el contenedor de pruebas, con el número de pruebas aprobadas.
3. Historial de entrega del webhook en GitHub.
4. `docker compose ps` en la VPS después del delivery.
5. Landing pública y respuesta de Numa con una pregunta del catálogo.

Las capturas Compose y pytest que ya existen corresponden a una versión anterior del stack y no acreditan el flujo actual con Gemini. No se debe marcar el pipeline como aprobado hasta ejecutar Jenkins en la VPS y guardar resultados reales de esta versión.
