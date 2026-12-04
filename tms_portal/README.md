# TMS Portal

Portal web de autoservicio para clientes y transportistas de Farletza TMS.
Expone únicamente los registros vinculados al contacto autenticado y conserva
la trazabilidad de cada respuesta operativa.

## Experiencia del cliente

- Panel principal TMS dentro del portal de Odoo.
- Creación de solicitudes de servicio.
- Consulta del detalle de solicitudes y órdenes autorizadas.
- Seguimiento del avance operativo y estados publicados.

## Experiencia del transportista

- Consulta y respuesta de licitaciones.
- Consulta de órdenes de servicio asignadas.
- Aceptación, rechazo o solicitud de cambios.
- Registro de orden de trabajo.
- Asignación de vehículo y conductor homologados.
- Carga y envío progresivo de documentos.
- Inicio y finalización del servicio con información de entrega.

## Seguridad

Todas las rutas requieren `auth="user"`. Los controladores validan que el
registro pertenezca al cliente o transportista asociado al usuario portal; no
se autoriza por conocer el identificador de la URL. Las operaciones de escritura
usan `POST` y protección CSRF. Los adjuntos siguen las mismas comprobaciones de
propiedad y compañía.

## Integración

Depende de `tms_tracking`, `tms_carrier`, `tms_settlement`, `portal` y
`website`. Extiende `res.partner` con los vínculos necesarios para determinar
el rol y el alcance del usuario.

## Configuración

1. Crear o habilitar el usuario portal desde el contacto correspondiente.
2. Vincular correctamente el contacto con el cliente o perfil transportista.
3. Verificar compañías permitidas, correo y documentos de homologación.
4. Probar el flujo con un usuario portal real antes de publicar el sitio.

## Instalación y pruebas

Comandos de referencia::

    odoo-bin -d <base_datos> -u tms_portal --stop-after-init
    odoo-bin -d <base_datos> -u tms_portal --test-enable \
        --test-tags /tms_portal --stop-after-init

## Datos de demostración

El usuario ``transportista.demo@farletza.local`` con contraseña ``demo`` está
vinculado al proveedor externo y permite revisar el flujo del portal. Estas
credenciales son exclusivamente demostrativas.
