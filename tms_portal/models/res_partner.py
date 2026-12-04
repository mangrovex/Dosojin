"""Modelos de res partner para el addon tms_portal."""

from odoo import fields, models


class ResPartner(models.Model):
    """Extiende el modelo Odoo ``res.partner``."""
    _inherit = "res.partner"

    tms_portal_show_orders = fields.Boolean(
        default=True,
        help="Permite que el cliente vea sus órdenes de transporte en el portal.",
    )
    tms_portal_show_requests = fields.Boolean(
        default=False,
        help="Permite que el cliente vea solicitudes asociadas a sus clientes.",
    )
    tms_portal_show_quotations = fields.Boolean(
        default=False,
        help="Permite que el cliente vea cotizaciones en el portal.",
    )
    tms_portal_show_milestones = fields.Boolean(
        default=True,
        help="Permite que el cliente vea hitos publicados de la orden.",
    )
    tms_portal_show_documents = fields.Boolean(
        default=True,
        help="Permite publicar documentos de clientes no sensibles en portal.",
    )
    tms_portal_show_internal_documents = fields.Boolean(
        default=False,
        help="Permite publicar documentos internos no asociados a una exigencia de la orden.",
    )
    tms_portal_show_pod = fields.Boolean(
        default=True,
        help="Permite mostrar POD si existe en la orden.",
    )
    tms_portal_show_events = fields.Boolean(
        default=False,
        help="Permite mostrar eventos de seguimiento en portal.",
    )
    tms_portal_show_incidents = fields.Boolean(
        default=False,
        help="Permite mostrar incidencias en portal.",
    )
    tms_portal_show_invoices = fields.Boolean(
        default=False,
        help="Permite publicar facturas relacionadas con la orden.",
    )

    def get_tms_portal_visibility(self):
        """Obtiene tms portal visibility.

        Returns:
            object: Resultado producido por la operación.
        """
        self.ensure_one()
        return {
            "orders": self.tms_portal_show_orders,
            "requests": self.tms_portal_show_requests,
            "quotations": self.tms_portal_show_quotations,
            "milestones": self.tms_portal_show_milestones,
            "documents": self.tms_portal_show_documents,
            "internal_documents": self.tms_portal_show_internal_documents,
            "pod": self.tms_portal_show_pod,
            "events": self.tms_portal_show_events,
            "incidents": self.tms_portal_show_incidents,
            "invoices": self.tms_portal_show_invoices,
        }
