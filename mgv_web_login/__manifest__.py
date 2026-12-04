# -*- coding: utf-8 -*-

{
    'name': 'Mangrove Customize Login Page Style',
    'version': '20.0.2.7.0',
    'category': 'Extra Tools',
    'summary': 'Customize The Login Page With Different Styles',
    'description': 'The Module helps to customize login page with different '
                   'styles',
    'author': 'Manuel Vega Ulloa',
    'company': 'Manexware S.A.',
    'maintainer': 'Manexware S.A.',
    'website': 'https://www.manexware.com',
    'depends': ['base', 'base_setup', 'web', 'web_enterprise', 'website'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/webclient_templates_middle.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
