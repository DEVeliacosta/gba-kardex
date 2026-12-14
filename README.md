# GBA Kardex — Almacén Central

Módulo web de control de inventario desarrollado como parte de la prueba técnica para la posición de Desarrollador de Sistemas en GBA Alimentos.

**Autor:** Elías Cabrera Acosta

## Demostración pública

El sistema cuenta con un entorno de demostración desplegado en un servidor VPS de Hostinger.

**URL:** https://srv2273453.hstgr.cloud
USER:evaluador
PASSWORD:GbaDemo2026.

El acceso está protegido mediante una autenticación adicional en Nginx. Las credenciales serán proporcionadas de manera privada a los evaluadores.

Una vez autorizado el acceso, será posible utilizar los tres perfiles de usuario del sistema: Operador, Supervisor y Gerencia.

## Organización del repositorio

El repositorio se encuentra organizado en dos ramas:

| Rama | Propósito |
|---|---|
| `main` | Código principal, instalación local, pruebas automatizadas y documentación técnica. |
| `deploy/hostinger` | Configuración adicional necesaria para el despliegue público de la aplicación. |

La rama `main` es la recomendada para descargar, revisar y ejecutar el proyecto en un entorno local.

La rama `deploy/hostinger` incorpora la configuración específica del servidor, manteniendo las funcionalidades y reglas de negocio del sistema.

## Infraestructura del despliegue

- Hostinger VPS KVM 1.
- Ubuntu 26.04 LTS.
- Docker y Docker Compose.
- Django y Gunicorn.
- PostgreSQL 16.
- WhiteNoise para archivos estáticos.
- Nginx como proxy inverso.
- Certificado HTTPS mediante Let's Encrypt.
- Firewall UFW.

### Seguridad del entorno público

- Variables de entorno independientes.
- Modo DEBUG desactivado.
- Comunicación cifrada mediante HTTPS.
- Autenticación adicional mediante Nginx.
- PostgreSQL sin exposición directa a Internet.
- Puerto de Gunicorn limitado a localhost.
- Credenciales sensibles excluidas del repositorio y de las imágenes Docker.
- Renovación automática del certificado HTTPS.

La configuración específica del despliegue se encuentra en los archivos `config/settings_production.py` y `docker-compose.production.yml` de la rama `deploy/hostinger`.

El servidor está destinado exclusivamente a la evaluación técnica y utiliza datos de demostración. No representa una implementación productiva definitiva.

## Descripción

GBA Kardex permite registrar, consultar y controlar los movimientos de productos por tarima y almacén, manteniendo las existencias actualizadas y un historial de operaciones trazable.

El sistema representa los cuatro almacenes definidos en el ejercicio:

- Fresa fresca.
- Semi PT.
- Congelado interno.
- Congelado externo.

## Funcionalidades

- Administración de catálogos de productos y almacenes.
- Consulta y registro de tarimas.
- Autenticación y control de acceso mediante roles.
- Captura responsiva de movimientos de inventario.
- Registro de entradas y salidas de producción.
- Registro de entradas de maquila IQF.
- Registro de pasos por detector de metales.
- Traspasos entre almacenes.
- Órdenes de compra de clientes y seguimiento del surtido.
- Ajustes de inventario autorizados.
- Kardex por producto y tarima.
- Reporte de existencias por almacén y producto.
- Exportación de existencias a Excel.

## Tecnologías utilizadas

| Tecnología | Responsabilidad |
|---|---|
| Python | Lenguaje principal de programación |
| Django 5.2 | Framework web, ORM, autenticación y validaciones |
| PostgreSQL 16 | Base de datos relacional |
| Docker | Contenedores y entorno reproducible |
| Docker Compose | Administración de servicios |
| Bootstrap 5 | Diseño responsivo |
| JavaScript | Comportamiento dinámico de formularios |
| openpyxl | Generación de archivos Excel |
| Git y GitHub | Control de versiones |

### Justificación tecnológica

Django fue seleccionado por sus herramientas integradas de autenticación, formularios, ORM, migraciones y pruebas automatizadas, así como por la experiencia previa del desarrollador con Python.

PostgreSQL permite utilizar restricciones de integridad, transacciones y bloqueos de registros para proteger las existencias ante operaciones concurrentes.

Docker facilita la instalación del sistema en diferentes equipos, evitando configuraciones manuales de Python, PostgreSQL y sus dependencias.

Bootstrap y JavaScript permiten construir una interfaz responsiva sin incorporar la complejidad de un framework frontend adicional.

## Instalación

### Requisitos previos

- Git.
- Docker.
- Docker Compose.
- Acceso al repositorio.

No es necesario instalar Python ni PostgreSQL directamente en el equipo.

### 1. Clonar el repositorio

```bash
git clone https://github.com/DEVeliacosta/gba-kardex.git
cd gba-kardex
```

### 2. Configurar las variables de entorno

```bash
cp .env.example .env
```

Revisar los valores del archivo `.env` y completar las variables necesarias para la instalación local.

El archivo `.env` está excluido del control de versiones.

### 3. Construir e iniciar los contenedores

```bash
docker compose up -d --build
```

Verificar el estado de los servicios:

```bash
docker compose ps
```

### 4. Aplicar las migraciones

```bash
docker compose exec web python manage.py migrate
```

Las migraciones incluyen la creación de tablas, restricciones de integridad y un trigger de PostgreSQL para proteger el historial de movimientos.

### 5. Cargar los datos de demostración

```bash
docker compose exec web python manage.py seed_demo
```

Este comando configura los roles, crea los usuarios de prueba y carga los catálogos, tarimas, órdenes y movimientos del ejercicio.

La carga utiliza identificadores de idempotencia para evitar la duplicación de los movimientos de demostración.

### 6. Acceder al sistema

Abrir en el navegador:

http://localhost:8000

## Usuarios de demostración

| Usuario | Contraseña | Rol |
|---|---|---|
| operador | GbaDemo2026! | Operador |
| supervisor | GbaDemo2026! | Supervisor |
| gerencia | GbaDemo2026! | Gerencia |

Las credenciales anteriores están destinadas exclusivamente al entorno local de demostración y no deben utilizarse en producción.

## Roles y permisos

| Funcionalidad | Operador | Supervisor | Gerencia |
|---|---|---|---|
| Capturar movimientos | Sí | Sí | No |
| Registrar ajustes | No | Sí | No |
| Administrar catálogos | No | Sí | No |
| Crear y cancelar órdenes | No | Sí | No |
| Consultar órdenes | No | Sí | Sí |
| Consultar Kardex | No | Sí | Sí |
| Consultar existencias | No | Sí | Sí |
| Exportar Excel | No | Sí | Sí |
| Modificar o eliminar movimientos históricos | No | No | No |

Los permisos se comprueban en el backend, independientemente de las opciones visibles en la interfaz.

## Reglas de negocio

1. **Existencias negativas:** se rechazan movimientos que superen la cantidad disponible de una tarima en su almacén de origen.

2. **Inicio de producción:** la fecha y hora de salida a producción establece el inicio del proceso relacionado.

3. **Finalización de producción:** la entrada de producción establece la hora de término del proceso. Se rechazan fechas inconsistentes.

4. **Maquila IQF:** las entradas IQF no requieren fecha ni hora operativa. La fecha real de captura se conserva para trazabilidad.

5. **Detector de metales:** el paso por detector registra la cantidad revisada sin modificar las existencias.

6. **Semi PT:** los productos semiterminados pueden mantenerse en su almacén correspondiente y regresar a producción.

7. **Órdenes canceladas:** las órdenes canceladas se conservan como historial y no aceptan nuevos embarques. No participan en operaciones de surtido.

8. **Trazabilidad:** cada movimiento conserva el usuario y la fecha de captura. Los ajustes requieren autorización y motivo. Un trigger de PostgreSQL impide modificaciones y eliminaciones ordinarias de movimientos existentes.

9. **Idempotencia:** cada operación utiliza un identificador UUID único. Los reintentos con el mismo identificador y contenido no generan movimientos adicionales.

## Datos de demostración

La carga inicial contiene los datos de ejemplo proporcionados en la prueba técnica.

El embarque de 30 cubetas correspondiente a la orden PO-310 se rechaza debido a que solamente existen 24 cubetas disponibles en la tarima T-102.

### Existencias finales esperadas

| Tarima | Producto | Existencia | Unidad | Almacén con existencia |
|---|---|---:|---|---|
| T-001 | FRESCA | 0 | kg | Sin existencia |
| T-090 | FREN | 20 | Cubetas | Congelado interno |
| T-101 | FDES | 0 | kg | Sin existencia |
| T-102 | FC12N | 24 | Cubetas | Congelado externo |

### Estado inicial de las órdenes

| Orden | Producto | Solicitado | Surtido | Estado |
|---|---|---:|---:|---|
| PO-310 | FC12N | 30 | 0 | Abierta |
| PO-305 | FREN | 20 | 20 | Surtida |

## Arquitectura

El proyecto está organizado en aplicaciones Django con responsabilidades independientes.

```text
gba-kardex/
├── apps/
│   ├── accounts/
│   ├── inventory/
│   ├── orders/
│   └── production/
├── config/
├── static/
├── templates/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── manage.py
└── README.md
```

### Aplicaciones

- **accounts:** autenticación, usuarios, roles y permisos.
- **inventory:** productos, almacenes, tarimas, existencias, movimientos y reportes.
- **orders:** órdenes de clientes, líneas, cancelaciones y seguimiento del surtido.
- **production:** procesos de producción, fechas de inicio y finalización.

### Separación de responsabilidades

- `models.py`: estructura de datos y restricciones.
- `forms.py`: validación de información recibida.
- `views.py`: procesamiento de solicitudes HTTP.
- `services.py`: lógica transaccional de inventario.
- `reports.py`: consultas y agrupación de información.
- `exports.py`: generación de archivos Excel.
- `templates/`: presentación de la interfaz.
- `tests.py`: pruebas automatizadas.

### Integridad transaccional

El registro de movimientos se centraliza en el servicio `register_movement()`.

Se utilizan transacciones atómicas y bloqueos de registros mediante `select_for_update()` para mantener consistencia entre movimientos, existencias, procesos de producción y órdenes.

Si una operación no cumple las validaciones, sus cambios se revierten.

## Modelo de datos

| Modelo | Responsabilidad |
|---|---|
| Product | Catálogo de productos y unidades |
| Warehouse | Catálogo y clasificación de almacenes |
| Pallet | Identificación de tarimas y su producto |
| StockBalance | Existencia actual por tarima y almacén |
| StockMovement | Historial de movimientos |
| PurchaseOrder | Cabecera y estado de órdenes |
| PurchaseOrderLine | Productos y cantidades solicitadas |
| ProductionProcess | Inicio y término de procesos |
| User / Group | Usuarios y roles de Django |

Cada tarima se relaciona con un producto. Las existencias se mantienen por combinación de tarima y almacén.

Los movimientos pueden relacionarse con almacenes de origen y destino, procesos de producción y órdenes de clientes, dependiendo de su tipo.

## Pruebas automatizadas

Ejecutar todas las pruebas:

```bash
docker compose exec web python manage.py test -v 2
```

Ejecutar únicamente las pruebas de inventario:

```bash
docker compose exec web python manage.py test apps.inventory -v 2
```

Ejecutar pruebas de concurrencia:

```bash
docker compose exec web python manage.py test apps.inventory.tests.ConcurrencyTests -v 2
```

La cobertura funcional incluye:

- Validaciones de existencias.
- Autenticación y permisos.
- Captura de movimientos.
- Catálogos y órdenes.
- Surtidos parciales y completos.
- Procesos de producción.
- Kardex y reporte de existencias.
- Generación y contenido de archivos Excel.
- Protección del historial.
- Idempotencia.
- Operaciones concurrentes.

Django utiliza una base de datos temporal para las pruebas, sin alterar los datos de demostración.

## Comandos útiles

Verificar la configuración:

```bash
docker compose exec web python manage.py check
```

Verificar migraciones pendientes de generar:

```bash
docker compose exec web python manage.py makemigrations --check --dry-run
```

Consultar los registros de los contenedores:

```bash
docker compose logs -f web
```

Detener el sistema conservando la base de datos:

```bash
docker compose down
```

Reiniciar el sistema:

```bash
docker compose up -d
```

**Advertencia:** ejecutar `docker compose down -v` elimina los volúmenes asociados al proyecto, incluyendo los datos persistentes de PostgreSQL.

## Decisiones y consideraciones

- Se incorporó el producto FRESCA para representar la materia prima presente en los movimientos de ejemplo.
- Las cantidades solicitadas de PO-310 y PO-305 se definieron a partir de los embarques del ejercicio, ya que no se proporcionó un catálogo independiente de órdenes.
- Las entradas IQF conservan la fecha de captura, pero no una fecha operativa de entrada.
- El detector no consume inventario ni implica que deba revisarse toda la tarima antes de un traspaso.
- El Kardex presenta los movimientos por orden de captura y muestra separadamente su fecha operativa.
- El saldo acumulado del Kardex representa la existencia total del producto o tarima entre almacenes.
- No se permite cancelar órdenes con embarques registrados.
- Las órdenes canceladas permanecen en el listado administrativo para conservar su trazabilidad.
- Los productos y almacenes utilizan desactivación lógica en lugar de eliminación desde la interfaz.

## Limitaciones y mejoras futuras

El alcance está orientado al ejercicio técnico y a una demostración local.

En una implementación productiva se considerarían:

- Configuración de HTTPS y seguridad de producción.
- Copias de seguridad automatizadas.
- Monitoreo y registro centralizado de errores.
- Paginación y filtros adicionales para grandes volúmenes de información.
- Reglas más detalladas de compatibilidad entre productos y almacenes.
- Administración avanzada de usuarios.
- Ampliación de las pruebas de concurrencia.
- Protección adicional frente a modificaciones administrativas directas.

No se incluyen funcionalidades de facturación, cobranza, nómina ni integración con Google Sheets, por encontrarse fuera del alcance solicitado.

## Uso de inteligencia artificial

Durante el desarrollo se utilizó ChatGPT como herramienta de apoyo para el análisis de requisitos, diseño de arquitectura, propuestas de implementación, elaboración de pruebas, explicación de conceptos técnicos y documentación.

El desarrollador integró el código, realizó las pruebas en su entorno local, revisó los resultados y trabajó de manera incremental mediante commits en Git.

## Autor

Elías Cabrera Acosta

Desarrollador de software especializado en Python y sistemas empresariales.

Proyecto desarrollado para la evaluación técnica de GBA Alimentos.

## Documentación técnica

- [Modelo de base de datos y diagrama entidad-relación](docs/database.md)
- [Arquitectura y flujo de operaciones](docs/architecture.md)
- [Informe de cierre del proyecto](docs/closing_report.md)