# Autenticación y locales

## Desarrollo local

1. Desde la raíz, iniciá Flask con `venv\Scripts\python.exe -m backend.app`. La autenticación usa la conexión de BarFlow a `barflow_dev`. Conservá las credenciales en la configuración local del backend.
2. Desde `frontend/`, ejecutá `npm.cmd run dev` y abrí `http://127.0.0.1:5173`. Vite reenvía `/api` a `http://127.0.0.1:5000`. Si Flask usa otro puerto, definí `BARFLOW_API_TARGET` en el proceso que inicia Vite.
3. Creá una cuenta, iniciá sesión, creá un local, elegilo de la lista y cerrá sesión. Al volver a abrir la aplicación, Flask comprueba la sesión vigente.

`AUTH_ORIGIN` es el origen público exacto, sin barra final. En HTTP, la API de autenticación requiere un origen de loopback y una conexión al backend desde loopback. Para HTTPS, Flask debe recibir el esquema HTTPS correcto y `AUTH_CSRF_KEY` debe ser un secreto aleatorio compartido entre procesos, de al menos 32 bytes. En desarrollo local sin clave configurada se usa una clave aleatoria por proceso. Reiniciar Flask en ese modo invalida los CSRF emitidos por el proceso anterior y React obtiene uno nuevo antes de cada escritura.

## Cuenta, sesión y CSRF

El registro quita espacios exteriores del correo y deriva el valor único con Unicode NFC y `casefold()`. Conserva puntos y fragmentos `+`. Valida la sintaxis y limita ambos valores a 254 caracteres según el esquema. La comprobación de formato se realiza sin DNS ni verificación de propiedad. La contraseña admite entre 15 y 128 caracteres, con espacios y Unicode, y se conserva exactamente al verificarla. Se guarda como Argon2id con 19 MiB de memoria, dos iteraciones y una vía de paralelismo. El registro devuelve el mismo HTTP 202 y mensaje para una cuenta nueva y un correo existente. Ambos caminos calculan el hash y un conflicto único revierte solo el punto de guardado del registro. El login usa el mismo mensaje para cuenta inexistente y contraseña incorrecta.

Registro y login aplican ventanas móviles de 60 segundos antes del trabajo de Argon2. Por dirección IP se admiten tres registros y cinco logins por ventana. Cada proceso aplica además topes de 30 registros y 60 logins por ventana entre todas las direcciones. Se responde HTTP 429 con `Retry-After` cuando se alcanza un límite. Flask usa la dirección que le entrega el servidor WSGI. El código no toma la dirección de encabezados reenviados, por lo que un proxy sin configuración de confianza puede compartir el límite entre sus clientes.

Los contadores viven en memoria, se reinician al reiniciar el proceso y no se comparten entre workers o instancias. Para un despliegue con varios procesos, aplicá un límite compartido en el proxy de confianza o en un almacenamiento centralizado.

El login genera 32 bytes aleatorios y persiste el SHA-256 del token en `sesion_usuario`. La cookie tiene `HttpOnly`, `SameSite=Lax` y `Path=/`, con `Secure` y prefijo `__Host-` bajo HTTPS. La sesión vence a los 30 minutos de inactividad o 12 horas desde su creación. El backend comprueba ambos límites y la revocación bajo bloqueo de fila. Solo una solicitud autenticada válida a la API actualiza `ultimo_acceso_en`. Esto incluye la obtención de CSRF autenticado y excluye `/health`, estáticos, `OPTIONS`, solicitudes anónimas y solicitudes rechazadas. `vence_en` conserva su valor original.

Antes de cada POST, React llama a `GET /api/csrf` y envía el token de respuesta en `X-CSRF-Token`. Flask firma el contexto anónimo de una cookie `HttpOnly` mediante HMAC-SHA-256. Con una sesión vigente, el HMAC se vincula al hash de esa sesión y usa un ámbito de firma distinto. El login elimina la cookie anónima, emite una sesión nueva y revoca la anterior si existía. El logout revoca la sesión y elimina ambas cookies. Flask comprueba el origen en las escrituras mediante `Origin` o el origen de `Referer`, y compara la firma en tiempo constante. El navegador envía cookies al mismo origen mediante el proxy y React conserva el token CSRF solo durante la solicitud.

## API

| Método y ruta | Resultado |
| --- | --- |
| `GET /api/csrf` | Token vinculado al contexto anónimo o a la sesión vigente |
| `POST /api/auth/register` | Solicitud recibida. El usuario puede intentar iniciar sesión. |
| `POST /api/auth/login` | Usuario y cookie de sesión |
| `GET /api/auth/session` | Usuario de la sesión vigente |
| `POST /api/auth/logout` | Sesión revocada |
| `GET /api/locals` | Locales y roles del usuario |
| `POST /api/locals` | Local y membresía `dueno` creados en una sola transacción |
| `GET /api/locals/<id>` | Local accesible como `dueno` o `encargado`. Devuelve 404 si la membresía no existe. |
| `POST /api/locals/<id>/invitations` | Emite una invitación como dueño. HTTP 201 con metadatos y `enlace`. |
| `GET /api/locals/<id>/invitations` | Lista los metadatos de las invitaciones del local para su dueño. |
| `POST /api/locals/<id>/invitations/<invitacion_id>/revoke` | Revoca una invitación pendiente del local. Repetir la revocación devuelve el estado revocado. |
| `POST /api/invitations/preview` | Recibe `{"token":"…"}` y devuelve el nombre del local y el vencimiento. Admite un contexto CSRF anónimo. |
| `POST /api/invitations/accept` | Recibe `{"token":"…"}` con sesión autenticada y devuelve HTTP 201 con el local y rol `encargado`. |

## Invitaciones para encargados

El dueño selecciona un local, genera el enlace y lo comparte con la persona invitada. Cada enlace es de un solo uso y vence a las 48 horas. Contiene un token aleatorio de 32 bytes en el fragmento de la URL. Flask guarda exclusivamente su SHA-256 y entrega el enlace solo al emitirlo. El listado muestra los estados pendiente, utilizada, vencida y revocada, junto con las fechas y el identificador de quien aceptó, cuando corresponda.

React quita el fragmento de la entrada actual del historial y guarda el token en memoria mientras la persona ve la invitación, se registra o inicia sesión. Si se recarga la pestaña, hay que volver a abrir el enlace original. La vista previa y la aceptación envían el token en el cuerpo JSON. Los proxies y sistemas de observabilidad deben excluir de sus capturas los cuerpos de esas solicitudes y la respuesta de emisión.

La aceptación comprueba la invitación bajo bloqueo de fila de InnoDB. La membresía y el registro de uso se confirman juntos. La restricción única de usuario y local protege también frente a aceptaciones concurrentes de invitaciones distintas. Una membresía existente devuelve 409 y deja la invitación pendiente. Tokens inválidos, vencidos, revocados o utilizados reciben el mismo 404. Las escrituras y la vista previa usan el control de origen y CSRF de 05.B.

El límite persistente es de cinco emisiones por local en una ventana móvil de 15 minutos, incluidas las invitaciones que hayan sido revocadas o utilizadas. El bloqueo del local coordina el límite entre procesos. El limitador en memoria de cada proceso añade topes de diez emisiones por IP y cien totales en 15 minutos. Vista previa y aceptación aplican, cada una, veinte intentos por IP y doscientos totales por minuto. Los topes por IP usan la dirección entregada por WSGI. HTTP 429 incluye `Retry-After`.

## Pruebas

Ejecutá `venv\Scripts\python.exe -B -m pytest -p no:cacheprovider backend/tests` desde la raíz y `npm.cmd test` desde `frontend/`. La integración requiere `BARFLOW_RUN_MYSQL_INTEGRATION=1` y una credencial de `barflow_app_test` en `BARFLOW_TEST_DB_PASSWORD`. Usa exclusivamente `127.0.0.1:3307/barflow_test`. Antes de escribir verifica el destino, la cuenta efectiva, que la conexión sea transaccional y que las cinco tablas de 05.A.1 sean InnoDB.

El flujo de integración comprueba emisión y aceptación, uso único, vencimiento, revocación y el rechazo sin consumo cuando ya existe la membresía. Fuerza un fallo después de enviar ambas escrituras de la aceptación a MySQL y verifica que el punto de guardado revierta la membresía y el registro de uso. Tras el rollback externo, una segunda conexión comprueba que no queden filas de la ejecución. Ante residuos o un rollback que no se puede verificar, Pytest detiene la ejecución.

La concurrencia de dos aceptaciones se verifica con una prueba simulada. El flujo MySQL mantiene la invitación y las sesiones de prueba dentro de la misma transacción externa durante el caso, por lo que otra conexión no las puede usar para una segunda aceptación autenticada.

Desde PowerShell, podés ingresar la credencial sin mostrarla y ejecutar solo la integración. Usá una sesión local sin transcripción y sin valores preexistentes en esas dos variables.

```powershell
$secret = Read-Host 'Contraseña de barflow_app_test' -AsSecureString
try {
    $credential = [pscredential]::new('barflow_app_test', $secret)
    $env:BARFLOW_TEST_DB_PASSWORD = $credential.GetNetworkCredential().Password
    $env:BARFLOW_RUN_MYSQL_INTEGRATION = '1'
    & .\venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -rs backend/tests/test_auth_mysql.py
} finally {
    Remove-Item Env:BARFLOW_TEST_DB_PASSWORD, Env:BARFLOW_RUN_MYSQL_INTEGRATION -ErrorAction SilentlyContinue
    if ($null -ne $secret) { $secret.Dispose() }
    Remove-Variable credential, secret -ErrorAction SilentlyContinue
}
```
