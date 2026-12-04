# Guías de remisión ecuatorianas para Transporte

`l10n_ec_transport` emite una guía de remisión por orden y viaje de transporte. Toma la ruta de `transport.location`, las paradas de ejecución y la carga descrita en la orden.

La guía es un documento legal de transporte. En Odoo 20, el módulo usa
`l10n_ec_edi` de Odoo Enterprise para firmar, enviar y consultar la
autorización. La guía se genera desde el viaje y su carga sin crear
documentos de inventario.

Configure el certificado de firma en la compañía y seleccione el ambiente
del SRI antes de emitir. Si el SRI deja el documento pendiente, la acción
de emisión vuelve a consultar la misma clave de acceso.

Operaciones puede marcar el viaje como sujeto a guía, crearla, completar sus datos legales, firmarla y obtener su autorización antes del despacho.
