# Arquitectura del sistema

## GBA Kardex — Almacén Central

## Arquitectura general

El sistema está desarrollado como una aplicación monolítica modular utilizando Django y PostgreSQL.

Las funcionalidades se encuentran separadas en aplicaciones Django según su responsabilidad.

Se utiliza una arquitectura web con renderizado de templates en el servidor y JavaScript para el comportamiento dinámico de los formularios.

```mermaid
flowchart TD

    A["Navegador web"] --> B["Django URLs"]
    B --> C["Views: permisos y solicitudes"]
    C --> D["Forms: validación"]

    D --> E["Services: lógica transaccional"]
    D --> F["Reports: consultas"]

    E --> G["Django ORM"]
    F --> G

    G --> H[("PostgreSQL")]

    F --> I["Exports: openpyxl"]
    I --> J["Archivo Excel"]

    C --> K["Django Templates"]
    K --> A

    J --> A
```

## Aplicaciones

| Aplicación | Responsabilidad |
|---|---|
| accounts | Autenticación, usuarios, roles y permisos |
| inventory | Catálogos, tarimas, existencias, movimientos y reportes |
| orders | Órdenes de clientes, líneas y seguimiento de surtido |
| production | Procesos y fechas de producción |

## Separación de responsabilidades

### Models

Definen las entidades, relaciones y restricciones de integridad de los datos.

### Forms

Validan los parámetros recibidos desde los formularios y preparan la información para su procesamiento.

### Views

Procesan las solicitudes HTTP, verifican los permisos de los usuarios, coordinan las operaciones y generan las respuestas correspondientes.

### Services

Contienen la lógica transaccional de registro de movimientos.

El servicio register_movement() centraliza las validaciones de negocio y las modificaciones de inventario.

### Reports

Contienen las consultas necesarias para obtener el Kardex y las existencias agrupadas por producto y almacén.

### Exports

Generan archivos Excel a partir de los resultados del reporte de existencias.

### Templates y archivos estáticos

Construyen la interfaz web utilizando Django Templates, Bootstrap, CSS y JavaScript.

## Flujo de registro de movimientos

```mermaid
flowchart TD

    A["Usuario captura un movimiento"] --> B["Validar autenticación y rol"]
    B --> C["Validar formulario"]

    C --> D{"Datos válidos?"}
    D -->|No| R["Mostrar error"]
    D -->|Si| E["Iniciar transacción"]

    E --> F["Bloquear tarima"]
    F --> G["Verificar UUID de idempotencia"]

    G --> H{"Movimiento existente?"}

    H -->|Si| I{"Mismo contenido?"}
    I -->|Si| J["Devolver movimiento existente"]
    I -->|No| R

    H -->|No| K["Validar reglas de negocio"]

    K --> L{"Operación válida?"}
    L -->|No| M["Rollback"]
    M --> R

    L -->|Si| N["Actualizar existencias"]
    N --> O["Registrar movimiento"]
    O --> P["Actualizar orden si corresponde"]
    P --> Q["Commit"]

    Q --> S["Confirmación al usuario"]
    J --> S
```

## Integridad y concurrencia

Las operaciones de inventario se ejecutan mediante transacciones atómicas.

Los bloqueos de registros con select_for_update() permiten serializar operaciones que afectan una misma tarima.

Las órdenes también se bloquean durante operaciones de embarque y cancelación para reducir el riesgo de inconsistencias.

Si una operación no cumple las reglas de negocio, los cambios realizados dentro de la transacción se revierten.

## Idempotencia

Cada captura utiliza un identificador UUID único.

Cuando se recibe nuevamente una solicitud con el mismo identificador, se compara su contenido con el movimiento original.

Si coincide, se devuelve el movimiento existente sin modificar nuevamente las existencias.

Si el contenido es diferente, se rechaza la operación.

## Trazabilidad

Los movimientos registran el usuario responsable, la fecha operativa y la fecha real de captura.

Un trigger de PostgreSQL impide la modificación y eliminación ordinaria de movimientos históricos.

Los ajustes autorizados permiten corregir las existencias sin alterar el historial original.

## Reportes

El Kardex utiliza el historial de movimientos para calcular el saldo acumulado por producto o tarima.

El reporte de existencias utiliza StockBalance y agrupa las cantidades por almacén y producto.

La consulta web y la exportación Excel comparten la misma lógica de agrupación.

## Infraestructura

```mermaid
flowchart TD

    A["Navegador local"] -->|Puerto 8000| B

    subgraph DockerCompose["Docker Compose"]
        B["Contenedor web: Python y Django"]
        C[("Contenedor db: PostgreSQL")]
        D[("Volumen postgres_data")]

        B -->|Puerto 5432| C
        C --> D
    end
```

Docker Compose administra los servicios web y db.

El servicio web contiene Django y sus dependencias.

El servicio db utiliza PostgreSQL 16.

Los datos se conservan mediante un volumen persistente.

La configuración de entorno se obtiene desde el archivo .env, cuyo ejemplo está incluido en el repositorio.

La infraestructura está orientada a desarrollo y demostración local.

## Pruebas

El sistema incluye pruebas automatizadas para modelos, servicios, permisos, formularios, reportes, archivos Excel, reglas de negocio, protección del historial y concurrencia.

Las pruebas utilizan una base de datos independiente del entorno de demostración.

## Decisión arquitectónica

Se eligió una arquitectura monolítica modular debido al alcance del ejercicio, facilitando la instalación, el mantenimiento y la separación de responsabilidades sin introducir la complejidad de microservicios o infraestructura adicional.

El proyecto puede ampliarse posteriormente conforme evolucionen los requerimientos operativos.