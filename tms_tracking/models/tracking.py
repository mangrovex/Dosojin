import secrets

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TmsServiceOrder(models.Model):
    _inherit = "sale.order"

    event_ids = fields.One2many("tms.event", "service_order_id", string="Eventos")
    last_event_id = fields.Many2one("tms.event", compute="_compute_tracking", store=True)
    last_event_at = fields.Datetime(compute="_compute_tracking", store=True, index=True)
    tracking_eta = fields.Datetime(tracking=True)
    tracking_delay_minutes = fields.Integer(compute="_compute_tracking", store=True)
    tracking_token = fields.Char(
        default=lambda self: secrets.token_urlsafe(24),
        copy=False,
        readonly=True,
        index=True,
    )
    gps_position_ids = fields.One2many("tms.gps.position", "service_order_id")
    eta_snapshot_ids = fields.One2many("tms.eta.snapshot", "service_order_id")
    delay_alert_ids = fields.One2many("tms.delay.alert", "service_order_id")
    last_gps_position_id = fields.Many2one(
        "tms.gps.position", compute="_compute_last_gps_position"
    )

    _tracking_token_unique = models.Constraint(
        "UNIQUE(tracking_token)",
        "El enlace público de seguimiento debe ser único.",
    )

    @api.depends("event_ids.actual_datetime", "event_ids.event_type_id", "planned_end", "tracking_eta")
    def _compute_tracking(self):
        for order in self:
            last_event = order.event_ids.sorted(
                lambda event: (event.actual_datetime, event.id), reverse=True
            )[:1]
            order.last_event_id = last_event
            order.last_event_at = last_event.actual_datetime
            eta = order.tracking_eta or order.planned_end
            order.tracking_delay_minutes = (
                max(int((eta - order.planned_end).total_seconds() / 60), 0)
                if eta and order.planned_end else 0
            )

    def tracking_payload(self):
        self.ensure_one()
        last_position = self.last_gps_position_id
        return {
            "order": self.name,
            "state": self.state,
            "eta": fields.Datetime.to_string(self.tracking_eta or self.planned_end),
            "delay_minutes": self.tracking_delay_minutes,
            "last_position": last_position and {
                "datetime": fields.Datetime.to_string(last_position.recorded_at),
                "latitude": last_position.latitude,
                "longitude": last_position.longitude,
                "speed": last_position.speed,
            } or None,
            "events": [{
                "code": event.event_type_id.code,
                "name": event.event_type_id.name,
                "datetime": fields.Datetime.to_string(event.actual_datetime),
                "latitude": event.latitude,
                "longitude": event.longitude,
                "source": event.source,
            } for event in self.event_ids.sorted("actual_datetime")],
        }

    @api.depends("gps_position_ids.recorded_at")
    def _compute_last_gps_position(self):
        for order in self:
            order.last_gps_position_id = order.gps_position_ids.sorted(
                lambda position: (position.recorded_at, position.id), reverse=True
            )[:1]

    def action_regenerate_tracking_token(self):
        for order in self:
            order.tracking_token = secrets.token_urlsafe(24)

    def action_snapshot_eta(self):
        snapshots = self.env["tms.eta.snapshot"]
        for order in self:
            eta = order.tracking_eta or order.planned_end
            if not eta:
                raise ValidationError(_("Defina una ETA antes de crear la instantánea."))
            snapshots |= snapshots.create({
                "service_order_id": order.id,
                "eta": eta,
                "source": "manual",
            })
        return snapshots


class TmsGpsPosition(models.Model):
    _name = "tms.gps.position"
    _description = "Posición GPS TMS"
    _order = "recorded_at desc, id desc"

    service_order_id = fields.Many2one(
        "sale.order", required=True, ondelete="cascade", index=True
    )
    trip_id = fields.Many2one("tms.trip", ondelete="cascade", index=True)
    recorded_at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    latitude = fields.Float(required=True, digits=(10, 7))
    longitude = fields.Float(required=True, digits=(10, 7))
    speed = fields.Float(help="Velocidad reportada en km/h.")
    heading = fields.Float(help="Rumbo reportado en grados.")
    accuracy = fields.Float(help="Precisión reportada en metros.")
    source = fields.Selection(
        [("device", "Dispositivo"), ("driver", "Conductor"), ("api", "API"), ("manual", "Manual")],
        default="manual", required=True, index=True,
    )
    device_reference = fields.Char(index=True)
    company_id = fields.Many2one(related="service_order_id.company_id", store=True, index=True)

    @api.constrains("latitude", "longitude")
    def _check_coordinates(self):
        for position in self:
            if not -90 <= position.latitude <= 90 or not -180 <= position.longitude <= 180:
                raise ValidationError(_("Las coordenadas GPS no son válidas."))


class TmsEtaSnapshot(models.Model):
    _name = "tms.eta.snapshot"
    _description = "Instantánea de ETA TMS"
    _order = "calculated_at desc, id desc"

    service_order_id = fields.Many2one(
        "sale.order", required=True, ondelete="cascade", index=True
    )
    eta = fields.Datetime(required=True, index=True)
    calculated_at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    source = fields.Selection(
        [("manual", "Manual"), ("gps", "GPS"), ("route", "Ruta"), ("api", "API")],
        default="manual", required=True,
    )
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    remaining_distance = fields.Float(help="Distancia restante estimada en km.")
    company_id = fields.Many2one(related="service_order_id.company_id", store=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        snapshots = super().create(vals_list)
        for snapshot in snapshots:
            snapshot.service_order_id.tracking_eta = snapshot.eta
            if snapshot.service_order_id.tracking_delay_minutes:
                self.env["tms.delay.alert"]._upsert_for_order(snapshot.service_order_id)
        return snapshots


class TmsDelayAlert(models.Model):
    _name = "tms.delay.alert"
    _description = "Alerta de demora TMS"
    _inherit = ["mail.thread"]
    _order = "detected_at desc, id desc"

    service_order_id = fields.Many2one(
        "sale.order", required=True, ondelete="cascade", index=True
    )
    detected_at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    delay_minutes = fields.Integer(required=True)
    severity = fields.Selection(
        [("warning", "Advertencia"), ("critical", "Crítica")],
        required=True, index=True,
    )
    state = fields.Selection(
        [("open", "Abierta"), ("acknowledged", "Reconocida"), ("resolved", "Resuelta")],
        default="open", required=True, tracking=True, index=True,
    )
    company_id = fields.Many2one(related="service_order_id.company_id", store=True, index=True)

    @api.model
    def _upsert_for_order(self, order):
        delay = order.tracking_delay_minutes
        if delay <= 0:
            return self.browse()
        alert = self.search([
            ("service_order_id", "=", order.id), ("state", "in", ("open", "acknowledged"))
        ], limit=1)
        values = {"delay_minutes": delay, "severity": "critical" if delay >= 120 else "warning"}
        if alert:
            alert.write(values)
            return alert
        values["service_order_id"] = order.id
        return self.create(values)

    def action_acknowledge(self):
        self.filtered(lambda alert: alert.state == "open").write({"state": "acknowledged"})

    def action_resolve(self):
        self.filtered(lambda alert: alert.state != "resolved").write({"state": "resolved"})
