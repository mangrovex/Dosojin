# TMS Pricing

Motor comercial de tarifas y cotización de Farletza TMS para Odoo 19
Enterprise. Centraliza tarifarios, reglas de cálculo, condiciones, recargos y
alternativas económicas para cada orden de servicio.

## Capacidades principales

- Tarifarios con vigencia, moneda, compañía y estado de aprobación.
- Reglas por modalidad, origen, destino, tipo de servicio y variables de carga.
- Condiciones estructuradas para seleccionar la regla aplicable.
- Recargos fijos o porcentuales.
- Cotizaciones trazables con múltiples opciones comerciales.
- Validación de margen y aprobación antes de confirmar la alternativa elegida.

## Modelos principales

- `tms.rate.card`: cabecera del tarifario.
- `tms.rate.rule`: regla de precio y costo.
- `tms.rate.condition`: condición evaluable de la regla.
- `tms.rate.surcharge`: recargo asociado.
- `tms.quote`: cotización de la orden de servicio.
- `tms.quote.option`: alternativa económica calculada.

## Integración

Depende de `tms_core` y `fleet`. Consume la información comercial y operativa
de `tms.service.order`; sus resultados alimentan la selección de transportista,
la auditoría de flete y la liquidación.

## Seguridad

Las ACL separan las funciones de Pricing y Manager. Los registros respetan la
compañía activa y las reglas de acceso heredadas de la orden de servicio.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_pricing --stop-after-init
    odoo-bin -d <base_datos> -u tms_pricing --test-enable \
        --test-tags /tms_pricing --stop-after-init

## Datos de demostración

Incluye una lista tarifaria vigente, regla por ruta, recargo de combustible y
una cotización aprobada con su alternativa comercial.
