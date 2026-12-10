# Reglas de desarrollo

1. Trabajar en una etapa por vez y esperar la revisión del usuario antes de avanzar.
2. ChatGPT analiza, propone y revisa el trabajo de cada etapa.
3. El usuario aprueba explícitamente el alcance antes de que se realicen cambios.
4. Codex implementa exclusivamente el alcance autorizado. Cualquier ampliación requiere una nueva aprobación.
5. El usuario ejecuta o revisa las pruebas reales.
6. Cada commit requiere una autorización independiente de la aprobación de la etapa.
7. Incorporar funcionalidades y reglas de negocio únicamente cuando estén aprobadas.
8. Solicitar autorización para modificar decisiones previas o un diseño visual aprobado. Mantener documentadas las decisiones pendientes.
9. Obtener aprobación antes de cualquier push, despliegue o migración destructiva.
10. Mantener los secretos fuera del repositorio, el frontend y las salidas compartidas.
11. Informar los comandos, las verificaciones y las pruebas realmente ejecutadas, junto con sus resultados.
12. Explicar las decisiones técnicas en español.
13. Usar Conventional Commits para los commits autorizados.
14. Obtener autorización explícita antes de ejecutar `git push --force` o reescribir el historial.
