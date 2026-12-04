# -*- coding: utf-8 -*-
from base64 import b64decode, b64encode

from odoo import api, fields, models
from odoo.tools.binary import BinaryBytes


class ResConfigSettings(models.TransientModel):
    """Inherits 'res.config.settings' to add fields for customize login page."""
    _inherit = 'res.config.settings'

    orientation = fields.Selection(selection=[('default', 'Default'),
                                              ('left', 'Left'),
                                              ('middle', 'Middle'),
                                              ('right', 'Right')],
                                   string="Orientation",
                                   help="Type of login page visibility",
                                   config_parameter="web_login_styles.orientation")
    background = fields.Selection(selection=[('color', 'Color Picker'),
                                             ('image', 'Image'),
                                             ('url', 'URL')],
                                  string="Background",
                                  help="Background of the login page",
                                  config_parameter="web_login_styles.background")
    image = fields.Binary(string="Image", help="Select background image "
                                               "of login page")
    url = fields.Char(string="URL", help="Select and url of image",
                      config_parameter="web_login_styles.url")
    color = fields.Char(string="Color", help="Set a colour for background "
                                             "of login page",
                        config_parameter="web_login_styles.color")

    @api.model
    def get_values(self):
        """
        Retrieve configuration values for the login page customization.

        This method extends the default `get_values` to fetch the stored
        login background image from system parameters and populate the
        settings form accordingly.

        :return: Dictionary of configuration values
        :rtype: dict
        """
        res = super(ResConfigSettings, self).get_values()
        params = self.env['ir.config_parameter'].sudo()
        image = params.get_str('web_login_styles.image')
        res.update(image=BinaryBytes(b64decode(image)) if image else False)
        return res

    def set_values(self):
        """
        Save configuration values for the login page customization.

        This method extends the default `set_values` to persist the selected
        login background image into system parameters.
        """
        super(ResConfigSettings, self).set_values()
        params = self.env['ir.config_parameter'].sudo()
        params.set_str('web_login_styles.image', b64encode(bytes(self.image)).decode() if self.image else False)

    @api.onchange('orientation')
    def onchange_orientation(self):
        """
        Reset background customization fields when default orientation is selected.

        When the orientation is set to 'default', this method clears all
        background-related fields to hide customization options and ensure
        the standard login page layout is used.
        """
        if self.orientation == 'default':
            self.background = False
            self.color = False
            self.image = False
            self.url = False
