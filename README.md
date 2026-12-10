# BarFlow

BarFlow busca centralizar la planificación de bebidas para eventos, la gestión de inventario por local y el seguimiento de compras y recepciones. El cálculo tradicional estará disponible para estimar cantidades. Gemini se usará exclusivamente para recomendaciones.

## Tecnologías seleccionadas

| Área | Tecnología |
| --- | --- |
| Backend | Python 3.14.5 y Flask |
| Frontend | React y Vite |
| Persistencia | MySQL Server 9.7.0 en `127.0.0.1:3307` |
| Pruebas futuras | Pytest y Vitest |
| Entorno de desarrollo | Windows 11 y PowerShell |
| Control de versiones | Git, rama `main` |

## Arquitectura

La aplicación seguirá una arquitectura MVC con servicios y repositorios. React será la vista. Los controladores Flask recibirán las solicitudes y delegarán en los servicios, que aplicarán las reglas de negocio con los modelos del dominio. Los repositorios concentrarán el acceso a MySQL.

## Estructura inicial

```text
barflow/
├── venv/                       Entorno virtual local existente, ignorado por Git
├── backend/
├── frontend/
├── database/
├── docs/
│   ├── development-rules.md
│   ├── requirements.md
│   └── architecture.md
├── .gitignore
└── README.md
```

Git registra archivos. Las carpetas vacías `backend/`, `frontend/` y `database/` se mantendrán en el directorio local y aparecerán en el historial cuando contengan archivos versionados.

## Estado del desarrollo

BarFlow está en la etapa 02, dedicada a la inicialización local de Git y a la documentación base. **Todavía no existe una aplicación funcional.**

## Seguridad

El backend validará los permisos y la pertenencia al local correspondiente en cada operación. Las invitaciones serán individuales y de un solo uso. Los secretos quedarán fuera del repositorio y la integración con Gemini se realizará exclusivamente desde el backend.
