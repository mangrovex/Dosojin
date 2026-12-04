# -*- coding: utf-8 -*-
from odoo import models, fields, api


class EcuadorProvince(models.Model):
    _name = 'ecuador.province'
    _description = 'Ecuadorian Province'
    _order = 'name'

    name = fields.Char('Province Name', required=True, translate=True)
    code = fields.Char('Code', size=3, required=True)
    full_name = fields.Char('Full Name', translate=True)
    latitude = fields.Float('Latitude', digits=(10, 6))
    longitude = fields.Float('Longitude', digits=(10, 6))
    region = fields.Selection([
        ('costa', 'Costa'),
        ('sierra', 'Sierra'),
        ('amazonia', 'Amazonía'),
        ('insular', 'Insular'),
    ], string='Region')
    color = fields.Char('Map Color', default='#714B67')
    active = fields.Boolean(default=True)

    # Computed fields for statistics
    warehouse_count = fields.Integer(
        'Warehouse Count',
        compute='_compute_logistics_counts',
        store=False
    )
    delivery_count = fields.Integer(
        'Active Deliveries',
        compute='_compute_logistics_counts',
        store=False
    )
    partner_count = fields.Integer(
        'Partner Count',
        compute='_compute_logistics_counts',
        store=False
    )
    picking_ids = fields.One2many(
        'stock.picking',
        'ecuador_province_id',
        string='Deliveries'
    )
    warehouse_ids = fields.One2many(
        'stock.warehouse',
        'ecuador_province_id',
        string='Warehouses'
    )
    partner_ids = fields.One2many(
        'res.partner',
        'ecuador_province_id',
        string='Partners'
    )

    _code_unique = models.UniqueIndex('(code)', 'Province code must be unique!')

    @api.depends('warehouse_ids', 'picking_ids', 'partner_ids')
    def _compute_logistics_counts(self):
        warehouse_counts = dict(self.env['stock.warehouse']._read_group(
            [('ecuador_province_id', 'in', self.ids)],
            ['ecuador_province_id'], ['__count'],
        ))
        delivery_counts = dict(self.env['stock.picking']._read_group(
            [('ecuador_province_id', 'in', self.ids), ('state', 'not in', ['done', 'cancel'])],
            ['ecuador_province_id'], ['__count'],
        ))
        partner_counts = dict(self.env['res.partner']._read_group(
            [('ecuador_province_id', 'in', self.ids)],
            ['ecuador_province_id'], ['__count'],
        ))
        for province in self:
            province.warehouse_count = warehouse_counts.get(province, 0)
            province.delivery_count = delivery_counts.get(province, 0)
            province.partner_count = partner_counts.get(province, 0)

    def action_view_warehouses(self):
        self.ensure_one()
        return {
            'name': f'Warehouses in {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.warehouse',
            'view_mode': 'list,form',
            'domain': [('ecuador_province_id', '=', self.id)],
            'context': {'default_ecuador_province_id': self.id},
        }

    def action_view_deliveries(self):
        self.ensure_one()
        return {
            'name': f'Deliveries to {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('ecuador_province_id', '=', self.id)],
            'context': {'default_ecuador_province_id': self.id},
        }

    def action_view_partners(self):
        self.ensure_one()
        return {
            'name': f'Partners in {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'view_mode': 'list,form',
            'domain': [('ecuador_province_id', '=', self.id)],
            'context': {'default_ecuador_province_id': self.id},
        }

    @api.model
    def get_map_data(self):
        """Return data for the interactive map"""
        states = self.search([])
        data = []
        for state in states:
            data.append({
                'id': state.id,
                'name': state.name,
                'code': state.code,
                'latitude': state.latitude,
                'longitude': state.longitude,
                'region': state.region,
                'warehouse_count': state.warehouse_count,
                'delivery_count': state.delivery_count,
                'partner_count': state.partner_count,
                'color': state.color,
            })
        return data

    @api.model
    def get_dashboard_data(self):
        """Return dashboard statistics"""
        states = self.search([])

        # Get delivery statistics
        Picking = self.env['stock.picking']
        today = fields.Date.today()

        total_deliveries = Picking.search_count([
            ('picking_type_code', '=', 'outgoing')
        ])
        pending_deliveries = Picking.search_count([
            ('picking_type_code', '=', 'outgoing'),
            ('state', 'in', ['assigned', 'confirmed', 'waiting'])
        ])
        completed_today = Picking.search_count([
            ('picking_type_code', '=', 'outgoing'),
            ('state', '=', 'done'),
            ('date_done', '>=', today)
        ])

        # Top states by activity
        top_states = []
        for state in states.sorted(key=lambda s: s.delivery_count, reverse=True)[:5]:
            if state.delivery_count > 0:
                top_states.append({
                    'name': state.name,
                    'code': state.code,
                    'count': state.delivery_count
                })

        # Warehouse count
        warehouse_count = self.env['stock.warehouse'].search_count([])

        return {
            'total_deliveries': total_deliveries,
            'pending_deliveries': pending_deliveries,
            'completed_today': completed_today,
            'warehouse_count': warehouse_count,
            'top_states': top_states,
            'states_data': self.get_map_data(),
        }
