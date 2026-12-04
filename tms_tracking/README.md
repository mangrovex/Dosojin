# TMS Tracking

Capa de seguimiento operativo de Farletza TMS. Extiende la orden de servicio
con una vista consolidada del último evento, ETA, progreso y desviación.

## Capacidades principales

- Línea de tiempo basada en los eventos registrados por `tms_execution`.
- Último evento operativo por orden de servicio.
- Fecha estimada de llegada y diferencia frente al plan.
- Indicadores de avance y desviación para consulta interna, portal y API.
- Acceso a la trazabilidad sin duplicar los eventos de ejecución.
- Registro histórico de posiciones GPS y última ubicación conocida.
- Instantáneas de ETA con alertas automáticas por demora.
- Token no predecible para consulta pública sin exponer identificadores internos.

## Arquitectura

El addon no crea un agregado paralelo: extiende `tms.service.order` y calcula
la información de seguimiento desde los eventos existentes. Depende de
`tms_execution` y sirve como fuente para `tms_analytics`, `tms_portal` y
`tms_api`.

## Seguridad

La consulta utiliza las ACL y reglas multiempresa de la orden de servicio y de
los eventos. La instalación no concede acceso adicional por sí sola.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_tracking --stop-after-init
    odoo-bin -d <base_datos> -u tms_tracking --test-enable \
        --test-tags /tms_tracking --stop-after-init

## Datos de demostración

El viaje en ejecución recibe una ETA dinámica para visualizar seguimiento y
alertas temporales desde el workspace operativo.
