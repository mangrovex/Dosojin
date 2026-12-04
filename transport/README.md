# Transporte terrestre para Odoo 19

`transport` administra exclusivamente la prestación de servicios de transporte terrestre. La carga se registra para planificar, ejecutar, documentar y facturar el servicio; nunca crea inventario, recepciones, entregas, movimientos ni bodegas propias.

La separación de responsabilidades es:

- Cliente, proveedor y transportista: `res.partner`.
- Puerto, terminal, depósito, patio y dirección física: `transport.location`.
- Solicitud operacional: `transport.order`.
- Ejecución y paradas: `transport.trip` y `transport.stop`.
- Venta, compra, flota, finanzas, comercio exterior y normativa ecuatoriana: módulos opcionales de la suite.

Las ubicaciones pueden reutilizarse, llevar dirección e instrucciones de acceso y relacionarse opcionalmente con un contacto. Los campos anteriores basados en contactos se conservan como puente de compatibilidad: al usarlos se crea o reutiliza la ubicación correspondiente.

## Integraciones

`transport_sale` crea órdenes desde líneas de servicio vendidas. `transport_purchase` genera solicitudes de cotización al transportista subcontratado. `transport_fleet` asigna vehículos y conductores propios a viajes. `transport_finance` calcula costos, ingresos y margen desde documentos contables. `transport_trade` conserva referencias de importación/exportación y contenedores.

`l10n_ec_transport` emite la guía de remisión electrónica desde la orden, el viaje, las paradas y la carga. No depende de Stock.
