# -*- coding: utf-8 -*-
from odoo import models, fields, api


class ResPartner(models.Model):
    _inherit = 'res.partner'

    ecuador_province_id = fields.Many2one(
        'ecuador.province',
        string='Ecuadorian Province',
        help='Ecuadorian province for logistics tracking'
    )

    @api.onchange('state_id')
    def _onchange_state_ecuador(self):
        """Try to match Odoo state with Ecuador province"""
        if self.state_id and self.state_id.country_id.code == 'EC':
            # Try to find matching ecuador.province by name
            ecuador_province = self.env['ecuador.province'].search([
                '|',
                ('name', 'ilike', self.state_id.name),
                ('full_name', 'ilike', self.state_id.name)
            ], limit=1)
            if ecuador_province:
                self.ecuador_province_id = ecuador_province

    @api.model
    def get_partners_by_state(self, state_id=None):
        """Return partner counts by state"""
        domain = [('ecuador_province_id', '!=', False)]
        if state_id:
            domain.append(('ecuador_province_id', '=', state_id))

        grouped_partners = self._read_group(
            domain,
            ['ecuador_province_id'],
            ['__count'],
            order='ecuador_province_id',
        )
        return [{
            'id': province.id,
            'name': province.name,
            'code': province.code,
            'count': count,
        } for province, count in grouped_partners]
