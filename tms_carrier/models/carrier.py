from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TmsCarrierProfile(models.Model):
    _name = "tms.carrier.profile"
    _description = "Perfil de transportista TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "partner_id"

    partner_id = fields.Many2one("res.partner", required=True, ondelete="cascade", index=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    state = fields.Selection(
        [("draft", "Borrador"), ("review", "En revisión"), ("approved", "Homologado"),
         ("blocked", "Bloqueado"), ("expired", "Vencido")],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    tax_id_verified = fields.Boolean(tracking=True)
    authorized_cargo_modes = fields.Char(help="Códigos separados por coma.")
    document_ids = fields.One2many("tms.carrier.document", "carrier_profile_id")
    vehicle_ids = fields.One2many("tms.carrier.vehicle", "carrier_profile_id")
    driver_ids = fields.One2many("tms.carrier.driver", "carrier_profile_id")
    rating_ids = fields.One2many(
        "tms.carrier.rating", "carrier_profile_id", string="Calificaciones"
    )
    rating = fields.Float(string="Calificación promedio", compute="_compute_rating", store=True)
    active = fields.Boolean(default=True)

    _partner_company_unique = models.Constraint(
        "UNIQUE(partner_id, company_id)",
        "Solo puede existir un perfil del transportista por compañía.",
    )

    @api.depends("rating_ids.score")
    def _compute_rating(self):
        for profile in self:
            profile.rating = (
                sum(profile.rating_ids.mapped("score")) / len(profile.rating_ids)
                if profile.rating_ids else 0
            )

    def _blocking_document(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        return self.document_ids.filtered(
            lambda document: document.required_for_assignment
                             and (document.state != "valid" or (document.expiry_date and document.expiry_date < today))
        )[:1]

    def check_eligible(self, cargo_mode=None):
        self.ensure_one()
        if self.state != "approved" or not self.tax_id_verified:
            raise ValidationError(_("El transportista no está homologado o su RUC no está verificado."))
        blocked = self._blocking_document()
        if blocked:
            raise ValidationError(_("Documento vencido o inválido: %s") % blocked.display_name)
        allowed = {item.strip() for item in (self.authorized_cargo_modes or "").split(",") if item.strip()}
        if cargo_mode and allowed and cargo_mode not in allowed:
            raise ValidationError(_("El transportista no está autorizado para esta modalidad de carga."))
        return True

    def action_approve(self):
        for profile in self:
            if not profile.tax_id_verified:
                raise ValidationError(_("Verifique el RUC antes de homologar."))
            if profile._blocking_document():
                raise ValidationError(_("Existen documentos obligatorios inválidos o vencidos."))
        self.write({"state": "approved"})


class TmsCarrierDocument(models.Model):
    _name = "tms.carrier.document"
    _description = "Documento de transportista TMS"
    _order = "expiry_date, id"

    carrier_profile_id = fields.Many2one("tms.carrier.profile", required=True, ondelete="cascade", index=True)
    document_type = fields.Selection(
        [("permit", "Permiso"), ("policy", "Póliza"), ("registration", "Matrícula"),
         ("license", "Licencia"), ("certificate", "Certificado"), ("other", "Otro")],
        required=True,
    )
    name = fields.Char(required=True)
    attachment_id = fields.Many2one("ir.attachment", required=True, ondelete="restrict")
    issue_date = fields.Date()
    expiry_date = fields.Date(index=True)
    state = fields.Selection(
        [("pending", "Pendiente"), ("valid", "Válido"), ("rejected", "Rechazado"), ("expired", "Vencido")],
        default="pending",
        required=True,
        index=True,
    )
    required_for_assignment = fields.Boolean(default=True)
    company_id = fields.Many2one(related="carrier_profile_id.company_id", store=True, index=True)

    def action_validate(self):
        today = fields.Date.context_today(self)
        for document in self:
            if document.expiry_date and document.expiry_date < today:
                raise ValidationError(_("No se puede validar un documento vencido."))
        self.write({"state": "valid"})


class TmsCarrierVehicle(models.Model):
    _name = "tms.carrier.vehicle"
    _description = "Vehículo habilitado de transportista"
    _order = "vehicle_id"

    carrier_profile_id = fields.Many2one("tms.carrier.profile", required=True, ondelete="cascade", index=True)
    vehicle_id = fields.Many2one("fleet.vehicle", required=True, ondelete="restrict", index=True)
    enabled = fields.Boolean(default=True)
    weight_capacity = fields.Float()
    volume_capacity = fields.Float()
    authorization_expiry = fields.Date(index=True)
    company_id = fields.Many2one(related="carrier_profile_id.company_id", store=True, index=True)

    _vehicle_company_unique = models.Constraint(
        "UNIQUE(vehicle_id, company_id)",
        "El vehículo ya está registrado para un transportista en esta compañía.",
    )

    def check_eligible(self):
        self.ensure_one()
        self.carrier_profile_id.check_eligible()
        if not self.enabled or (
                self.authorization_expiry and self.authorization_expiry < fields.Date.context_today(self)
        ):
            raise ValidationError(_("El vehículo no está habilitado o su autorización venció."))
        return True


class TmsCarrierDriver(models.Model):
    _name = "tms.carrier.driver"
    _description = "Conductor habilitado TMS"
    _order = "name"

    name = fields.Char(required=True)
    carrier_profile_id = fields.Many2one("tms.carrier.profile", ondelete="cascade", index=True)
    employee_id = fields.Many2one("hr.employee", help="Conductor propio.")
    partner_id = fields.Many2one("res.partner", help="Conductor externo.")
    license_number = fields.Char(required=True, index=True)
    license_category = fields.Char()
    license_expiry = fields.Date(required=True, index=True)
    enabled = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )

    _license_company_unique = models.Constraint(
        "UNIQUE(license_number, company_id)",
        "La licencia ya está registrada en esta compañía.",
    )
    _owner_check = models.Constraint(
        "CHECK((employee_id IS NOT NULL) <> (partner_id IS NOT NULL))",
        "El conductor debe relacionarse con un empleado propio o un contacto externo, no ambos.",
    )

    def check_eligible(self):
        self.ensure_one()
        if self.carrier_profile_id:
            self.carrier_profile_id.check_eligible()
        if not self.enabled or self.license_expiry < fields.Date.context_today(self):
            raise ValidationError(_("El conductor no está habilitado o su licencia venció."))
        return True


class TmsCarrierRating(models.Model):
    _name = "tms.carrier.rating"
    _description = "Calificación de transportista TMS"
    _order = "rating_date desc, id desc"

    carrier_profile_id = fields.Many2one("tms.carrier.profile", required=True, ondelete="cascade")
    service_order_id = fields.Many2one("sale.order", ondelete="set null")
    score = fields.Float(required=True)
    rating_date = fields.Date(default=fields.Date.context_today, required=True)
    notes = fields.Text()
    company_id = fields.Many2one(related="carrier_profile_id.company_id", store=True, index=True)

    _score_check = models.Constraint(
        "CHECK(score >= 0 AND score <= 5)",
        "La calificación debe estar entre cero y cinco.",
    )


class TmsTender(models.Model):
    _name = "tms.tender"
    _description = "Licitación TMS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(default="/", required=True, readonly=True, copy=False, index=True)
    service_order_id = fields.Many2one("sale.order", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="service_order_id.company_id", store=True, index=True)
    deadline = fields.Datetime(required=True, tracking=True)
    state = fields.Selection(
        [("draft", "Borrador"), ("sent", "Enviada"), ("offer_received", "Oferta recibida"),
         ("evaluated", "Evaluada"), ("awarded", "Adjudicada"), ("rejected", "Rechazada"),
         ("expired", "Expirada")],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    offer_ids = fields.One2many("tms.tender.offer", "tender_id")
    awarded_offer_id = fields.Many2one("tms.tender.offer", readonly=True, tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", "/") == "/":
                values["name"] = self.env["ir.sequence"].next_by_code("tms.tender") or "/"
        return super().create(vals_list)

    def action_send(self):
        for tender in self:
            if not tender.offer_ids:
                raise ValidationError(_("Invite al menos un transportista."))
            tender.offer_ids.mapped("carrier_profile_id").check_eligible(tender.service_order_id.cargo_mode)
            tender.state = "sent"
            if tender.service_order_id.tms_state == "to_plan":
                tender.service_order_id.action_start_tender()

    def action_evaluate(self):
        for tender in self:
            received = tender.offer_ids.filtered(lambda offer: offer.state == "submitted")
            if not received:
                raise ValidationError(_("No existen ofertas recibidas."))
            received._compute_score()
            tender.state = "evaluated"

    def action_award(self):
        for tender in self:
            offer = tender.awarded_offer_id or tender.offer_ids.filtered(
                lambda item: item.state == "submitted"
            ).sorted("score", reverse=True)[:1]
            if not offer:
                raise ValidationError(_("Seleccione una oferta evaluada."))
            offer.carrier_profile_id.check_eligible(tender.service_order_id.cargo_mode)
            tender.write({"state": "awarded", "awarded_offer_id": offer.id})
            offer.state = "awarded"
            (tender.offer_ids - offer).write({"state": "rejected"})
            tender.service_order_id.action_assign_provider(
                offer.carrier_profile_id,
                agreed_amount=offer.amount,
            )
        return True


class TmsTenderOffer(models.Model):
    _name = "tms.tender.offer"
    _description = "Oferta de licitación TMS"
    _order = "score desc, amount, id"

    tender_id = fields.Many2one("tms.tender", required=True, ondelete="cascade", index=True)
    carrier_profile_id = fields.Many2one("tms.carrier.profile", required=True, index=True)
    amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="tender_id.service_order_id.currency_id", store=True)
    available = fields.Boolean(default=True)
    response_datetime = fields.Datetime()
    vehicle_id = fields.Many2one("tms.carrier.vehicle")
    driver_id = fields.Many2one("tms.carrier.driver")
    compliance_score = fields.Float(default=5)
    response_score = fields.Float(default=5)
    incident_score = fields.Float(default=5)
    score = fields.Float(compute="_compute_score", store=True)
    state = fields.Selection(
        [("invited", "Invitada"), ("submitted", "Presentada"), ("awarded", "Adjudicada"),
         ("rejected", "Rechazada"), ("expired", "Expirada")],
        default="invited",
        required=True,
        index=True,
    )
    company_id = fields.Many2one(related="tender_id.company_id", store=True, index=True)

    _carrier_tender_unique = models.Constraint(
        "UNIQUE(tender_id, carrier_profile_id)",
        "El transportista solo puede presentar una oferta por licitación.",
    )

    @api.depends("amount", "available", "carrier_profile_id.rating", "compliance_score", "response_score",
                 "incident_score")
    def _compute_score(self):
        for offer in self:
            price_score = 5 if offer.amount <= offer.tender_id.service_order_id.estimated_cost else 3
            offer.score = (
                                  price_score + (5 if offer.available else 0) + offer.carrier_profile_id.rating
                                  + offer.compliance_score + offer.response_score + offer.incident_score
                          ) / 6

    def action_submit(self):
        for offer in self:
            offer.carrier_profile_id.check_eligible(offer.tender_id.service_order_id.cargo_mode)
            if offer.vehicle_id:
                offer.vehicle_id.check_eligible()
            if offer.driver_id:
                offer.driver_id.check_eligible()
            offer.write({"state": "submitted", "response_datetime": fields.Datetime.now()})
            offer.tender_id.state = "offer_received"
