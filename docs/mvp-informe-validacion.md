# BarFlow — Informe de validación del MVP

**Fecha de registro:** 13 de diciembre de 2026
**Alcance:** MVP en entorno local Windows
**Rama:** `release/mvp`
**Commit:** `ba48374d30026081edc3264817d4bf9d05d4d8c7`
**Base de pruebas manuales:** `barflow_mvp` (MySQL 9.7, puerto 3307)

## 1. Resumen ejecutivo

El MVP de BarFlow fue probado en ejecución real mediante frontend React, backend Flask y MySQL. El usuario informó que los módulos explorados funcionan correctamente y confirmó, de manera expresa, el inicio de sesión con contraseña de ocho caracteres, el guardado de bebidas, el diseño responsive y la interfaz principal (HUD).

El resultado es una **validación funcional manual satisfactoria en el entorno local**, no una certificación de producción ni una prueba completa de todas las combinaciones y casos límite.

## 2. Verificaciones técnicas observadas

| Control | Evidencia comunicada | Estado |
| --- | --- | --- |
| Rama de lanzamiento | `release/mvp` | Verificada |
| Commit de corrección de sesiones | `ba48374` con cambios en `backend/app/__init__.py` y `backend/tests/test_auth.py` | Verificado |
| Conexión efectiva a MySQL | `DATABASE() = barflow_mvp`, `CURRENT_USER() = barflow_mvp_app@127.0.0.1`, `@@port = 3307` | Verificada |
| Base inicialmente vacía | 0 tablas antes de migrar | Verificada |
| Alembic | Revisión `0005_ai_recommendations` después de migrar | Verificada |
| Esquema | 23 tablas después de migrar | Verificado |
| Estado de Git después de migración | Sin modificaciones reportadas | Verificado |

## 3. Pruebas automatizadas

Ejecución reportada de `pytest` en `backend/tests`:

- **180 casos recolectados**.
- **167 aprobados**.
- **13 omitidos**.
- **0 fallidos**.
- Duración reportada: **8,21 segundos**.

La prueba específica añadida para el registro de sesiones terminó con `1 passed, 25 deselected`; la suite de autenticación completa terminó con `26 passed`.

La comprobación de sesiones con simulaciones verificó que `barflow_dev` y `barflow_mvp` habilitan `auth_sessions`, y que `barflow_test` y una base no autorizada no lo hacen. **Las pruebas omitidas no deben contarse como integraciones MySQL aprobadas**; su omisión queda como limitación de cobertura automatizada.

Se había reportado en una validación previa del proyecto que el frontend tenía **31 pruebas Vitest aprobadas** y compilación Vite satisfactoria. No se repitió esa suite en esta fase final, por lo que ese resultado debe considerarse evidencia previa, no ejecución nueva en el commit `ba48374`.

## 4. Pruebas manuales

| Área | Resultado comunicado | Nivel de evidencia |
| --- | --- | --- |
| Registro / inicio de sesión | Funciona con contraseña de ocho caracteres | Confirmación explícita del usuario |
| Catálogo de bebidas | Las bebidas se guardan correctamente | Confirmación explícita del usuario |
| Diseño responsive | Funciona correctamente | Confirmación explícita del usuario |
| HUD / panel principal | Funciona correctamente | Confirmación explícita del usuario |
| Resto del recorrido funcional | El usuario informó: «funciona todo bien» después de las pruebas | Confirmación general; sin acta detallada por caso |

**Criterio de cierre aplicado:** experiencia manual local satisfactoria según el usuario, respaldada por pruebas automatizadas sin fallos en los casos ejecutados.

No se registró en esta conversación un acta individual de resultados para cada escenario de locales, inventario, eventos, cálculo, compras, recepción, permisos y persistencia tras reinicio. No se deben transformar esas pruebas en evidencia detallada inexistente.

## 5. Limitaciones y asuntos pendientes

1. **Gemini:** integración externa experimental; las solicitudes reales previas devolvieron HTTP 400. Su funcionamiento remoto no está validado y queda fuera del criterio obligatorio de aceptación del MVP.
2. **Consumo real avanzado:** la implementación del trabajo de `feature/real-consumption` no fue incorporada a `release/mvp`; no declarar esa funcionalidad como entregada en este cierre.
3. **Integración MySQL automatizada:** 13 casos omitidos en la ejecución comunicada. Las pruebas manuales reales no sustituyen toda esa cobertura.
4. **Producción:** no se documentaron auditoría de seguridad completa, backups/restauración, despliegue remoto, observabilidad o pruebas de carga. El cierre se limita al entorno local.
5. **Incidencias visuales previas:** cualquier observación de versiones anteriores que no se haya reproducido y documentado nuevamente no se considera fallo confirmado de esta revisión.

## 6. Dictamen de cierre

**Estado recomendado: MVP validado para demostración y uso de prueba en entorno local.**

Antes de declarar producción o una versión estable distribuible, definir criterios adicionales de seguridad, despliegue, respaldo, pruebas de integración y aceptación formal. Registrar en Git la documentación final mediante autorización independiente.
