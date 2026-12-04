# TMS Core

Núcleo transaccional y de seguridad de Farletza TMS para Odoo 19 Enterprise.
Gestiona la recepción, registro y calificación de solicitudes y convierte cada
servicio completo en una orden operativa trazable.

## Capacidades principales

- Recepción de solicitudes por formulario, portal, API o alias de correo.
- Detección idempotente de mensajes mediante `Message-ID`.
- Registro progresivo de uno o varios servicios por solicitud.
- Validación de completitud antes de calificar y convertir.
- Creación de una orden independiente por servicio registrado.
- Sucursales, niveles de servicio y responsables de cuenta.
- Actividades, chatter y cola técnica de integraciones.
- Seguridad por rol y compañía basada en privilegios de Odoo 19.

## Flujo TMS-01: recepción

El alias `tms-service-request` crea la solicitud, conserva remitente, asunto,
cuerpo y adjuntos, identifica al cliente y genera la actividad de seguimiento.
Los datos operativos pueden completarse después, pero son obligatorios antes de
calificar.

## Flujo TMS-02: registro de servicios

La bandeja **TMS > Comercial > Registro pendiente** muestra solicitudes sin
servicios o con información incompleta. El responsable registra cada servicio,
revisa su porcentaje de completitud y finaliza la solicitud. La conversión
genera las órdenes que consumirán Pricing, Carrier y Dispatch.

## Modelos activos principales

- `tms.service.request` y `tms.service.request.service`.
- `tms.service.order`.
- `tms.branch` y `tms.service.level`.
- `tms.integration.outbox`.

## Roles y seguridad

Los privilegios funcionales incluyen Commercial, Pricing, Planner, Dispatcher,
Operations, Carrier Manager, Freight Auditor, Settlement, Billing, Manager y
Administrator. Las reglas globales limitan solicitudes, servicios, órdenes y
cola técnica a las compañías activas del usuario.

## Dependencias

Depende de `base`, `mail`, `contacts`, `crm` y `sale_management`. Es la base
obligatoria para los demás addons TMS.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_core --stop-after-init
    odoo-bin -d <base_datos> -u tms_core --test-enable \
        --test-tags /tms_core --stop-after-init

## Datos de demostración

Incluye un cliente con contacto, ubicaciones en Guayaquil, Quito y Cuenca,
una solicitud y cuatro órdenes representativas: programada, en tránsito,
completada y atrasada por planificar.
