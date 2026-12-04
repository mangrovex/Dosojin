# TMS Settlement

Liquidación financiera de servicios de transporte aprobados por auditoría.
Mantiene la trazabilidad entre operación, proveedor, compra, factura, pagos y
cuenta analítica.

## Capacidades principales

- Creación de liquidaciones desde auditorías de flete aprobadas.
- Líneas por concepto, importe aprobado y referencia operativa.
- Control del ciclo borrador, confirmación, facturación y pago.
- Asociación con orden de compra y factura de proveedor.
- Seguimiento de pagos y estado contable.
- Vínculo con la orden del transportista y la cuenta analítica.

## Modelos principales

- `tms.settlement`: cabecera y estado financiero de la liquidación.
- `tms.settlement.line`: conceptos liquidados.
- Extensión de `tms.carrier.service.order` para enlazar la liquidación.

## Integración y seguridad

Depende de `tms_freight_audit`, `purchase` y `account`. Sólo los grupos de
Settlement y Manager administran el proceso; las reglas de registro respetan
la compañía de la orden auditada.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_settlement --stop-after-init
    odoo-bin -d <base_datos> -u tms_settlement --test-enable \
        --test-tags /tms_settlement --stop-after-init

## Datos de demostración

Incluye una liquidación en revisión vinculada a la auditoría aprobada, con una
adición y una deducción para validar el cálculo del neto del transportista.
