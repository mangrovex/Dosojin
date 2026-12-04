{
    "name": "TMS Pricing",
    "summary": "Tarifarios estructurados, recargos y cotización TMS",
    "version": "20.0.1.0.0",
    "category": "Manexware/Transportation",
    "author": "Manexware",
    "website": "https://www.manexware.com",
    "license": "OEEL-1",
    "depends": ["tms_core", "fleet"],
    "data": [
        "data/sequence.xml",
        "views/pricing_views.xml",
        "views/rate_card_import_views.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
    "application": False,
}
