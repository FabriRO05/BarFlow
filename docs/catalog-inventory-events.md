# Catálogo, inventario y cálculo de eventos

## Catálogo y existencias

El dueño usa **Copiar catálogo base** para inicializar el catálogo de cada local, incluso si fue creado antes de 06. La operación explícita agrega las plantillas faltantes y genera copias locales de bebidas y presentaciones. Repetirla conserva las ediciones del local. La semilla contiene cuatro ejemplos genéricos y deja pendientes los costos, el grado alcohólico y el volumen de servicio. Las migraciones agregan el esquema.

El dueño puede editar el catálogo y los costos. El encargado puede consultar bebidas y presentaciones. Flask omite el campo de costo en sus respuestas. Los costos y los porcentajes usan decimales de dos posiciones. La API serializa los costos como texto para preservar precisión.

El stock se mide en envases enteros por local, presentación y ubicación. Una combinación empieza en cero y se registra al configurar el mínimo o confirmar un movimiento. Una existencia estrictamente menor que su mínimo genera una alerta. Dueño y encargado administran ubicaciones y mínimos, consultan existencias e historial y registran movimientos de su local. Las entradas y salidas reciben una cantidad positiva. Los ajustes reciben la diferencia con signo. El movimiento registra tipo, diferencia, saldo anterior y resultante, fecha UTC, motivo, usuario e ítem de stock. El ítem identifica el local, la presentación y la ubicación.

Flask verifica membresía y pertenencia antes de operar. En InnoDB, el bloqueo del local serializa la creación y modificación de combinaciones de stock de un mismo local. La operación bloquea el ítem existente, comprueba el saldo y confirma el movimiento junto con la existencia. Las claves foráneas compuestas impiden vincular recursos de locales distintos.

## Eventos y cálculo clásico

Los eventos nuevos quedan en borrador. El dueño puede editar eventos en borrador o calculados, confirmar cálculos y ajustar la versión vigente. El encargado puede consultar eventos y resultados de su local. La fecha se recibe con zona horaria y se guarda como UTC. La duración se expresa en minutos.

`ServicioCalculo` define la estrategia y `CalculoClasico` implementa la fórmula. Las modalidades conservadora, normal y generosa usan 3, 4 y 5 unidades base por adulto. El factor de duración es `min(1.5, max(0.5, minutos / 240))`. El producto de adultos, unidades base y factor se redondea al entero más próximo, con mitades hacia arriba. El tipo de evento queda registrado como metadato.

La distribución debe sumar exactamente 100,00 %, con hasta dos decimales. Se toma el piso de las cuotas y se asignan las unidades restantes en orden descendente de resto fraccionario. En un empate tiene prioridad el menor identificador de bebida. Cada bebida admite una presentación por cálculo.

Los cálculos nuevos usan el volumen de servicio configurado en el catálogo para cada bebida, incluido el vino y la cerveza. El modo trago y su referencia de 45 ml quedan deshabilitados para nuevas confirmaciones. La cantidad de envases es el techo de dividir el volumen necesario por el volumen del envase. El stock actual de la presentación se suma entre las ubicaciones del local. El faltante es informativo y usa la cantidad ajustada cuando existe.

Cada confirmación crea una versión inmutable con los parámetros del evento, las cantidades calculadas y una copia de los datos relevantes de las presentaciones. Guardar ajustes crea otra versión con las estimaciones originales y las cantidades ajustadas. Dejar el ajuste en blanco restablece la estimación de esa línea. La versión de mayor número es la vigente. Editar el evento conserva la versión vigente hasta confirmar otro cálculo. El bloqueo del evento serializa la creación de versiones. La consulta histórica muestra el stock actual junto a las cantidades y presentaciones guardadas.

## API

Todas las rutas parten de `/api/locals/<local_id>`. Las escrituras usan CSRF y los controles de sesión y origen de 05.B.

| Método | Ruta | Acceso |
| --- | --- | --- |
| GET | `/catalog` | Miembros. Costos para el dueño |
| POST | `/catalog/import` | Dueño |
| POST | `/beverages`, `/presentations` | Dueño |
| PUT | `/beverages/<id>`, `/presentations/<id>` | Dueño |
| GET, POST | `/locations` | Miembros |
| PUT | `/locations/<id>` | Miembros |
| GET | `/stock` | Miembros |
| PUT | `/stock/minimum` | Miembros |
| GET, POST | `/movements` | Miembros |
| GET, POST | `/events` | Lectura para miembros. Creación para el dueño |
| GET, PUT | `/events/<id>` | Lectura para miembros. Edición para el dueño |
| GET, POST | `/events/<id>/calculations` | Lectura para miembros. Confirmación para el dueño |
| GET | `/events/<id>/calculations/<version>` | Miembros |
| POST | `/events/<id>/calculations/<version>/adjustments` | Dueño |

## Migraciones y comprobación

El orden es `0001_auth_initial`, `0002_catalog_inventory` y `0003_events_calculation`. Las dos nuevas revisiones son aditivas y requieren autorización independiente para aplicarse. Las comprobaciones estáticas de Pytest reúnen las operaciones de Alembic y comparan tablas, tipos, restricciones e índices con los modelos MySQL sin conectar a una base.

La prueba de salidas simultáneas simula el bloqueo para comprobar que dos salidas no puedan superar el saldo. La prueba real de catálogo, inventario y eventos queda pendiente hasta que `barflow_test` tenga las dos revisiones nuevas. Exige la activación y la credencial de integración de 05 y comprueba InnoDB antes de escribir. La prueba usa puntos de guardado y un rollback externo, y comprueba desde otra conexión que se hayan revertido los registros temporales.
