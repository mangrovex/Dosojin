# TMS Dispatch

Addon operativo responsable de la planificación y el despacho de viajes en
Farletza TMS para Odoo 19. Administra viajes, tramos, paradas, cargas,
capacidad, disponibilidad y asignaciones de vehículo y conductor.

## Dependencias y propiedad funcional

- Depende de `tms_core`, `tms_carrier`, `fleet`, `planning` y `web`.
- Es el propietario de `tms.trip` y `tms.resource.assignment`.
- Consume perfiles, vehículos y conductores homologados de `tms_carrier`.
- Expone los viajes a `tms_analytics`, que únicamente se encarga del
  monitoreo y las agregaciones.

## Ciclo del viaje

Los estados operativos son:

1. **Borrador**: preparación inicial del viaje.
2. **Planificado**: dispone de órdenes, tramos y paradas.
3. **Asignado**: vehículo y conductor fueron validados.
4. **Listo**: recursos confirmados antes del despacho.
5. **Despachado**: salida autorizada.
6. **En tránsito**: registra la salida real.
7. **Arribado**: registra la llegada real.
8. **Completado**: viaje realizado.
9. **Cancelado**: viaje fuera de operación.

El módulo impide solapamientos de vehículo o conductor en viajes activos y
controla que la llegada planificada no sea anterior a la salida. También
bloquea excesos de peso o volumen que no tengan aprobación gerencial.

## Origen y validación de recursos

Cada viaje calcula y almacena `resource_source`:

- `external`: proveedor externo. Requiere transportista, conductor vinculado
  a un contacto y un vehículo perteneciente al transportista.
- `own`: flota propia de Farletza. Requiere conductor vinculado a un empleado;
  la placa se obtiene del vehículo de flota.
- `unassigned`: todavía no existe una asignación operativa completa.

La clasificación se muestra en las vistas de viaje y sirve como dimensión del
workspace de `tms_analytics`.

## Registro operativo de recursos (TMS-07)

La bandeja **Recursos por registrar** permite al responsable de cuenta u
Operaciones confirmar los recursos informados por el proveedor. Al registrar:

1. Se revalidan proveedor, vehículo, conductor, vigencias y estado de la orden.
2. Se crea el viaje con tramo, paradas y asignación operativa validada.
3. Se conservan el usuario y la fecha de registro y se completa la actividad.
4. Se espera que todos los servicios de la solicitud tengan recursos.
5. Se genera una guía PDF por cada servicio marcado como transporte.

La operación es multiempresa, es idempotente frente a registros repetidos y
mantiene los vínculos entre orden del proveedor, viaje, asignación y guía.

## Seguridad

- `Planner`: lectura, creación y edición de viajes; administra detalle y
  disponibilidad.
- `Dispatcher`: lectura y edición de viajes y planes de despacho.
- `Operations` y `Commercial`: consulta de viajes y asignaciones según sus
  permisos específicos.
- `Manager`: hereda los roles operativos y puede aprobar sobrecapacidad.
- Las reglas de registro limitan viajes y modelos relacionados a las compañías
  activas del usuario.

## Pruebas

Las pruebas transaccionales cubren capacidad, clasificación de flota propia y
registro de recursos externos con generación de guías::

    odoo-bin -d <base_datos> -u tms_dispatch --test-enable \
        --test-tags /tms_dispatch --stop-after-init

## Datos de demostración

Incluye chofer y vehículo propios, viajes programado, en ejecución y
completado, paradas, tramos, asignaciones validadas y un plan de despacho.

## Muelles y patio

- Maestro de muelles por instalación, tipo y capacidad simultánea.
- Agenda de citas vinculada al viaje y a una parada.
- Prevención de sobrecupo por intervalos horarios.
- Registro de ingreso, ubicación en patio, paso a muelle, salida y permanencia.
