# Informe de cierre — Prueba técnica

**Proyecto:** GBA Kardex — Almacén Central  
**Desarrollador:** Elías Cabrera Acosta  
**Fecha:** 13 de diciembre de 2026

### 1. ¿Qué quedó?

Desarrollé un módulo web de control de inventario utilizando Python, Django, PostgreSQL y Docker, tomando como referencia el proceso operativo descrito en la prueba técnica.

El sistema incluye administración de catálogos, identificación de tarimas, captura responsiva de movimientos, seguimiento de procesos de producción, órdenes de compra de clientes, Kardex, consulta de existencias y exportación a Excel.

Implementé controles de acceso por roles, validaciones de negocio, transacciones atómicas, bloqueos de registros, mecanismos de idempotencia y protección del historial mediante un trigger de PostgreSQL.

Realicé pruebas automatizadas y manuales, incluyendo escenarios de concurrencia y una instalación desde cero. Los datos de ejemplo fueron procesados correctamente, obteniendo nueve movimientos válidos, un embarque rechazado por existencia insuficiente y los saldos finales esperados.

Adicionalmente, se desplegó la aplicación en un servidor VPS de Hostinger y autenticación adicional para restringir el acceso.

Demostración: https://srv2273453.hstgr.cloud


### 2. ¿Qué faltó?

La solución está preparada para una evaluación funcional en un entorno local, no para un despliegue productivo.

Quedó pendiente ampliar las restricciones de compatibilidad entre productos y almacenes, reforzar la protección de órdenes canceladas frente a operaciones administrativas directas y realizar pruebas de rendimiento con volúmenes reales de información.

No se incorporaron funcionalidades de facturación, cobranza, nómina ni integración con Google Sheets, al encontrarse fuera del alcance solicitado.

### 3. ¿Qué haría después?

- Validar el flujo de trabajo directamente con los operadores del almacén para identificar oportunidades de mejora en la captura.
- Implementar un catálogo independiente de clientes relacionado con las órdenes de compra, centralizando su información y evitando registros duplicados.
- Adecuar la aplicación y la base de datos para un ambiente productivo, incorporando configuraciones de seguridad, gestión de credenciales, respaldos automatizados, recuperación de información, monitoreo y optimización de consultas.
- Evaluar la identificación de tarimas mediante códigos de barras o QR para agilizar las operaciones del almacén.

### 4. Tiempo invertido

**Tiempo total aproximado: 21 horas.**

El tiempo se distribuyó entre análisis de requerimientos, aprendizaje y configuración del entorno, modelado de datos, implementación, pruebas, mejoras de usabilidad y documentación.

### 5. Uso de inteligencia artificial

Utilicé ChatGPT como herramienta de apoyo para analizar los requerimientos, diseñar la arquitectura, proponer código, resolver problemas técnicos, elaborar pruebas y preparar la documentación.
