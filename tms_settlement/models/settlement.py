from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TmsSettlement(models.Model):
    _name = "tms.settlement"
    _description = "Liquidación TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(default="/", required=True, readonly=True, copy=False, index=True)
    service_order_id = fields.Many2one("sale.order", required=True, ondelete="restrict", index=True)
    trip_id = fields.Many2one("tms.trip", required=True, ondelete="restrict", index=True)
    carrier_id = fields.Many2one("tms.carrier.profile", required=True, check_company=True)
    freight_audit_id = fields.Many2one("tms.freight.audit", required=True, ondelete="restrict")
    purchase_order_id = fields.Many2one("purchase.order", check_company=True, readonly=True)
    vendor_bill_id = fields.Many2one("account.move", check_company=True, readonly=True)
    payment_id = fields.Many2one("account.payment", check_company=True, readonly=True)
    analytic_account_id = fields.Many2one("account.analytic.account", check_company=True)
    currency_id = fields.Many2one(related="service_order_id.currency_id", store=True)
    line_ids = fields.One2many("tms.settlement.line", "settlement_id")
    gross_amount = fields.Monetary(compute="_compute_totals", store=True, currency_field="currency_id")
    deduction_amount = fields.Monetary(compute="_compute_totals", store=True, currency_field="currency_id")
    amount_total = fields.Monetary(compute="_compute_totals", store=True, currency_field="currency_id")
    state = fields.Selection(
        [("draft", "Borrador"), ("review", "En revisión"), ("approved", "Aprobada"),
         ("purchase_created", "Compra creada"), ("billed", "Facturada"),
         ("paid", "Pagada"), ("cancelled", "Cancelada")],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(related="service_order_id.company_id", store=True, index=True)

    _service_order_unique = models.Constraint(
        "UNIQUE(service_order_id)",
        "Ya existe una liquidación para esta orden de servicio.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = self.env["ir.sequence"].next_by_code("tms.settlement") or "/"
        return super().create(vals_list)

    @api.depends("line_ids.amount", "line_ids.effect")
    def _compute_totals(self):
        for settlement in self:
            additions = sum(settlement.line_ids.filtered(lambda line: line.effect == "addition").mapped("amount"))
            deductions = sum(settlement.line_ids.filtered(lambda line: line.effect == "deduction").mapped("amount"))
            settlement.gross_amount = additions
            settlement.deduction_amount = deductions
            settlement.amount_total = additions - deductions

    def action_approve(self):
        for settlement in self:
            if settlement.freight_audit_id.state != "approved":
                raise ValidationError(_("La auditoría de flete debe estar aprobada."))
            if settlement.amount_total < 0:
                raise ValidationError(_("La liquidación no puede tener un total negativo."))
            settlement.state = "approved"

    def action_mark_purchase_created(self):
        for settlement in self:
            if settlement.state != "approved" or not settlement.purchase_order_id:
                raise UserError(_("Vincule una orden de compra creada mediante el flujo estándar de Odoo."))
            settlement.state = "purchase_created"

    def action_mark_billed(self):
        for settlement in self:
            bill = settlement.vendor_bill_id
            if settlement.state != "purchase_created" or not bill or bill.move_type != "in_invoice":
                raise UserError(_("Vincule una factura de proveedor válida."))
            settlement.state = "billed"
            settlement.service_order_id.write({"actual_cost": settlement.amount_total})
            if settlement.service_order_id.tms_state == "invoiced":
                settlement.service_order_id.action_settle()


class TmsSettlementLine(models.Model):
    _name = "tms.settlement.line"
    _description = "Línea de liquidación TMS"
    _order = "settlement_id, sequence, id"

    settlement_id = fields.Many2one("tms.settlement", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    concept_type = fields.Selection(
        [("contracted", "Valor contratado"), ("advance", "Anticipo"), ("fuel", "Combustible"),
         ("toll", "Peaje"), ("allowance", "Viático"), ("helper", "Ayudante"),
         ("custody", "Custodia"), ("waiting", "Espera"), ("overnight", "Pernoctación"),
         ("penalty", "Penalidad"), ("damage", "Daño"), ("discount", "Descuento"),
         ("withholding", "Retención"), ("other", "Otro")],
        required=True,
    )
    name = fields.Char(required=True)
    effect = fields.Selection(
        [("addition", "Suma"), ("deduction", "Resta")], required=True, default="addition"
    )
    amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="settlement_id.currency_id", store=True)
    evidence_attachment_id = fields.Many2one("ir.attachment")
    approved = fields.Boolean()
    company_id = fields.Many2one(related="settlement_id.company_id", store=True, index=True)


class TmsCarrierServiceOrder(models.Model):
    _inherit = "tms.carrier.service.order"

    execution_freight_audit_id = fields.Many2one(
        "tms.freight.audit",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )
    execution_settlement_id = fields.Many2one(
        "tms.settlement",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    def _after_provider_service_completed(self):
        result = super()._after_provider_service_completed()
        for provider_order in self:
            if provider_order.execution_settlement_id:
                continue
            service_order = provider_order.service_order_id
            trip = provider_order.resource_assignment_id.trip_id
            agreed_amount = provider_order.agreed_amount or service_order.estimated_cost
            # Creación técnica acotada al cierre validado del servicio. El expediente
            # queda en revisión y no contabiliza documentos automáticamente.
            audit = self.env["tms.freight.audit"].sudo().create(
                {
                    "service_order_id": service_order.id,
                    "trip_id": trip.id,
                    "carrier_id": provider_order.carrier_profile_id.id,
                    "pod_id": provider_order.completion_pod_id.id,
                    "contractual_amount": agreed_amount,
                    "approved_amount": agreed_amount,
                    "executed_amount": agreed_amount,
                }
            )
            settlement = self.env["tms.settlement"].sudo().create(
                {
                    "service_order_id": service_order.id,
                    "trip_id": trip.id,
                    "carrier_id": provider_order.carrier_profile_id.id,
                    "freight_audit_id": audit.id,
                    "state": "review",
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "concept_type": "contracted",
                                "name": _("Servicio contratado %s")
                                        % service_order.name,
                                "effect": "addition",
                                "amount": agreed_amount,
                            },
                        )
                    ],
                }
            )
            provider_order.sudo().write(
                {
                    "execution_freight_audit_id": audit.id,
                    "execution_settlement_id": settlement.id,
                }
            )
            settlement.sudo().message_post(
                body=_(
                    "Liquidación generada por finalización del servicio %(service)s.",
                    service=service_order.name,
                ),
                partner_ids=provider_order.provider_id.ids,
            )
            finance_users = self.env.ref(
                "tms_core.tms_group_settlement"
            ).user_ids.filtered(
                lambda user: provider_order.company_id in user.company_ids
            )
            for user in finance_users:
                settlement.sudo().activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=user.id,
                    summary=_("Revisar liquidación de servicio finalizado"),
                )
            service_order.sudo().message_post(
                body=_(
                    "Servicio 100%% atendido. Se generó la liquidación %(settlement)s "
                    "y queda habilitada la prefacturación del cliente.",
                    settlement=settlement.name,
                )
            )
            if service_order.account_manager_id:
                service_order.sudo().activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=service_order.account_manager_id.id,
                    summary=_("Preparar prefacturación del servicio"),
                    note=_(
                        "El servicio está completo y la liquidación %s fue generada.",
                        settlement.name,
                    ),
                )
        return result
