# Manex Transport Suite

En Odoo 20, `tms` instala el flujo operativo sobre `tms.order` y
`tms.trip`. Los viajes históricos también usan `tms.trip` mediante la
extensión de `tms_dispatch`.

- `transport` gestiona viajes, paradas, carga, eventos, incidentes, POD y
  guías operativas.
- `transport_sale` y `transport_trade` conectan cotizaciones y Routing Orders.
- `transport_fleet` y `transport_purchase` conectan flota propia y
  subcontratación.
- `transport_finance` vincula gastos, ventas y comprobantes contables.
- `l10n_ec_transport` se instala por separado y usa `l10n_ec_edi` de Odoo
  Enterprise para la guía electrónica SRI.

En una base nueva de Odoo 20, instale `tms` para habilitar el flujo consolidado.
Las bases que ya tengan los dos modelos de viaje requieren una migración de
datos independiente antes de actualizar los módulos.
La sucursal TMS (`branch_id`) identifica una orden histórica y su
confirmación actualiza el estado operativo. Las cotizaciones comerciales
usan la confirmación de Ventas. Sus líneas de transporte generan órdenes
en `tms.order` cuando incluyen la información de ruta requerida.
