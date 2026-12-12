# Recomendaciones inteligentes de cantidades

La Etapa 09 añade recomendaciones para una versión confirmada del cálculo tradicional. Flask usa los parámetros históricos de `CalculoEvento` y las presentaciones de `NecesidadBebida`. El cálculo clásico permanece disponible con el mismo resultado. Las decisiones de IA quedan en el historial de sugerencias y feedback.

## Arquitectura y persistencia

- `ai_recommendations` admite intentos, construye el contexto, compara el resultado con la base y registra el feedback.
- `ai_contract` define el JSON del proveedor y valida de forma independiente sus campos y cantidades.
- `GeminiClient` encapsula Interactions v1 y carga el SDK al necesitarlo. Flask permite sustituir el adaptador por un simulador en las pruebas.
- `0005_ai_recommendations` es aditiva y depende de `0004_purchasing`. Crea `sugerencia_ia`, `item_sugerencia_ia` y `feedback_ia` en InnoDB. Las FK compuestas vinculan cada sugerencia con el cálculo de su local y cada ítem con la necesidad de ese cálculo. La presentación clásica se obtiene de esa necesidad. El feedback se agrega a la sugerencia y conserva sus decisiones anteriores.

El proveedor recibe adultos, duración, consumo previsto, tipo normalizado, categorías permitidas, volúmenes y cantidad efectiva por presentación. Las referencias de bebida y presentación se generan para cada intento. Esta etapa informa ausencia de historial de consumo. Los datos de compras, recepciones, existencias, costos, nombres y marcas quedan fuera del contexto enviado.

## Configuración futura

La instalación del SDK oficial `google-genai==3.9.0` y la aplicación de la migración requieren autorización independiente. Usar Python 3.14.5 y comprobar primero las dependencias en el entorno virtual. El adaptador usa Interactions `v1`, `store=false`, una solicitud de texto, sin herramientas, streaming, continuación automática ni ejecuciones de fondo.

| Variable | Uso |
|---|---|
| `GEMINI_API_KEY` | Clave del proceso del backend. Cargarla mediante el entorno de ejecución y restringirla a Gemini. |
| `GEMINI_MODEL` | Modelo configurable. El predeterminado es `gemini-3.5-flash-lite`. |

El timeout inicial es de ocho segundos y el SDK hace un solo intento. El límite de salida es de 6.144 tokens, además de un límite de 48 KiB para el JSON aceptado. El diseño reserva 20 segundos para finalizar un intento. El proveedor de pruebas se simula y la conectividad real, elegibilidad de la cuenta, costo efectivo y timeout observado quedan por verificar.

## Contrato, permisos y fallback

Las rutas parten de `/api/locals/<local_id>/events/<event_id>/calculations/<version>/ai-suggestions`. Flask valida sesión, rol de Dueño y pertenencia al local. Las escrituras requieren CSRF. El Encargado mantiene acceso al cálculo tradicional según el permiso existente.

| Método | Ruta relativa | Contrato |
|---|---|---|
| POST | Raíz | JSON vacío y cabecera `Idempotency-Key`. Devuelve `sugerencia`. Una creación nueva responde 201. Una repetición devuelve 202 si sigue pendiente, o 200 cuando terminó. |
| GET | Raíz | Historial con `limite` de 1 a 50, 20 por defecto. `antes` acepta el cursor `siguiente` devuelto por la página anterior. |
| GET | `/<id>` | Detalle con base original, origen, recomendaciones, advertencias y feedback. |
| POST | `/<id>/feedback` | `accion` de `aceptar`, `rechazar` o `ajustar`. Esta última pide `ajustes` con `bebida_id` y `cantidad_envases`. Solo las sugerencias de Gemini admiten feedback. |

Gemini debe devolver `calculo_version`, `recomendaciones` y `advertencias`. Cada recomendación contiene `bebida_ref`, `presentacion_ref`, `cantidad_envases` y `justificacion`. Flask exige exactamente una presentación válida por cada bebida de la versión, hasta 60. Rechaza claves duplicadas, tipos o campos incorrectos, texto demasiado largo y cantidades inválidas. La base es la cantidad ajustada si existe, incluido cero, o la estimada en los demás casos. El máximo es la base más el techo de su mitad, con el tope operativo de inventario. Para una base de cero el máximo también es cero. Una línea inválida descarta la salida completa.

Se admite una generación activa por local y hasta tres solicitudes nuevas por usuario y local en diez minutos. Un bloqueo del local protege la reserva. La transacción se cierra antes de llamar al proveedor. Al finalizar se comprueba de nuevo la autorización y el vencimiento. Una clave repetida con la misma huella devuelve el intento original. Una clave reutilizada para otro cálculo o una solicitud nueva mientras el local genera otra devuelve 409. La cuota propia responde 429. En consultas, un pendiente vencido se proyecta como fallback. Se registra la transición al volver a admitir una solicitud o al intentar finalizar el pendiente.

Un resultado válido usa `origen: "gemini"`. Si falta configuración, el SDK o el modelo, o si falla la red, la cuota, el tiempo o la validación, se registra `origen: "clasico"` con el motivo normalizado y recomendaciones vacías. La vista conserva la versión clásica. Aceptar, rechazar o ajustar solo registra una decisión. Inventario, costos, compras, recepciones y cálculos previos conservan sus datos.

## Pruebas aisladas y pendientes

Desde la raíz del repositorio:

```powershell
.\venv\Scripts\python.exe -B -m pytest backend/tests --ignore=backend/tests/test_auth_mysql.py --ignore=backend/tests/test_operations_mysql.py --ignore=backend/tests/test_purchasing_mysql.py -p no:cacheprovider
```

Desde `frontend`, ejecutar `npm.cmd run test` y `npm.cmd run build`. Las pruebas aíslan el adaptador de Gemini, verifican el contrato, cuotas, caducidad, permisos e historial, y comparan estáticamente los modelos con la migración. Vitest comprueba el panel, el feedback, el fallback y el cambio de versión.

Quedan pendientes, bajo autorización separada, la prueba del SDK instalado y una llamada con datos sintéticos, la aplicación de 0005 y la verificación real de concurrencia en MySQL. Cuando se incorpore `ConsumoReal`, la fuente futura deberá aportar solo agregados del local activo.
