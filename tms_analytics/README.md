# TMS Analytics

Addon de consulta y monitoreo de Farletza TMS. Implementa un workspace OWL
para seguir la programación, ejecución y finalización de viajes sin duplicar
la lógica operativa de `tms_dispatch`.

## Dependencias y arquitectura

- Depende directamente de `tms_dispatch`, `tms_tracking`, `tms_settlement` y
  `web`.
- `tms_dispatch` conserva la propiedad de viajes, estados y asignaciones.
- El modelo abstracto `tms.analytics.service` construye dominios y agregaciones
  mediante el ORM, respetando ACL y reglas multiempresa del usuario.
- La acción cliente `tms_analytics.ControlTower` presenta los resultados y
  abre el formulario estándar del viaje.

## Workspace de viajes

Se accede a **Torre de control** desde los menús operativos de TMS y Transporte.
El workspace incluye los viajes históricos y vigentes que el usuario tiene permiso de leer.

El workspace muestra:

- Indicadores de viajes programados, en ejecución, realizados y atrasados.
- Estado operativo, salida y llegada planificadas, y alerta de atraso.
- Origen, destino y órdenes de servicio asociadas.
- Tipo de recurso: proveedor externo, flota propia o sin asignar.
- Hora efectiva de entrega y POD pendientes de los viajes vigentes.
- Proveedor, conductor y placa del vehículo.

Los indicadores de estado y atraso también funcionan como filtros. Sólo puede
estar activo un filtro de estado operativo o el filtro de atrasos a la vez.

## Filtros

- Texto libre por viaje, placa, conductor, proveedor, origen o destino.
- Tipo de recurso.
- Proveedor transportista.
- Fecha planificada desde y hasta, inclusive.
- Grupo de estado o viajes atrasados.

La consulta ordena por salida planificada descendente y devuelve como máximo
los 250 viajes más recientes. El contador informa el total real que coincide
con los filtros y la interfaz avisa cuando el resultado fue limitado. Las
opciones de proveedor se calculan sin depender de ese límite.

Un viaje se considera atrasado si pasó su llegada planificada y aún no ha
arribado ni ha sido entregado, completado o cancelado.

## Seguridad y datos

El addon no utiliza `sudo()` para construir el workspace. Las búsquedas se
ejecutan con el usuario activo, por lo que aplican las ACL de `tms.trip` y sus
reglas de compañía. El menú no se publica a grupos que carecen de acceso
operativo al viaje.

## Pruebas

Las pruebas transaccionales verifican agregaciones, clasificación propia o
externa, filtros de estado y filtro de atrasos::

    odoo-bin -d <base_datos> -u tms_analytics --test-enable \
        --test-tags /tms_analytics --stop-after-init

## Datos de demostración

Incluye un viaje atrasado y sin asignación para alimentar los indicadores de
excepción junto con los viajes propios y externos del escenario transversal.
