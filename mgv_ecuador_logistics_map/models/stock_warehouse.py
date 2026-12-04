# -*- coding: utf-8 -*-
from odoo import models, fields, api


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    ecuador_province_id = fields.Many2one(
        'ecuador.province',
        string='Ecuadorian Province',
        help='State where this warehouse is located'
    )
    latitude = fields.Float('Latitude', digits=(10, 6))
    longitude = fields.Float('Longitude', digits=(10, 6))
    show_on_map = fields.Boolean('Show on Map', default=True)

    @api.onchange('partner_id')
    def _onchange_partner_ecuador_province(self):
        """Auto-fill state from partner address"""
        if self.partner_id and self.partner_id.ecuador_province_id:
            self.ecuador_province_id = self.partner_id.ecuador_province_id
            if self.partner_id.partner_latitude and self.partner_id.partner_longitude:
                self.latitude = self.partner_id.partner_latitude
                self.longitude = self.partner_id.partner_longitude

    @api.model
    def get_warehouses_map_data(self):
        """Return warehouse data for the map"""
        warehouses = self.search([('show_on_map', '=', True)])
        data = []
        for wh in warehouses:
            data.append({
                'id': wh.id,
                'name': wh.name,
                'code': wh.code,
                'state_id': wh.ecuador_province_id.id if wh.ecuador_province_id else False,
                'state_name': wh.ecuador_province_id.name if wh.ecuador_province_id else '',
                'state_code': wh.ecuador_province_id.code if wh.ecuador_province_id else '',
                'latitude': wh.latitude or (wh.ecuador_province_id.latitude if wh.ecuador_province_id else 0),
                'longitude': wh.longitude or (wh.ecuador_province_id.longitude if wh.ecuador_province_id else 0),
            })
        return data
