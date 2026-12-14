# Modelo de base de datos

## GBA Kardex — Almacén Central

El sistema utiliza PostgreSQL como motor de base de datos relacional y Django ORM para la definición, consulta y administración de los modelos.

## Diagrama entidad-relación

```mermaid
erDiagram

    PRODUCT ||--o{ PALLET : contiene
    PRODUCT ||--o{ PURCHASE_ORDER_LINE : solicitado

    PALLET ||--o{ STOCK_BALANCE : mantiene
    PALLET ||--o{ STOCK_MOVEMENT : registra

    WAREHOUSE ||--o{ STOCK_BALANCE : almacena
    WAREHOUSE o|--o{ STOCK_MOVEMENT : origen
    WAREHOUSE o|--o{ STOCK_MOVEMENT : destino

    PURCHASE_ORDER ||--o{ PURCHASE_ORDER_LINE : contiene
    PURCHASE_ORDER o|--o{ STOCK_MOVEMENT : embarque

    PRODUCTION_PROCESS o|--o{ STOCK_MOVEMENT : relaciona

    USER ||--o{ STOCK_MOVEMENT : captura
    USER }o--o{ GROUP : pertenece

    PRODUCT {
        bigint id PK
        varchar code UK
        varchar name
        varchar cut
        varchar size
        varchar sugar
        varchar presentation
        varchar unit
        boolean is_active
        datetime created_at
    }

    WAREHOUSE {
        bigint id PK
        varchar code UK
        varchar name
        varchar warehouse_type UK
        boolean is_active
    }

    PALLET {
        bigint id PK
        varchar code UK
        bigint product_id FK
        datetime created_at
    }

    STOCK_BALANCE {
        bigint id PK
        bigint pallet_id FK
        bigint warehouse_id FK
        decimal quantity
        datetime updated_at
    }

    STOCK_MOVEMENT {
        bigint id PK
        varchar movement_type
        bigint pallet_id FK
        decimal quantity
        bigint source_warehouse_id FK
        bigint destination_warehouse_id FK
        bigint production_process_id FK
        bigint purchase_order_id FK
        varchar reference
        text reason
        datetime movement_at
        datetime created_at
        bigint created_by_id FK
        uuid idempotency_key UK
    }

    PURCHASE_ORDER {
        bigint id PK
        varchar number UK
        varchar customer
        varchar status
        datetime created_at
    }

    PURCHASE_ORDER_LINE {
        bigint id PK
        bigint order_id FK
        bigint product_id FK
        decimal quantity
    }

    PRODUCTION_PROCESS {
        bigint id PK
        varchar reference UK
        datetime started_at
        datetime finished_at
        datetime created_at
    }

    USER {
        int id PK
        varchar username UK
        varchar password
        boolean is_active
        boolean is_staff
        boolean is_superuser
    }

    GROUP {
        int id PK
        varchar name UK
    }
```

El diagrama utiliza nombres conceptuales de los modelos. La relación entre usuarios y grupos es administrada mediante una tabla intermedia de Django.

## Descripción de entidades

### Product

Representa el catálogo de productos manejados por el almacén.

Contiene el código, descripción, corte, medida, azúcar, presentación y unidad de medida.

El código identifica de manera única cada producto.

### Warehouse

Representa los cuatro almacenes definidos en el ejercicio:

- Fresa fresca.
- Semi PT.
- Congelado interno.
- Congelado externo.

Cada almacén tiene un código y un tipo únicos.

### Pallet

Representa una tarima identificada mediante un código único.

Cada tarima pertenece a un producto y puede tener movimientos y existencias relacionados con diferentes almacenes.

### StockBalance

Representa la existencia actual de una tarima dentro de un almacén.

La combinación de tarima y almacén es única.

Las cantidades no pueden ser negativas.

Este modelo permite consultar el inventario actual sin reconstruir todo el historial de movimientos.

### StockMovement

Representa el historial de operaciones de inventario.

Almacena:

- Tipo de movimiento.
- Tarima.
- Cantidad.
- Almacén de origen y destino, cuando corresponde.
- Proceso de producción, cuando corresponde.
- Orden de cliente, cuando corresponde.
- Referencia y motivo.
- Fecha operativa.
- Usuario y fecha real de captura.
- Identificador de idempotencia.

Los campos de origen, destino, proceso de producción, orden y fecha operativa pueden ser nulos dependiendo del tipo de operación.

Los movimientos registrados no pueden modificarse ni eliminarse mediante operaciones ordinarias UPDATE o DELETE. Las correcciones se realizan mediante nuevos movimientos de ajuste.

### PurchaseOrder

Representa una orden de compra de un cliente.

Puede tener los siguientes estados:

- Abierta.
- Surtida.
- Cancelada.

La orden conserva su historial y no admite nuevos embarques cuando está surtida o cancelada.

### PurchaseOrderLine

Representa los productos y cantidades solicitadas en una orden.

La combinación de orden y producto es única.

Las cantidades surtidas se calculan mediante los movimientos de embarque relacionados, evitando almacenar información redundante.

### ProductionProcess

Representa un proceso de producción.

La fecha de inicio se establece mediante una salida a producción y la fecha de finalización mediante una entrada de producción.

Un proceso puede relacionarse con múltiples movimientos.

### User y Group

Se utilizan los modelos de autenticación proporcionados por Django.

Los grupos representan los tres roles del sistema:

- Operador.
- Supervisor.
- Gerencia.

Cada movimiento se relaciona con el usuario responsable de su captura.

## Restricciones de integridad

| Modelo | Restricción |
|---|---|
| Product | Código único |
| Warehouse | Código y tipo únicos |
| Pallet | Código único |
| StockBalance | Combinación de tarima y almacén única |
| StockBalance | Cantidad mayor o igual a cero |
| StockMovement | Cantidad mayor a cero |
| StockMovement | UUID de idempotencia único |
| StockMovement | Protección contra modificación y eliminación |
| PurchaseOrder | Número único |
| PurchaseOrderLine | Combinación de orden y producto única |
| PurchaseOrderLine | Cantidad mayor a cero |
| ProductionProcess | Referencia única |
| ProductionProcess | Fecha de término igual o posterior al inicio |

Las restricciones se complementan con validaciones de formularios y del servicio transaccional de inventario.

## Índices

El modelo StockMovement incorpora índices compuestos para facilitar las consultas de movimientos:

- Tarima y fecha operativa.
- Tipo de movimiento y fecha operativa.

Django también administra los índices asociados a claves primarias, claves foráneas y restricciones de unicidad.

## Manejo de existencias

StockMovement conserva el historial de operaciones y StockBalance representa el estado actual del inventario.

Ambos modelos se mantienen sincronizados mediante el servicio register_movement(), utilizando transacciones atómicas y bloqueos de registros.

Los traspasos modifican las existencias de origen y destino dentro de la misma transacción.

Los pasos por detector no modifican las existencias.

## Protección del historial

La migración 0003_protect_stockmovement_history instala una función y un trigger en PostgreSQL.

Este mecanismo rechaza operaciones UPDATE y DELETE sobre movimientos previamente registrados, permitiendo nuevas inserciones.

La protección es reversible mediante el sistema de migraciones de Django.

No sustituye los controles de acceso y administración que serían necesarios en un entorno productivo.