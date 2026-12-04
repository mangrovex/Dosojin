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

## Prueba XSD en GitHub Actions

Cada push a `develop` ejecuta la prueba de las dos guías firmadas en Odoo 20.
El workflow crea un servicio PostgreSQL desechable, instala este addon y
valida los XML localmente. La prueba bloquea las llamadas al SRI.

Configure `ODOO_ENTERPRISE_TOKEN` como secreto de Actions del repositorio
con acceso de lectura a `odoo/enterprise`. Los dos repositorios de Odoo se
cargan en las revisiones indicadas en el workflow.
