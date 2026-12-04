# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Gee Paul Joby (<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import odoo.tests
from odoo.tests import common
from odoo.tools.binary import BinaryBytes


class TestResConfigSettings(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super(TestResConfigSettings, cls).setUpClass()
        cls.settings = cls.env['res.config.settings'].create({
            'orientation': 'left',
            'background': 'color',
            'color': '#ffffff',
            'url': 'http://example.com/image.png',
        })

    def test_onchange_orientation(self):
        """Test that background fields are reset when orientation is 'default'."""
        self.settings.orientation = 'default'
        self.settings.onchange_orientation()
        self.assertFalse(self.settings.background)
        self.assertFalse(self.settings.color)
        self.assertFalse(self.settings.image)
        self.assertFalse(self.settings.url)

    def test_get_set_values(self):
        """Test getting and setting image values in config."""
        test_image = bytes.fromhex('89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c02'
                                   '0000000b4944415478da636460000000060002305f6b400000000049454e44ae426082')
        settings = self.env['res.config.settings'].create({
            'image': BinaryBytes(test_image),
        })
        settings.set_values()

        values = settings.get_values()
        self.assertEqual(bytes(values['image']), test_image)


@odoo.tests.common.tagged('post_install', '-at_install')
class TestWebLoginStyles(odoo.tests.HttpCase):

    def setUp(self):
        super().setUp()
        self.param_obj = self.env['ir.config_parameter'].sudo()

    def test_login_orientation_left(self):
        """Test left orientation layout renders correctly."""
        self.param_obj.set_str('web_login_styles.orientation', 'left')
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'justify-content-start', response.content)
        self.assertIn(b'mgv_login_card', response.content)
        self.assertIn(b'mgv_login_stage', response.content)
        self.assertIn(b'box-shadow:', response.content)
        self.assertIn(b'mgv_login_logo', response.content)
        self.assertIn(b'/web/binary/company_logo', response.content)

    def test_login_orientation_right(self):
        """Test right orientation layout renders correctly."""
        self.param_obj.set_str('web_login_styles.orientation', 'right')
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'justify-content-end', response.content)

    def test_login_orientation_middle(self):
        """Test middle orientation layout renders correctly."""
        self.param_obj.set_str('web_login_styles.orientation', 'middle')
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'justify-content-center', response.content)

    def test_login_orientation_default(self):
        """Test default orientation layout renders correctly."""
        self.param_obj.set_str('web_login_styles.orientation', 'default')
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b'oe_website_login_container px-3 py-5 d-flex', response.content)
        self.assertNotIn(b'mgv_login_card', response.content)

    def test_background_color(self):
        """Test background color is applied correctly."""
        self.param_obj.set_str('web_login_styles.orientation', 'left')
        self.param_obj.set_str('web_login_styles.background', 'color')
        self.param_obj.set_str('web_login_styles.color', '#123456')
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'background-color: #123456', response.content)
        self.assertIn(b'mgv_login_custom_background', response.content)

    def test_background_url(self):
        """Test background url logic runs without errors."""
        self.param_obj.set_str('web_login_styles.orientation', 'left')
        self.param_obj.set_str('web_login_styles.background', 'url')
        self.param_obj.set_str('web_login_styles.url', 'http://example.com/bg.png')
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'http://example.com/bg.png', response.content)

    def test_background_image(self):
        """Test background image logic runs without errors."""
        test_image = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
        self.param_obj.set_str('web_login_styles.orientation', 'left')
        self.param_obj.set_str('web_login_styles.background', 'image')
        self.param_obj.set_str('web_login_styles.image', test_image)
        response = self.url_open('/web/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'/mgv_web_login/background?v=', response.content)
        self.assertIn(b'mgv_login_custom_background', response.content)
        image_response = self.url_open('/mgv_web_login/background')
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(image_response.headers['Content-Type'], 'image/png')
        self.assertEqual(
            image_response.headers['Cache-Control'],
            'no-store, max-age=0',
        )

        second_image = 'R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=='
        self.param_obj.set_str('web_login_styles.image', second_image)
        second_response = self.url_open('/web/login')
        self.assertNotEqual(
            response.content.split(b'/mgv_web_login/background?v=', 1)[1][:16],
            second_response.content.split(b'/mgv_web_login/background?v=', 1)[1][:16],
        )
