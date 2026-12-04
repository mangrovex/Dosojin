# TMS Freight Audit

Control contractual, operativo y contable del flete antes de su liquidación.
Concilia la tarifa acordada, la ejecución real, el POD y los documentos del
proveedor para determinar importes aprobados y discrepancias.

## Capacidades principales

- Expediente de auditoría por orden de servicio.
- Comparación entre cotización, costo esperado y valores recibidos.
- Líneas de ajuste con motivo y evidencia.
- Registro y seguimiento de discrepancias.
- Aprobación o rechazo con trazabilidad en chatter.
- Preparación de la información aceptada para `tms_settlement`.

## Modelos principales

- `tms.freight.audit`: expediente y estado de auditoría.
- `tms.freight.audit.line`: conceptos conciliados y ajustes.
- `tms.freight.discrepancy`: diferencia que requiere resolución.

## Integración y seguridad

Depende de `tms_pricing`, `tms_execution`, `purchase` y `account`. Las ACL
separan al auditor de fletes y al responsable gerencial; las reglas limitan los
expedientes a las compañías autorizadas.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_freight_audit --stop-after-init
    odoo-bin -d <base_datos> -u tms_freight_audit --test-enable \
        --test-tags /tms_freight_audit --stop-after-init

## Datos de demostración

Incluye una auditoría aprobada, su línea de costo y una discrepancia no
material resuelta para el servicio ejecutado por el proveedor externo.
