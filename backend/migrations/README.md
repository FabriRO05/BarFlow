# Persistencia inicial de usuarios y locales

La revisión `0001_auth_initial` define las cinco tablas de 05.A.1. Alembic reutiliza `Base.metadata` y la configuración del backend. La configuración de conexión usa `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` y `DB_PASSWORD`, con precedencia del entorno sobre el archivo local de configuración excluido de Git. Los archivos de Alembic no contienen una URL con credenciales.

La validación de 05.A.1 inspecciona las operaciones de la revisión y compila DDL para el dialecto MySQL en memoria. El bloque excluye `alembic upgrade` y `alembic downgrade`, también con `--sql`, y cualquier DDL contra un servidor real. La revisión inicial carece de operaciones de reversión destructivas. La comprobación física queda pendiente de autorización para `barflow_test`.

## Políticas para la implementación futura

- **Correo.** Eliminar espacios exteriores, aplicar Unicode NFC y luego `casefold()` para obtener `email_normalizado`. Conservar puntos y fragmentos `+`, sin reglas específicas de proveedores. Validar el formato y la longitud de los valores que se van a persistir. Guardar solamente el hash de la contraseña en `password_hash`.
- **Fechas.** Todos los `DATETIME(6)` representan UTC. Usar objetos `datetime` conscientes de zona horaria en Python. Antes de persistir, convertir con `astimezone(UTC)` y quitar `tzinfo` del valor ya convertido. Al leer el `datetime` sin zona, restaurar su interpretación UTC con `replace(tzinfo=UTC)`. Estas conversiones evitan depender de la hora local del sistema.
- **Invitaciones.** Vencen a las 48 horas desde `creado_en`. Generar tokens con al menos 256 bits de entropía, mostrar el original una sola vez y persistir solamente el hash. Registrar la revocación y consumir cada invitación una sola vez mediante una operación atómica. Persistir y aplicar un máximo de cinco intentos de aceptación en 15 minutos, con protección adicional por origen. El mecanismo de persistencia de intentos queda pendiente de diseño autorizado.
- **Sesiones.** MySQL conserva el hash. El token original se transmite mediante una cookie protegida `HttpOnly`. Aplicar protección CSRF y permitir revocación en el servidor. Una sesión vence tras 30 minutos de inactividad desde `ultimo_acceso_en` o al alcanzar `vence_en`, fijado a las 12 horas desde `creado_en`. Actualizar `ultimo_acceso_en` no extiende `vence_en`.
