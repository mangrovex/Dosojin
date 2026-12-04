# TMS Demo

Este addon instala el escenario demostrativo integral de Farletza TMS.

Toda la información demo está centralizada en `tms_demo/data`. Durante su
instalación se importa respetando el espacio de XML IDs de cada módulo de
origen, por lo que las referencias entre Core, Carrier, Dispatch, Execution,
Pricing, Freight Audit, Settlement, Tracking, Analytics, API y Portal se
conservan estables.

Además del flujo base, `tms_demo_scenarios.xml` agrega un segundo cliente,
solicitudes API y correo, cotización refrigerada, licitación, viaje con
incidencia y ETA, POD pendiente, auditoría y liquidación de una orden
facturada. Estos registros dan cobertura visual a los estados comerciales,
operativos, de seguimiento y financieros de la solución.
