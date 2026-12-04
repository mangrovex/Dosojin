# TMS Execution

Registro de la ejecución física del transporte, desde el despacho hasta la
entrega y el POD. Consolida eventos, incidentes, requisitos documentales y
evidencias sin sustituir la planificación de `tms_dispatch`.

## Capacidades principales

- Catálogo de tipos de evento y eventos operativos inmutables.
- Eventos compensatorios para corregir trazabilidad sin borrar historia.
- Tipos de incidente, severidad, responsable y resolución.
- Inicio y finalización del servicio por el proveedor.
- Requisitos documentales y checklist de cierre.
- POD con receptor, identificación, resultado, firma y adjuntos.
- Sincronización de estados entre viaje, orden y servicio del transportista.
- Validación de mercancía peligrosa con número ONU, clase e instrucciones.
- Cadena de frío con rango permitido, telemetría y evidencia.
- Creación automática de incidentes por excursiones de temperatura.

## Flujo TMS-09

1. El proveedor inicia el servicio desde su orden del portal.
2. El sistema valida recursos registrados y documentación previa.
3. La ejecución genera eventos de tránsito y entrega.
4. La finalización exige los datos del receptor y la evidencia definida.
5. El POD se valida y la orden queda lista para auditoría o documentación
   posterior.

## Modelos principales

- `tms.event.type` y `tms.event`.
- `tms.incident.type` y `tms.incident`.
- `tms.pod`.
- `tms.document.requirement` y `tms.document.checklist`.

## Integración y seguridad

Depende de `tms_core`, `tms_carrier`, `tms_dispatch`, `sign` y `documents`.
Operations registra la ejecución; Manager mantiene catálogos y requisitos. Las
reglas de compañía aplican a eventos, incidentes, POD y checklist.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_execution --stop-after-init
    odoo-bin -d <base_datos> -u tms_execution --test-enable \
        --test-tags /tms_execution --stop-after-init

## Datos de demostración

Incluye eventos de salida, control y entrega, un incidente de tráfico en
investigación, requisito documental, checklist y POD validado con firma.
