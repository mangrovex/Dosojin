# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class LogisticsMapController(http.Controller):

    @http.route('/ecuador_logistics/map_data', type='jsonrpc', auth='user')
    def get_map_data(self):
        """Get all data needed for the map"""
        EcuadorProvince = request.env['ecuador.province']
        return EcuadorProvince.get_dashboard_data()

    @http.route('/ecuador_logistics/warehouses', type='jsonrpc', auth='user')
    def get_warehouses(self):
        """Get warehouse locations"""
        Warehouse = request.env['stock.warehouse']
        return Warehouse.get_warehouses_map_data()

    @http.route('/ecuador_logistics/deliveries', type='jsonrpc', auth='user')
    def get_deliveries(self, state_id=None, date_from=None, date_to=None):
        """Get deliveries data"""
        Picking = request.env['stock.picking']
        return Picking.get_deliveries_map_data(state_id, date_from, date_to)

    @http.route('/ecuador_logistics/province_counts', type='jsonrpc', auth='user')
    def get_province_counts(self):
        """Get delivery counts per state"""
        Picking = request.env['stock.picking']
        return Picking.get_state_delivery_counts()

    @http.route('/ecuador_logistics/partners_by_province', type='jsonrpc', auth='user')
    def get_partners_by_province(self, state_id=None):
        """Get partner distribution by state"""
        Partner = request.env['res.partner']
        return Partner.get_partners_by_state(state_id)
