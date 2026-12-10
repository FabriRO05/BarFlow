# Requisitos funcionales de BarFlow v3

BarFlow está dirigido a organizadores de eventos, bares y restaurantes. Permite planificar cantidades de bebidas, gestionar catálogo e inventario, estimar compras y costos, recibir recomendaciones de Gemini y comparar las estimaciones con el consumo real.

## Historias de usuario originales

Los enunciados y criterios corresponden al modelo académico. Las actualizaciones del v3 y la matriz de permisos rigen el alcance operativo. En particular, el alta, la baja, la modificación de catálogo y el acceso a costos mencionados en HU-02 se sujetan a esa matriz.

### HU-01 — Cálculo de botellas según invitados y tipo de evento

Como organizador de eventos / dueño de bar, quiero ingresar la cantidad de invitados, el tipo de evento y la duración, para obtener automáticamente la cantidad estimada de botellas de cada bebida que debo comprar o reservar.

**Prioridad:** Alta (Must Have). **Story Points:** 8. **Sprint académico:** 1.

1. Seleccionar el tipo de evento, como fiesta privada, cumpleaños, casamiento, after-office o bar diario.
2. Ingresar número de invitados y duración estimada.
3. Mostrar cantidades recomendadas por bebida y presentación.
4. Ajustar manualmente el factor de consumo entre conservador, normal y generoso.
5. Guardar o exportar el resultado como lista de compra del evento.

La fórmula exacta queda pendiente.

### HU-02 — Gestión de inventario de botellas y presentaciones

Como encargado de stock, quiero registrar entradas, salidas y ubicaciones de cada presentación de bebida, para conocer en tiempo real cuántas botellas tengo disponibles y dónde están.

**Prioridad:** Alta (Must Have). **Story Points:** 5. **Sprint académico:** 1.

1. Dar de alta, de baja o modificar productos, con nombre, marca, tipo, presentación en ml y precio de costo.
2. Registrar movimientos por compra, consumo, evento y ajustes.
3. Visualizar existencias por ubicación.
4. Alertar cuando el stock quede por debajo del mínimo configurado.

El v3 incorpora ubicaciones como entidades independientes y exige trazabilidad de los movimientos.

### HU-03 — Generación de lista de compra y estimación de costos

Como organizador, quiero obtener una lista de compra priorizada con el costo estimado, para saber cuánto dinero necesito y qué debo adquirir primero.

**Prioridad:** Media (Should Have). **Story Points:** 3. **Sprint académico:** 2.

1. Calcular faltantes comparando la necesidad del evento con el stock actual.
2. Estimar costos según los precios registrados.
3. Marcar ítems como comprados.
4. Exportar la lista a PDF o texto.

El stock aumenta exclusivamente al confirmar la recepción física, con su cantidad y ubicación. El v3 admite listas de reposición general sin evento asociado.

### HU-04 — Sugerencias de cantidades con Inteligencia Artificial

Como organizador o dueño de bar, quiero recibir sugerencias de cantidades de botellas generadas por un modelo de IA entrenado con datos de eventos anteriores y tipo de público, para mejorar la precisión del cálculo y reducir el riesgo de sobrestock o falta de bebida.

**Prioridad:** Alta (Must Have). **Story Points:** 13. **Sprint académico:** 2–3.

1. Activar opcionalmente las sugerencias de IA.
2. Proporcionar el tipo de evento, la cantidad de invitados, la duración, el clima opcional y el historial disponible.
3. Recibir cantidades sugeridas por bebida y su justificación.
4. Aceptar, modificar o rechazar recomendaciones.
5. Registrar feedback.
6. Mantener disponible el cálculo tradicional cuando la IA falle.

El v3 define a Gemini como proveedor de recomendaciones, invocado exclusivamente desde el backend con el historial del local autorizado. El alcance de Gemini se limita a sugerir cantidades y orientar compras. Inventario, costos y parámetros globales quedan fuera de sus operaciones.

### HU-05 — Reportes de consumo y análisis post-evento

Como dueño de bar / organizador recurrente, quiero ver reportes de lo que realmente se consumió versus lo estimado, para aprender de cada evento y mejorar las próximas predicciones.

**Prioridad:** Media (Should Have). **Story Points:** 5. **Sprint académico:** 3.

1. Registrar el consumo real al terminar el evento.
2. Comparar estimaciones y consumos por bebida.
3. Mostrar el porcentaje de error y las bebidas sobrestimadas o subestimadas.
4. Usar el historial real para futuras recomendaciones de IA.

El Dueño y el Encargado pueden registrar consumo real. El v3 lo almacena en la entidad independiente `ConsumoReal`.

## Decisiones estructurales aprobadas

| Nº | Área | Decisión |
| --- | --- | --- |
| 1 | Multi-local | Un empleado puede pertenecer a varios locales. |
| 2 | Catálogo | Se copia el catálogo base y se personaliza por local. |
| 3 | Eventos privados | Todo evento pertenece a un `Local`, que también puede representar un espacio de trabajo. |
| 4 | Cálculos | Se conservan las versiones históricas. |
| 5 | Borradores | Se permiten borradores vacíos y se validan antes de confirmar. |
| 6 | Ubicaciones | `Ubicacion` es una entidad independiente. |
| 7 | Encargado | Gestiona inventario, recepciones y consumo real. La administración financiera queda a cargo del Dueño. |
| 8 | Compras | Se permiten compras para eventos o reposición general. |
| 9 | IA | `SugerenciaIA` y `FeedbackIA` son entidades independientes. |
| 10 | Rol por local | Cada usuario tiene un único rol por local. |
| 11 | Espacio de trabajo | `Local` representa establecimientos y espacios de trabajo. |
| 12 | Recepciones | Se permiten recepciones parciales con historial. |
| 13 | Consumo real | `ConsumoReal` es una entidad independiente. |

## Matriz de permisos

Los dos roles operativos son Dueño/Organizador y Encargado de Stock. El mismo usuario puede ejercer roles diferentes en distintos locales. Flask validará identidad, local activo, membresía, rol y pertenencia de los recursos en cada operación.

| Operación | Dueño/Organizador | Encargado de Stock |
| --- | --- | --- |
| Crear y administrar locales | Sí | No |
| Gestionar empleados e invitaciones | Sí | No |
| Consultar catálogo | Sí | Sí |
| Crear o modificar bebidas y presentaciones | Sí | No, según la matriz conceptual v3. Edición pendiente de precisión. |
| Modificar precios de costo | Sí | No |
| Consultar existencias | Sí | Sí |
| Administrar ubicaciones | Sí | Sí, con alcance detallado pendiente. |
| Registrar entradas, salidas y ajustes de stock | Sí | Sí |
| Consultar historial de movimientos | Sí | Sí |
| Crear y editar eventos | Sí | No |
| Ejecutar cálculos | Sí | No |
| Solicitar sugerencias Gemini | Sí | No |
| Crear y modificar listas de compra | Sí | No |
| Consultar cantidades pendientes de recepción | Sí | Sí, con precios y costos excluidos. |
| Confirmar recepciones, incluidas las parciales | Sí | Sí |
| Consultar precios y costos | Sí | No |
| Registrar consumo real | Sí | Sí |
| Cerrar eventos | Sí | No |
| Consultar informes completos | Sí | No, según la matriz conceptual v3. Acceso a informes operativos no financieros pendiente de precisión. |
| Exportar informes financieros | Sí | No |

Toda ampliación de permisos requiere aprobación, incluidos los detalles pendientes de edición de catálogo, administración de ubicaciones y consulta de informes operativos por el Encargado.

## Reglas de negocio confirmadas

- **Cálculo.** Referencia de 3 a 5 unidades por adulto y promedio configurable de 45 ml de bebida alcohólica por trago. Gaseosa, agua y jugo se tratan como mezcladores. Cuando existen recetas específicas se usan sus cantidades reales. El usuario puede ajustar la estimación.
- **Inventario.** Control por local, presentación y ubicación, con alertas por mínimos configurados. El stock debe mantenerse en cero o más. Los movimientos son auditables y transaccionales.
- **Compras.** Se conserva el historial de recepciones parciales. Cada recepción confirmada registra cantidades y ubicaciones válidas y genera entradas de stock. Se debe impedir la doble recepción.
- **Gemini.** Se invoca desde Flask para recomendaciones de cantidades y orientación de compras. Usa el historial del mismo local, puede considerar datos meteorológicos opcionales y su respuesta se valida. El cálculo tradicional sigue disponible ante fallas.
- **Seguridad.** Las contraseñas se almacenarán con hash robusto. Las invitaciones son individuales, seguras y de un solo uso, con código almacenado como hash, vencimiento, revocación y límite de intentos. Se exige aislamiento por local, autorización por operación, trazabilidad de acciones críticas y protección de secretos fuera de Git y del frontend.

## Decisiones pendientes

| Área | Definiciones pendientes |
| --- | --- |
| Autenticación y acceso | Suspensión y eliminación de membresías, transferencia o conservación de propiedad del local, implementación concreta de roles académicos y permisos. |
| Inventario y compras | Historial de precios y cantidades, corrección de movimientos, vínculo exacto entre recepciones e ingresos de stock, recepción en varias ubicaciones y estados detallados de compra y recepción. |
| Motor de cálculo | Fórmula exacta, significado de la unidad de consumo, período de referencia de las 3 a 5 unidades, influencia de la duración, factores por tipo de evento, distribución entre bebidas, tratamiento de menores, redondeos y selección de la versión vigente. |
| Gemini e informes | Edición del feedback, datos históricos necesarios para comparar cálculos, reglas de cierre de eventos, estados definitivos y gestión de versiones históricas e informes. |
| Diseño físico | Atributos adicionales, claves, detalle de relaciones de `BebidaBase`, `PresentacionBase`, `ItemRecepcion` y `ReporteConsumo`, atributos históricos y reglas de vinculación. |
