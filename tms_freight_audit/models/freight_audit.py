from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsFreightAudit(models.Model):
    _name = "tms.freight.audit"
    _description = "Auditoría de flete TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="/", readonly=True, copy=False, index=True)
    service_order_id = fields.Many2one("sale.order", required=True, ondelete="restrict", index=True)
    trip_id = fields.Many2one("tms.trip", required=True, ondelete="restrict", index=True)
    carrier_id = fields.Many2one("tms.carrier.profile", required=True, check_company=True)
    quote_option_id = fields.Many2one("tms.quote.option")
    purchase_order_id = fields.Many2one("purchase.order", check_company=True)
    vendor_bill_id = fields.Many2one(
        "account.move", domain="[('move_type', '=', 'in_invoice')]", check_company=True, tracking=True
    )
    pod_id = fields.Many2one("tms.pod")
    contractual_amount = fields.Monetary(currency_field="currency_id")
    approved_amount = fields.Monetary(currency_field="currency_id")
    executed_amount = fields.Monetary(currency_field="currency_id")
    invoiced_amount = fields.Monetary(currency_field="currency_id")
    difference_amount = fields.Monetary(
        compute="_compute_difference", store=True, currency_field="currency_id"
    )
    tolerance_amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="service_order_id.currency_id", store=True)
    line_ids = fields.One2many("tms.freight.audit.line", "audit_id")
    discrepancy_ids = fields.One2many("tms.freight.discrepancy", "audit_id")
    material_discrepancy_count = fields.Integer(compute="_compute_discrepancies", store=True)
    state = fields.Selection(
        [("draft", "Borrador"), ("matched", "Conciliado"), ("within_tolerance", "En tolerancia"),
         ("review_required", "Requiere revisión"), ("rejected", "Rechazado"),
         ("approved", "Aprobado"), ("posted", "Contabilizado")],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    approved_by_id = fields.Many2one("res.users", readonly=True)
    approved_at = fields.Datetime(readonly=True)
    company_id = fields.Many2one(related="service_order_id.company_id", store=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = self.env["ir.sequence"].next_by_code("tms.freight.audit") or "/"
        return super().create(vals_list)

    @api.depends("invoiced_amount", "approved_amount")
    def _compute_difference(self):
        for audit in self:
            audit.difference_amount = audit.invoiced_amount - audit.approved_amount

    @api.depends("discrepancy_ids.material", "discrepancy_ids.state")
    def _compute_discrepancies(self):
        for audit in self:
            audit.material_discrepancy_count = len(
                audit.discrepancy_ids.filtered(lambda item: item.material and item.state == "open")
            )

    def action_run_audit(self):
        for audit in self:
            previous_open = audit.discrepancy_ids.filtered(lambda item: item.state == "open")
            previous_open.write({
                "state": "resolved",
                "resolution": _("Cerrada automáticamente por una nueva ejecución de auditoría."),
            })
            if not audit.pod_id or audit.pod_id.state != "validated":
                audit._create_discrepancy("missing_pod", _("Falta POD validado."), 0, True)
            if audit.vendor_bill_id:
                audit.invoiced_amount = audit.vendor_bill_id.amount_total
                duplicate_domain = [
                    ("id", "!=", audit.vendor_bill_id.id),
                    ("move_type", "=", "in_invoice"),
                    ("partner_id", "=", audit.vendor_bill_id.partner_id.id),
                    ("ref", "=", audit.vendor_bill_id.ref),
                    ("state", "!=", "cancel"),
                ]
                if audit.vendor_bill_id.ref and self.env["account.move"].search_count(duplicate_domain):
                    audit._create_discrepancy(
                        "duplicate_invoice", _("Posible factura duplicada."), audit.invoiced_amount, True
                    )
            if audit.vendor_bill_id and abs(audit.difference_amount) > audit.tolerance_amount:
                audit._create_discrepancy(
                    "above_approved", _("Valor superior al aprobado."),
                    audit.difference_amount, True,
                )
            audit.state = (
                "review_required" if audit.material_discrepancy_count
                else "within_tolerance" if audit.difference_amount
                else "matched"
            )
        return True

    def _create_discrepancy(self, discrepancy_type, description, amount, material):
        self.ensure_one()
        return self.env["tms.freight.discrepancy"].create({
            "audit_id": self.id,
            "discrepancy_type": discrepancy_type,
            "description": description,
            "difference_amount": amount,
            "material": material,
        })

    def action_approve(self):
        for audit in self:
            if audit.material_discrepancy_count and not self.env.user.has_group(
                    "tms_core.tms_group_manager"
            ):
                raise UserError(_("Las discrepancias materiales requieren aprobación gerencial."))
            audit.write({
                "state": "approved",
                "approved_by_id": self.env.user.id,
                "approved_at": fields.Datetime.now(),
            })


class TmsFreightAuditLine(models.Model):
    _name = "tms.freight.audit.line"
    _description = "Línea de auditoría de flete TMS"
    _order = "audit_id, sequence, id"

    audit_id = fields.Many2one("tms.freight.audit", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    concept = fields.Char(required=True)
    contractual_amount = fields.Monetary(currency_field="currency_id")
    approved_amount = fields.Monetary(currency_field="currency_id")
    invoiced_amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="audit_id.currency_id", store=True)
    authorized = fields.Boolean()
    evidence_attachment_id = fields.Many2one("ir.attachment")


class TmsFreightDiscrepancy(models.Model):
    _name = "tms.freight.discrepancy"
    _description = "Discrepancia de flete TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "material desc, create_date desc"

    audit_id = fields.Many2one("tms.freight.audit", required=True, ondelete="cascade", index=True)
    discrepancy_type = fields.Selection(
        [("incorrect_rate", "Tarifa incorrecta"), ("unauthorized_surcharge", "Recargo no autorizado"),
         ("duplicate_toll", "Peaje duplicado"), ("unsupported_waiting", "Espera sin evidencia"),
         ("incorrect_route", "Ruta incorrecta"), ("different_vehicle", "Vehículo diferente"),
         ("duplicate_trip", "Viaje duplicado"), ("duplicate_invoice", "Factura duplicada"),
         ("incorrect_currency", "Moneda incorrecta"), ("incorrect_tax", "Impuesto incorrecto"),
         ("cancelled_service", "Servicio cancelado facturado"), ("missing_pod", "Falta POD"),
         ("quantity_difference", "Diferencia de cantidad"),
         ("above_approved", "Valor superior al aprobado")],
        required=True,
        index=True,
    )
    description = fields.Text(required=True)
    difference_amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="audit_id.currency_id", store=True)
    material = fields.Boolean(default=True, index=True)
    state = fields.Selection(
        [("open", "Abierta"), ("accepted", "Aceptada"), ("rejected", "Rechazada"),
         ("resolved", "Resuelta")],
        default="open",
        tracking=True,
        index=True,
    )
    resolution = fields.Text()
    company_id = fields.Many2one(related="audit_id.company_id", store=True, index=True)

    def action_resolve(self):
        for discrepancy in self:
            if not discrepancy.resolution:
                raise ValidationError(_("Registre la resolución de la discrepancia."))
        self.write({"state": "resolved"})
