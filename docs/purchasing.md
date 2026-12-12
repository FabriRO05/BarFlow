# Compras y recepciones

La revisión aditiva `0004_purchasing` depende de `0003_events_calculation`. Se aplicó y verificó en `barflow_test` y `barflow_dev`. Ambas bases tienen 20 tablas InnoDB. Aplicar esta migración en otros entornos requiere verificaciones y autorización independientes. Crea `lista_compra`, `item_lista_compra`, `recepcion_compra` e `item_recepcion` en InnoDB, y agrega la clave única `(local_id, id)` a `movimiento_stock`. Las referencias compuestas impiden cruzar locales o incorporar líneas de otra lista a una recepción. Las referencias históricas restringen el borrado.

| Entidad | Relación principal |
|---|---|
| `ListaCompra` | Pertenece a un local. Una lista de evento referencia exactamente un `CalculoEvento`. Una lista general carece de cálculo. |
| `ItemListaCompra` | Pertenece a la lista y referencia una presentación del mismo local. Hay una línea por presentación. |
| `RecepcionCompra` | Pertenece a la lista y registra el usuario y la fecha de la confirmación. |
| `ItemRecepcion` | Une un ítem de la lista, una recepción y una ubicación con su `MovimientoStock`. El movimiento se vincula una sola vez. |

## Generación y costos

Una lista de evento conserva el identificador de una versión concreta del cálculo. Por presentación, toma la cantidad ajustada, incluido cero, o la estimada si el ajuste está ausente. El faltante es el objetivo menos el stock agregado del local, con piso de cero. Reposición calcula el faltante en cada ubicación por separado, conserva el detalle de mínimos y existencias, y agrupa por presentación. El Dueño puede agregar presentaciones manuales a borradores de reposición.

Los borradores conservan la sugerencia original, el stock observado, los datos de la presentación y el costo estimado vigente al generar cada línea. El Dueño puede editar la cantidad planificada con el número de revisión de la lista. Activar congela el plan. El volumen de una presentación vinculada a compras se protege mediante el control de uso operativo del catálogo.

La moneda es ARS. Los importes se conservan con dos decimales y se exponen como texto. Un costo ausente es distinto de cero. El total estimado conocido excluye líneas sin precio, que se indican por separado. El Dueño puede registrar un costo real opcional al marcar comprado. Los campos económicos se omiten de todas las respuestas del Encargado.

## Estados y recepción

- **Borrador.** El Dueño puede editar y activar con al menos una cantidad positiva.
- **Activa.** El Dueño marca cada ítem como comprado y puede registrar su costo real. Esta operación registra actor y fecha, y mantiene el saldo de inventario.
- **Cerrada.** Se alcanza automáticamente al recibir todas las cantidades positivas.
- **Cancelada.** El Dueño puede cancelar un borrador o una lista activa sin compras ni recepciones.

El Dueño y el Encargado pueden recibir ítems adquiridos, por cantidades parciales y en varias ubicaciones. La suma por ítem debe caber en el saldo pendiente. Cada línea queda vinculada a una entrada única de stock con su cantidad, destino, actor y saldos. Una confirmación crea la recepción y sus movimientos en una sola transacción. Las recepciones confirmadas permanecen en el historial.

Las escrituras toman primero el bloqueo del local, luego el de la lista y finalmente el de las existencias en orden de presentación y ubicación. Las lecturas de estado y saldo para escribir son actuales aunque la validación de sesión haya iniciado la transacción. Una falla revierte el lote entero. El inventario manual conserva su API y no liquida pendientes de compra.

## API y descargas

Todas las rutas parten de `/api/locals/<local_id>/purchase-lists`. Las escrituras usan CSRF y se valida la membresía en cada solicitud.

| Operación | Ruta relativa | Rol |
|---|---|---|
| Listar y consultar | `GET /`, `GET /<id>` | Ambos. El Encargado ve listas con compras habilitadas para recepción, incluido el historial de las cerradas. |
| Generar | `POST /` | Dueño |
| Editar y cambiar estado | `PATCH /<id>`, `POST /<id>/activate`, `POST /<id>/cancel` | Dueño |
| Marcar comprado | `POST /<id>/items/<item_id>/purchase` | Dueño |
| Consultar y confirmar recepciones | `GET /<id>/receipts`, `POST /<id>/receipts` | Ambos |
| Exportar | `GET /<id>/export?format=csv` o `GET /<id>/export?format=pdf` | Dueño |

La generación de evento recibe `tipo: "evento"`, `evento_id` y `version`. La reposición recibe `tipo: "reposicion"`. El título es opcional al crear. `PATCH` recibe `revision` y puede incluir `titulo` e `items` con `presentacion_id` y `cantidad_planificada`. La activación recibe la `revision` esperada. La recepción recibe `items` con `item_lista_id`, `ubicacion_id` y `cantidad`.

La generación y la recepción requieren `Idempotency-Key`. La misma clave y contenido normalizado devuelven el recurso original con HTTP 200. Una creación nueva devuelve 201. La misma clave con otro contenido devuelve 409. El alcance de la clave es el local para listas y el par local/lista para recepciones. React conserva la clave mientras permite reintentar una solicitud desde el mismo formulario.

CSV incluye las cantidades y los costos guardados, declara los precios faltantes y protege las celdas de texto contra fórmulas. Se descarga como UTF-8. PDF incluye la identificación del local y de la lista, estado, fecha de generación UTC, evento y versión del cálculo cuando corresponden, cantidades planificadas, compradas, recibidas y pendientes, y costos estimados históricos en ARS. «Sin precio» identifica un valor desconocido y el total incluye solo los importes conocidos. El costo real opcional sigue disponible en CSV.

El PDF usa páginas A4 con encabezado de tabla repetido, pie numerado y fuentes estándar de PDF para caracteres españoles. El texto se ajusta a las columnas. Los caracteres de otros alfabetos que queden fuera de esas fuentes pueden requerir otra tipografía. El PDF se genera en memoria.

Ambos formatos se sirven con `Content-Disposition: attachment` y `Cache-Control: no-store`. Flask valida el rol de Dueño y el local de la lista antes de generar la descarga. El Encargado recibe 403.

Para generar PDF, instalar las dependencias de `backend/requirements.txt` en el entorno virtual de BarFlow. El archivo fija `reportlab==5.1.3`, que instala Pillow y charset-normalizer como dependencias obligatorias.

## Pruebas y alcance

Desde la raíz del repositorio, ejecutar el conjunto aislado con:

```powershell
python -B -m pytest backend/tests --ignore=backend/tests/test_auth_mysql.py --ignore=backend/tests/test_operations_mysql.py --ignore=backend/tests/test_purchasing_mysql.py -p no:cacheprovider
```

Desde `frontend`, ejecutar `npm.cmd run test` y `npm.cmd run build`. La comprobación de migración compara las operaciones declaradas con los modelos utilizando el dialecto MySQL, sin conexión. Las pruebas aisladas de exportación verifican la estructura binaria del PDF, el formato A4, la paginación, el texto en español, la distinción entre cero y precio desconocido, y la conservación del costo histórico. También verifican cabeceras de descarga, permisos, aislamiento entre locales y regresión de CSV. Vitest verifica la descarga desde Compras y que el Encargado no vea la opción.

Las pruebas en `backend/tests/test_purchasing_mysql.py` requieren autorización independiente, 0004 aplicada en `barflow_test` y la activación de integración existente. Usan conexiones independientes, filas de prueba identificadas y limpieza en orden de dependencias. Cubren carreras por el saldo pendiente, reintento concurrente y rollback cuando falla el segundo movimiento.

Las listas son estimaciones y pueden solaparse. Las reservas, devoluciones, correcciones de recepción y cierres con faltantes quedan fuera de esta etapa.
