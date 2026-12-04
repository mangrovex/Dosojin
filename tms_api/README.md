# TMS API

API REST v1 para aplicaciones móviles e integraciones externas de Farletza
TMS. Proporciona autenticación propia, idempotencia, auditoría y webhooks sobre
los procesos operativos del transporte.

## Capacidades principales

- Credenciales con compañía, estado, vigencia y permisos configurables.
- Registro técnico de solicitudes, respuestas, duración y errores.
- Idempotencia para operaciones de escritura.
- Suscripciones webhook con secreto y eventos seleccionados.
- Especificación OpenAPI publicada por el propio servicio.

## Recursos HTTP

Los endpoints están bajo `/api/tms/v1`:

- `GET` y `POST` `/requests`: solicitudes de servicio.
- `GET` `/quotes`: cotizaciones.
- `GET` `/orders`: órdenes de servicio.
- `GET` `/trips`: viajes.
- `GET` y `POST` `/events`: eventos operativos.
- `GET` y `POST` `/incidents`: incidentes.
- `GET` y `POST` `/pod`: evidencia de entrega.
- `GET` `/tracking/<order_id>`: seguimiento de una orden.
- `POST` `/webhooks`: administración operativa de webhooks.
- `GET` `/openapi.json`: contrato de la API.

## Seguridad

Las rutas usan `auth="none"` porque validan credenciales de integración antes
de acceder al ORM. Deben publicarse exclusivamente mediante HTTPS. Los
secretos no deben incluirse en código, logs ni documentación. Las consultas se
limitan a la compañía autorizada por la credencial y las escrituras requieren
una clave de idempotencia cuando corresponda.

## Modelos técnicos

- `tms.api.credential`: credencial y alcance.
- `tms.api.idempotency`: resultado reutilizable de una petición.
- `tms.api.log`: auditoría técnica.
- `tms.webhook.subscription`: destino y secreto del webhook.

## Dependencias

Depende de `tms_tracking`, `tms_pricing` y `tms_settlement`. A través de esa
cadena dispone de solicitudes, órdenes, viajes, ejecución, seguimiento y
liquidaciones.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_api --stop-after-init
    odoo-bin -d <base_datos> -u tms_api --test-enable \
        --test-tags /tms_api --stop-after-init

## Datos de demostración

Incluye credencial, bitácora, clave de idempotencia y suscripción webhook. El
token ``farletza-demo-token-2026`` y el secreto
``farletza-demo-webhook-secret`` son públicos y no deben usarse en producción.
