# BarFlow — Historial de desarrollo y registro de prompts del MVP

**Fecha de registro:** 13 de diciembre de 2026
**Propósito:** conservar la secuencia de decisiones, etapas, validaciones y referencias de Git que sustentan el cierre del MVP.

> **Alcance documental:** este archivo registra un **resumen reconstruido** a partir de las decisiones y resultados disponibles en la conversación. **No es una transcripción literal de todos los prompts enviados a Codex.** Donde no está disponible el texto exacto de un prompt se identifica el objetivo de la instrucción, no se inventa su redacción.

## 1. Principios del proyecto

- Stack: backend Flask (Python), SQLAlchemy/PyMySQL, MySQL, frontend React y Vite; migraciones Alembic; pruebas pytest y Vitest.
- Modelo general: entidades `Local`, ubicaciones independientes, usuarios con roles por local, catálogo base personalizable por local, eventos asociados a local, borradores y confirmaciones, historiales de cálculo y recepción.
- Trabajo por etapas con autorización explícita para cambios de archivos, dependencias, migraciones, commits, merges y pushes.
- Ramas Git con nombres en inglés; mensajes de commit con tipo Conventional Commits en inglés y descripción en español.
- Preservación del entorno virtual y de las bases preexistentes. Sin repositorio remoto ni push dentro de este cierre.

## 2. Etapas y decisiones principales

| Etapa | Objetivo / resultado resumido | Estado documentado |
| --- | --- | --- |
| 00 | Preparación y reconocimiento del entorno local | Cerrada con aprobación |
| 01 | Análisis funcional, modelo conceptual y matriz de permisos | Cerrada con aprobación |
| 02 | Estructura del repositorio y documentos iniciales | Cerrada con aprobación |
| 03 | Diseño del backend base Flask, SQLAlchemy/PyMySQL, configuración y salud | Planificación aprobada inicialmente; implementación se desarrolló posteriormente |
| Evolución del backend | Autenticación, catálogo/inventario, eventos/cálculos, compras y soporte de IA | Incluidos en el esquema MVP hasta `0005` |
| Evolución del frontend | Interfaz React/Vite y vista responsive | Probada manualmente en el MVP |
| Corrección de sesiones | Admitir `barflow_mvp`, mantener `barflow_dev` y excluir `barflow_test` | Aplicada, probada y guardada en Git |
| Preparación de base MVP | Crear base y usuario propios; corregir contraseña; ejecutar revisiones `0001`–`0005` | Verificada en MySQL |
| Validación manual | Autenticación, bebidas, interfaz responsive y recorrido funcional informado | Satisfactoria según el usuario |
| Cierre documental | Guía, informe y registro histórico | Preparado para revisión e incorporación |

## 3. Referencias Git confirmadas

| Referencia | Descripción |
| --- | --- |
| `main` | Rama principal histórica del proyecto; no se modificó durante este cierre |
| `release/mvp` | Rama activa del cierre del MVP |
| `57c426c` | Estado anterior a la corrección de sesiones; ya contenía la regla de contraseñas de registro de 8–128 caracteres |
| `ba48374d30026081edc3264817d4bf9d05d4d8c7` | `fix: habilitar sesiones en la base aislada del MVP` |
| `feature/real-consumption` (`32110aa` según registro) | Trabajo avanzado conservado por separado, fuera del lanzamiento MVP |
| `C:\Programacion\barflow-mvp` | Worktree auxiliar, último estado informado: detached HEAD en `57c426c` |

No se ejecutó push ni merge durante los pasos de cierre descritos.

## 4. Registro de objetivos de prompts / instrucciones

**Nota:** los siguientes puntos son objetivos reconstruidos, no prompts literales. Para un archivo de prompts exactos deben incorporarse las transcripciones originales desde el historial de Codex o los registros que conserve el usuario.

| Orden temático | Objetivo de prompt o instrucción | Resultado / decisión |
| --- | --- | --- |
| 01 | Definir reglas de desarrollo, aprobaciones y límites del agente | Proceso de trabajo por etapas |
| 02 | Definir requisitos funcionales, entidades y permisos | Modelo conceptual y matriz aprobados |
| 03 | Inicializar carpetas, documentación y Git | Estructura `backend/`, `frontend/`, `database/`, `docs/` |
| 04 | Definir Flask, acceso a MySQL y pruebas de salud | Flask + SQLAlchemy + PyMySQL + pytest |
| 05 | Desarrollar autenticación y sesiones | Base de autenticación incluida en MVP |
| 06 | Incorporar catálogo e inventario | Migración `0002_catalog_inventory` |
| 07 | Incorporar eventos y cálculo | Migración `0003_events_calculation` |
| 08 | Incorporar compras | Migración `0004_purchasing` |
| 09 | Incorporar recomendaciones/feedback de IA | Migración `0005_ai_recommendations`; Gemini remoto pendiente |
| 10 | Implementar interfaz React/Vite responsive | Interfaz probada manualmente |
| 11 | Corregir compatibilidad del registro con contraseñas de ocho caracteres | Estado de release en `57c426c` |
| 12 | Habilitar sesiones en una base de MVP aislada | Commit `ba48374`; regresión añadida |
| 13 | Crear base, usuario y privilegios independientes | `barflow_mvp`, `barflow_mvp_app` |
| 14 | Aplicar migraciones controladas al MVP | 23 tablas, revisión `0005` |
| 15 | Ejecutar pruebas automáticas y manuales | 167 aprobadas, 13 omitidas; validación manual satisfactoria |

## 5. Incidencias relevantes y decisiones

### Entorno y repositorio

Se registraron problemas anteriores del sandbox de Codex con permisos de acceso a `.git` y errores al ejecutar comandos. La recuperación se basó en comprobaciones Git desde PowerShell, sin modificar el entorno virtual ni forzar operaciones no autorizadas.

### Sesiones y base aislada

El backend habilitaba el gestor de sesiones solo para `barflow_dev`. Se amplió explícitamente la condición para admitir `barflow_mvp`, manteniendo fuera a `barflow_test` y bases desconocidas. Se agregaron pruebas automatizadas; el commit correspondiente fue `ba48374`.

### Error MySQL 1045

El usuario de MySQL se creó inicialmente con una contraseña de ejemplo sin sustituir. Tras restablecer la contraseña y confirmar la configuración de `.env`, la conexión real respondió con base `barflow_mvp`, usuario `barflow_mvp_app@127.0.0.1` y puerto `3307`.

### Migraciones

Se confirmó que `backend/migrations/env.py` utiliza `load_settings().database_url`. La base nueva partió de cero tablas; tras aplicar Alembic hasta `0005_ai_recommendations`, se reportaron 23 tablas y la revisión esperada.

### Gemini

Se observaron respuestas HTTP 400 en intentos reales con el proveedor. Se decidió no bloquear el cierre del MVP por esa integración externa.

### Consumo real avanzado

El trabajo de consumo real quedó preservado fuera de la rama de lanzamiento; no se mezcló con el esquema `0001`–`0005`.

## 6. Evidencia a conservar antes de un cierre formal

- Salida resumida de pytest: `167 passed, 13 skipped`.
- Referencia de la prueba de sesiones: `backend/tests/test_auth.py`.
- Commit y diff de la corrección: `ba48374`.
- Estado migratorio en `barflow_mvp`: `0005_ai_recommendations`, 23 tablas.
- Informe de pruebas manuales del usuario y limitaciones declaradas.
- Si se requiere auditoría de prompts, exportar los prompts **originales** desde sus conversaciones/logs y agregarlos como anexo separado, con fecha y contexto; no convertir esta reconstrucción en cita literal.

## 7. Próximas operaciones (no ejecutadas por este documento)

- Revisar e incorporar estos documentos en `docs/`.
- Crear un commit documental independiente, solamente con autorización explícita.
- Considerar una etiqueta local de versión (por ejemplo `v0.1.0`) únicamente después de autorizarla y decidir los criterios formales de lanzamiento.
- Mantener excluida la integración Gemini remota de los criterios de aceptación actuales y conservar por separado `feature/real-consumption`.
