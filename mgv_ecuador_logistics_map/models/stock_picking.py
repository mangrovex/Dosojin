# -*- coding: utf-8 -*-
from odoo import models, fields, api


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    ecuador_province_id = fields.Many2one(
        'ecuador.province',
        string='Destination State',
        compute='_compute_ecuador_province',
        store=True,
        help='Ecuadorian province of the delivery destination'
    )
    origin_state_id = fields.Many2one(
        'ecuador.province',
        string='Origin State',
        compute='_compute_ecuador_province',
        store=True,
        help='Ecuadorian province of the origin location'
    )

    @api.depends(
        'partner_id.ecuador_province_id',
        'picking_type_id.warehouse_id.ecuador_province_id',
    )
    def _compute_ecuador_province(self):
        for picking in self:
            # Destination state from partner
            if picking.partner_id and picking.partner_id.ecuador_province_id:
                picking.ecuador_province_id = picking.partner_id.ecuador_province_id
            else:
                picking.ecuador_province_id = False

            # Origin state from warehouse
            if picking.picking_type_id and picking.picking_type_id.warehouse_id:
                warehouse = picking.picking_type_id.warehouse_id
                if warehouse.ecuador_province_id:
                    picking.origin_state_id = warehouse.ecuador_province_id
                else:
                    picking.origin_state_id = False
            else:
                picking.origin_state_id = False

    @api.model
    def get_deliveries_map_data(self, state_id=None, date_from=None, date_to=None):
        """Return delivery data for the map"""
        domain = [('picking_type_code', '=', 'outgoing')]

        if state_id:
            domain.append(('ecuador_province_id', '=', state_id))
        if date_from:
            domain.append(('scheduled_date', '>=', date_from))
        if date_to:
            domain.append(('scheduled_date', '<=', date_to))

        pickings = self.search(domain, limit=500)
        data = []
        for pick in pickings:
            data.append({
                'id': pick.id,
                'name': pick.name,
                'partner': pick.partner_id.name if pick.partner_id else '',
                'state': pick.state,
                'state_id': pick.ecuador_province_id.id if pick.ecuador_province_id else False,
                'state_name': pick.ecuador_province_id.name if pick.ecuador_province_id else '',
                'state_code': pick.ecuador_province_id.code if pick.ecuador_province_id else '',
                'origin_state_id': pick.origin_state_id.id if pick.origin_state_id else False,
                'origin_state_name': pick.origin_state_id.name if pick.origin_state_id else '',
                'scheduled_date': pick.scheduled_date.isoformat() if pick.scheduled_date else '',
            })
        return data

    @api.model
    def get_state_delivery_counts(self):
        """Return delivery counts per state for heatmap"""
        # picking_type_code is a related field on stock.picking (not a column),
        # so we JOIN against stock_picking_type to filter outgoing deliveries.
        self.env.cr.execute("""
            SELECT
                ms.id,
                ms.code,
                ms.name,
                COUNT(sp.id) AS total,
                COUNT(CASE WHEN sp.state IN ('assigned', 'confirmed', 'waiting') THEN 1 END) AS pending,
                COUNT(CASE WHEN sp.state = 'done' THEN 1 END) AS done
            FROM ecuador_province ms
            LEFT JOIN stock_picking sp
                   ON sp.ecuador_province_id = ms.id
            LEFT JOIN stock_picking_type spt
                   ON spt.id = sp.picking_type_id
            WHERE sp.id IS NULL OR spt.code = 'outgoing'
            GROUP BY ms.id, ms.code, ms.name
            ORDER BY total DESC
        """)
        return self.env.cr.dictfetchall()

    @api.model
    def get_recent_activity(self, limit=10):
        """Return recent delivery activity for timeline"""
        pickings = self.search([
            ('picking_type_code', '=', 'outgoing'),
            ('state', 'in', ['done', 'assigned', 'confirmed'])
        ], order='write_date desc', limit=limit)

        state_labels = {
            'done': 'Completado',
            'assigned': 'Asignado',
            'confirmed': 'Confirmado',
            'waiting': 'Esperando',
            'draft': 'Borrador',
            'cancel': 'Cancelado',
        }

        data = []
        for pick in pickings:
            data.append({
                'id': pick.id,
                'name': pick.name,
                'state': pick.state,
                'state_label': state_labels.get(pick.state, pick.state),
                'partner_name': pick.partner_id.name if pick.partner_id else '',
                'date': pick.write_date.strftime('%d/%m/%Y %H:%M') if pick.write_date else '',
            })
        return data

    @api.model
    def get_delivery_timeline(self, days=7):
        """Return delivery counts for the last N days"""
        from datetime import timedelta

        today = fields.Date.context_today(self)
        start_date = today - timedelta(days=days - 1)
        end_date = today + timedelta(days=1)
        counts_by_date = dict(self._read_group(
            [
                ('picking_type_code', '=', 'outgoing'),
                ('state', '=', 'done'),
                ('date_done', '>=', fields.Datetime.to_datetime(start_date)),
                ('date_done', '<', fields.Datetime.to_datetime(end_date)),
            ],
            ['date_done:day'],
            ['__count'],
        )) if days > 0 else {}
        return [
            {
                'date': day.isoformat(),
                'count': counts_by_date.get(day, 0),
            }
            for day in (
                start_date + timedelta(days=offset)
                for offset in range(days)
            )
        ]
