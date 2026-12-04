# Manex Transport Suite

En Odoo 20, `tms` instala el flujo operativo sobre `transport.order` y
`transport.trip`. Mantiene el nombre técnico del instalador.

- `transport` gestiona viajes, paradas, carga, eventos, incidentes, POD y
  guías operativas.
- `transport_sale` y `transport_trade` conectan cotizaciones y Routing Orders.
- `transport_fleet` y `transport_purchase` conectan flota propia y
  subcontratación.
- `transport_finance` vincula gastos, ventas y comprobantes contables.
- `l10n_ec_transport` se instala por separado y usa `l10n_ec_edi` de Odoo
  Enterprise para la guía electrónica SRI.

En Odoo 20, instale `tms` para habilitar el flujo consolidado. Si la base
ya tiene `tms_core`, actualice también `tms_core` y `transport_sale`.
La sucursal TMS (`branch_id`) identifica una orden histórica y su
confirmación actualiza el estado operativo. Las cotizaciones comerciales
usan la confirmación de Ventas. Sus líneas de transporte generan órdenes
en `transport.*` cuando incluyen la información de ruta requerida.
