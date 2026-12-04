{
    "name": "TMS Portal",
    "summary": "Portal de clientes y transportistas TMS",
    "version": "20.0.4.0.0",
    "category": "Manexware/Transportation",
    "author": "Manexware",
    "website": "https://www.manexware.com",
    "license": "OEEL-1",
    "depends": ["tms_tracking", "tms_carrier", "tms_settlement", "portal", "website"],
    "data": [
        "views/portal_templates_v2.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
    "application": False,
}
