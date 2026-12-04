# TMS Carrier

Gestión integral de proveedores de transporte: homologación, búsqueda,
licitación, adjudicación, recursos y recepción documental.

## Capacidades principales

- Perfil de transportista por compañía y contacto proveedor.
- Homologación documental de empresa, vehículos y conductores.
- Vigencias, bloqueos, modalidades autorizadas y calificación.
- Búsqueda de proveedores elegibles para una orden planificada.
- Licitaciones, ofertas y adjudicación trazable.
- Orden de servicio para el transportista y comunicación por correo.
- Asignación de vehículo y conductor desde el portal.
- Carga progresiva y recepción operativa de documentos.

## Flujo TMS-03: búsqueda y adjudicación

La bandeja **Transportistas > Servicios sin proveedor** presenta las órdenes
planificadas pendientes. La búsqueda considera homologación, RUC, vigencias,
estado y modalidad de carga. La selección directa o por licitación genera una
`tms.carrier.service.order`, notifica al proveedor y registra usuario, fecha y
destinatario.

## Flujo TMS-04: respuesta del proveedor

El proveedor recibe la orden en portal, confirma recepción y puede aceptar,
rechazar o solicitar cambios. La aceptación exige su número de orden de trabajo;
el rechazo conserva el intento y devuelve el servicio al proceso de selección.

## Flujos TMS-05 y TMS-06: recursos y documentos

Después de aceptar, el proveedor selecciona un vehículo y conductor propios y
vigentes. El sistema valida elegibilidad y solapamientos. Los documentos pueden
enviarse en varios lotes; la orden permanece pendiente hasta completar la
cantidad requerida o quedar expresamente marcada como no requerida.

## Flujo TMS-08: recepción documental

Operaciones procesa la bandeja **Documentos por registrar**, clasifica cada
archivo, registra referencia, resultado y observaciones y determina si el
expediente está completo. Al cerrar se conservan usuario y fecha y se completa
la actividad relacionada.

## Modelos principales

- `tms.carrier.profile`, `tms.carrier.document` y `tms.carrier.rating`.
- `tms.carrier.vehicle` y `tms.carrier.driver`.
- `tms.tender` y `tms.tender.offer`.
- `tms.carrier.service.order`.
- `tms.carrier.resource.assignment` y `tms.carrier.service.document`.

## Seguridad e integración

Depende de `tms_core`, `fleet`, `hr` y `purchase`. Carrier Manager administra
homologación y proveedores; Commercial y Operations participan según el flujo;
el portal sólo accede al transportista vinculado. Todas las entidades operativas
respetan compañía y reglas de registro.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_carrier --stop-after-init
    odoo-bin -d <base_datos> -u tms_carrier --test-enable \
        --test-tags /tms_carrier --stop-after-init

## Datos de demostración

Incluye un transportista aprobado, póliza vigente, chofer, vehículo y
calificación; además de una orden aceptada, asignación externa y licitación
con oferta para un viaje pendiente.
