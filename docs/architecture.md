# Arquitectura conceptual de BarFlow v3

BarFlow usará Python 3.14.5 y Flask para el backend, React con Vite para el frontend y MySQL Server 9.7.0 para la persistencia relacional. La instancia de desarrollo de MySQL está definida en `127.0.0.1:3307`. React consumirá la API de Flask y el acceso a MySQL quedará en el backend.

## MVC con servicios y repositorios

| Componente | Responsabilidad |
| --- | --- |
| Modelo | Representa las entidades, sus relaciones y las invariantes del dominio. |
| Vista | Implementa componentes, formularios, navegación y validaciones de interfaz en React. Presenta las respuestas de la API. |
| Controladores | Reciben solicitudes en rutas Flask, validan su formato, aplican los controles de acceso del backend y delegan en servicios. |
| Servicios | Orquestan los casos de uso, aplican las reglas de negocio y coordinan operaciones de cálculo, inventario, compras, IA y reportes. |
| Repositorios | Encapsulan consultas y escrituras en MySQL y aplican el ámbito del local a los datos operativos. |

Las rutas Flask delegan fórmulas de cálculo y reglas de negocio en los servicios y el modelo. React valida los datos de entrada para facilitar el uso de los formularios. Flask valida las solicitudes, los permisos y las reglas del dominio antes de ejecutar cada operación. MySQL aporta claves foráneas, restricciones y transacciones. El diseño físico y las migraciones versionadas corresponden a etapas posteriores autorizadas.

## Entidades por módulo

El modelo incluye 22 entidades conceptuales persistentes propuestas. El número definitivo de tablas, los atributos adicionales y las claves se definirán en el diseño físico.

| Módulo | Entidad | Responsabilidad conceptual |
| --- | --- | --- |
| Usuarios y establecimientos | `Usuario` | Identidad, autenticación y pertenencia a locales. |
| Usuarios y establecimientos | `Local` | Establecimiento o espacio de trabajo que delimita sus datos operativos. |
| Usuarios y establecimientos | `UsuarioLocal` | Membresía que vincula usuario y local y establece un único rol para esa pareja. |
| Usuarios y establecimientos | `InvitacionEmpleado` | Invitación individual con código almacenado como hash, de un solo uso, con vencimiento, revocación y límite de intentos. |
| Catálogo e inventario | `BebidaBase` | Plantilla general del catálogo precargado. |
| Catálogo e inventario | `PresentacionBase` | Presentación de una bebida base. |
| Catálogo e inventario | `Bebida` | Producto personalizable del catálogo de un local. |
| Catálogo e inventario | `Presentacion` | Presentación de una bebida local con volumen y unidad. |
| Catálogo e inventario | `Ubicacion` | Ubicación de un local, como depósito, barra o heladera. |
| Catálogo e inventario | `ItemStock` | Existencia de una presentación en una ubicación, con stock disponible y mínimo de alerta. |
| Catálogo e inventario | `MovimientoStock` | Entrada, salida o ajuste auditable con cantidad, fecha y responsable. Puede referenciar un evento o una compra. |
| Eventos y cálculo | `Evento` | Evento de un local con invitados, fecha, duración, tipo y estado. |
| Eventos y cálculo | `CalculoEvento` | Versión identificable de una estimación de evento. |
| Eventos y cálculo | `NecesidadBebida` | Cantidad requerida de una presentación en una versión de cálculo, con sus ajustes. |
| Compras y recepciones | `ListaCompra` | Lista de un local para un evento opcional o para reposición general. |
| Compras y recepciones | `ItemListaCompra` | Producto o presentación requerida, con cantidad y datos para estimar costos. |
| Compras y recepciones | `RecepcionCompra` | Registro de una recepción física, incluida una entrega parcial. |
| Compras y recepciones | `ItemRecepcion` | Presentación y cantidad recibida, con ubicación de destino identificada. |
| Inteligencia artificial | `SugerenciaIA` | Recomendación de Gemini vinculada a una versión de cálculo. |
| Inteligencia artificial | `FeedbackIA` | Registro de aceptación, modificación o rechazo de una sugerencia. |
| Consumo e informes | `ConsumoReal` | Cantidad consumida de una presentación en un evento. El evento determina el local. |
| Consumo e informes | `ReporteConsumo` | Comparación de cantidades estimadas, sugeridas y reales, con métricas de error y sobreestimación o subestimación. |

## Relaciones y multiplicidades

La tabla indica cuántos registros admite cada extremo de una relación. Por ejemplo, cada `Evento` pertenece a un `Local` y cada `Local` puede tener cero o muchos eventos.

| Lado A | Lado B | A por cada B | B por cada A |
| --- | --- | --- | --- |
| `Usuario` | `UsuarioLocal` | 1 | 0..* |
| `Local` | `UsuarioLocal` | 1 | 0..* |
| `Local` | `InvitacionEmpleado` | 1 | 0..* |
| `Local` | `Bebida` | 1 | 0..* |
| `Bebida` | `Presentacion` | 1 | 0..* |
| `Local` | `Ubicacion` | 1 | 0..* |
| `Presentacion` | `ItemStock` | 1 | 0..* |
| `Ubicacion` | `ItemStock` | 1 | 0..* |
| `ItemStock` | `MovimientoStock` | 1 | 0..* |
| `Local` | `Evento` | 1 | 0..* |
| `Evento` | `CalculoEvento` | 1 | 0..* |
| `CalculoEvento` | `NecesidadBebida` | 1 | 0..* |
| `Presentacion` | `NecesidadBebida` | 1 | 0..* |
| `CalculoEvento` | `SugerenciaIA` | 1 | 0..* |
| `SugerenciaIA` | `FeedbackIA` | 1 | 0..* |
| `Evento` | `ConsumoReal` | 1 | 0..* |
| `Presentacion` | `ConsumoReal` | 1 | 0..* |
| `Local` | `ListaCompra` | 1 | 0..* |
| `Evento` | `ListaCompra` | 0..1 | 0..* |
| `ListaCompra` | `ItemListaCompra` | 1 | 0..* |
| `ListaCompra` | `RecepcionCompra` | 1 | 0..* |
| `RecepcionCompra` | `ItemRecepcion` | 1 | 0..* |

La opcionalidad del evento en una lista de compra sigue la aclaración del v3 sobre reposición general. Cuando la lista tiene evento, ambos pertenecen al mismo local. Cada local dispone de una copia personalizable del catálogo base. Las existencias se identifican por local, presentación y ubicación. La ubicación debe pertenecer al local correspondiente y cualquier duplicación de existencias para una misma presentación y ubicación requiere una regla de dominio aprobada.

Las necesidades pertenecen a una versión específica de cálculo. Los borradores pueden tener cero ítems y un cálculo confirmado exige al menos una necesidad válida. Una recepción confirmada exige al menos un ítem con cantidad y ubicación de destino. Quedan pendientes el diseño completo de las relaciones de `BebidaBase`, `PresentacionBase`, `ItemRecepcion` y `ReporteConsumo`, los atributos históricos y las reglas de vinculación.

## Modelo académico y Strategy

Las clases académicas `Organizador` y `EncargadoStock` se conservan como referencias vinculadas a `Usuario`. Los roles operativos se representan mediante `UsuarioLocal`. `BebidaAlcoholica` y `BebidaNoAlcoholica` se conservan como referencias conceptuales de `Bebida`.

`ServicioCalculo` define el contrato conceptual de Strategy. `CalculoClasico` y `CalculoConIA` representan estrategias intercambiables. La estrategia clásica mantiene disponible el cálculo tradicional. La estrategia con IA complementa una versión clásica confirmada. Las sugerencias y su feedback se guardan por separado. El cálculo tradicional sigue disponible si el proveedor falla. El [diseño de recomendaciones](ai-recommendations.md) describe el aislamiento por local, el adaptador a Gemini y la revisión 0005.

El principio de responsabilidad única (SRP) separa cálculo, inventario, compras, integración con Gemini, reportes y exportación. El principio abierto/cerrado (OCP) permite incorporar estrategias de cálculo con cambios acotados a sus puntos de extensión. El modelo académico también identifica `GestorStock`, `GeneradorListaCompra`, `ClienteIA`, `GeneradorReporte` y `ExportadorPDF` como servicios conceptuales. Su representación como servicios es independiente de las entidades persistentes.

## Aislamiento y seguridad

Flask valida identidad, local activo, membresía, rol y pertenencia de cada recurso. Los repositorios restringen las consultas y escrituras operativas al local correspondiente. Las credenciales se mantienen en el backend, fuera de Git y del frontend.

Flask invoca a Gemini exclusivamente para recomendaciones de cantidades y orientación de compras, usando el historial del local autorizado y, opcionalmente, datos meteorológicos. El backend valida la respuesta. Las sugerencias y el feedback quedan vinculados a la versión de cálculo y al local correspondiente. Las operaciones sobre existencias, costos y parámetros globales quedan fuera del alcance de Gemini.

## Transacciones y trazabilidad

Las escrituras de compras, recepciones y movimientos de stock se realizan en transacciones de MySQL. Al confirmar una recepción física, parcial o completa, el registro de la recepción y las entradas de stock correspondientes forman parte de una misma operación transaccional. Se validan las cantidades y ubicaciones, se impiden entradas duplicadas y se protege la consistencia de las existencias. Marcar un ítem como comprado solo registra su situación de compra.

El sistema conserva versiones históricas de los cálculos. [Catálogo, inventario y cálculo de eventos](catalog-inventory-events.md) documenta el esquema, los bloqueos y la selección de la versión vigente en 06 y 07. El [módulo de compras y recepciones](purchasing.md) vincula las listas de evento a una versión concreta y registra las entregas físicas. El registro de consumo real y el vínculo de sugerencias a una versión corresponden a etapas posteriores.
