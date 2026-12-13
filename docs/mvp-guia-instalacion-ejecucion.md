# BarFlow — Guía de instalación y ejecución del MVP

**Estado:** guía de cierre del MVP local
**Rama de referencia:** `release/mvp`
**Commit de referencia:** `ba48374d30026081edc3264817d4bf9d05d4d8c7`
**Revisión de esquema:** `0005_ai_recommendations`
**Fecha de registro:** 13 de diciembre de 2026

## 1. Alcance

Esta guía documenta el entorno local efectivamente utilizado para validar el MVP de BarFlow. No describe una instalación de producción ni autoriza modificar bases existentes.

Componentes: backend Python/Flask, ORM SQLAlchemy con PyMySQL, MySQL, migraciones Alembic, frontend React con Vite.

## 2. Entorno validado

| Componente | Versión/configuración observada |
| --- | --- |
| Sistema operativo | Windows 11 |
| Python | 3.14.5 |
| MySQL | Server 9.7, TCP `127.0.0.1:3307` |
| Base aislada del MVP | `barflow_mvp` |
| Usuario de aplicación | `barflow_mvp_app`@`127.0.0.1` |
| React | 19.3.1 (según `frontend/package.json`) |
| Vite | 8.4.2 (según `frontend/package.json`) |
| Rama | `release/mvp` |

El repositorio validado se encuentra en `C:\Programacion\barflow`; las rutas pueden ser distintas en otros equipos. Este documento no sustituye el archivo de dependencias del backend ni el lockfile del frontend.

## 3. Aislamiento de bases de datos

- `barflow_dev`: base de desarrollo preexistente, **no modificar durante la validación MVP**.
- `barflow_test`: base preexistente de pruebas, **no modificar durante la validación MVP**.
- `barflow_mvp`: base independiente destinada a pruebas manuales del MVP.

La cuenta `barflow_mvp_app` recibe privilegios solamente sobre `barflow_mvp.*` (lectura/escritura y DDL necesario para las migraciones). La contraseña no debe quedar registrada en Git ni en esta guía.

## 4. Configuración local

El backend carga `backend/.env` mediante `load_settings()`. En el entorno observado, las variables del proceso pueden prevalecer sobre los valores del archivo; comprobarlas antes de ejecutar migraciones.

Valores esperados de conexión (ejemplo **sin contraseña real**):

```dotenv
DB_HOST=127.0.0.1
DB_PORT=3307
DB_NAME=barflow_mvp
DB_USER=barflow_mvp_app
DB_PASSWORD=REEMPLAZAR_LOCALMENTE_CON_LA_CLAVE_REAL
```

**Nunca ejecutar el ejemplo con el texto de reemplazo como contraseña real.** Conservar las demás variables existentes en el `.env` local, incluidas las relacionadas con autenticación. No publicar el contenido del archivo. El origen de autenticación utilizado en la configuración del proyecto es `http://127.0.0.1:5173`; verificarlo si se modifica la dirección del frontend.

La integración externa de Gemini es experimental y **no es un requisito para completar las pruebas funcionales del MVP**.

## 5. Verificación de destino antes de migrar

Desde PowerShell, en `C:\Programacion\barflow`, y con el entorno virtual existente:

```powershell
@'
from sqlalchemy import create_engine, inspect, text
from backend.app.config import load_settings

url = load_settings().database_url
assert (url.host, url.port, url.database, url.username) == (
    '127.0.0.1', 3307, 'barflow_mvp', 'barflow_mvp_app'
)
engine = create_engine(url, connect_args={'connect_timeout': 5})
try:
    with engine.connect() as conn:
        row = conn.execute(text(
            'SELECT DATABASE() AS db, CURRENT_USER() AS user_name, @@port AS port'
        )).mappings().one()
        assert row['db'] == 'barflow_mvp'
        assert row['user_name'] == 'barflow_mvp_app@127.0.0.1'
        assert row['port'] == 3307
        print('Destino:', row['db'], '| Usuario:', row['user_name'])
        print('Tablas:', len(inspect(conn).get_table_names()))
finally:
    engine.dispose()
'@ | .\venv\Scripts\python.exe -B -
```

La consulta es de lectura. Si la identidad de conexión no coincide, **detenerse**. En un esquema nuevo, verificar además que no existan tablas previas antes de aplicar migraciones; en un esquema ya migrado **no** debe esperarse que esté vacío.

## 6. Migraciones del MVP

El esquema del MVP comprende las siguientes revisiones:

| Revisión | Archivo |
| --- | --- |
| 0001 | `0001_auth_initial.py` |
| 0002 | `0002_catalog_inventory.py` |
| 0003 | `0003_events_calculation.py` |
| 0004 | `0004_purchasing.py` |
| 0005 | `0005_ai_recommendations.py` |

**Solamente durante la preparación inicial de una base nueva y vacía, con destino confirmado y autorización expresa**, ejecutar desde la raíz del repositorio:

```powershell
.\venv\Scripts\python.exe -B -m alembic -c backend/alembic.ini upgrade 0005_ai_recommendations
```

No utilizar `upgrade head` sin revisar previamente la rama y las revisiones disponibles. Las operaciones DDL de MySQL pueden tener confirmaciones implícitas; si falla una migración, no repetir ni borrar tablas sin inspeccionar el estado.

En la validación realizada, el esquema terminó con **23 tablas** y la revisión de `alembic_version` igual a `0005_ai_recommendations`.

## 7. Iniciar los servicios

En **terminal PowerShell 1**, desde la raíz del proyecto:

```powershell
.\venv\Scripts\python.exe -B -m backend.app
```

La aplicación Flask toma el puerto de su configuración (`FLASK_PORT`). En el entorno usado se trabajó con el puerto 5000 como referencia; comprobar el puerto real informado por Flask. La ruta `/health` permite comprobar el estado del backend y su conexión a MySQL.

En **terminal PowerShell 2**:

```powershell
cd C:\Programacion\barflow\frontend
npm.cmd run dev
```

Abrir `http://127.0.0.1:5173/`, siempre que Vite haya anunciado ese puerto y esté disponible en esa dirección. Mantener ambas terminales abiertas durante las pruebas.

## 8. Verificación funcional sugerida

1. Acceder al formulario de registro/inicio de sesión y comprobar una cuenta de prueba.
2. Abrir el panel principal y navegar por los módulos disponibles.
3. Crear/editar elementos del catálogo y verificar persistencia tras recargar.
4. Probar locales, inventario, eventos, cálculos, compras, recepciones y permisos de acuerdo con los roles disponibles.
5. Cerrar sesión, volver a ingresar y confirmar que los datos de prueba persisten.
6. Revisar la interfaz en anchos de pantalla móvil y escritorio.

Estas acciones escriben datos de prueba en `barflow_mvp`; utilizar exclusivamente esa base y cuentas de prueba.

## 9. Comprobaciones finales y límites

```powershell
git status --short
git branch --show-current
git rev-parse --short HEAD
```

La validación de referencia se realizó en `release/mvp`, commit `ba48374`. Los resultados manuales y automatizados se consignan en `mvp-informe-validacion.md`.

No se considera validada la integración remota real con Gemini. La rama de trabajo avanzada `feature/real-consumption` queda fuera del alcance de esta versión del MVP.
