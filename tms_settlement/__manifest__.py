{
    "name": "TMS Settlement",
    "summary": "Liquidación de transportistas y recursos TMS",
    "version": "20.0.2.0.0",
    "category": "Manexware/Transportation",
    "author": "Manexware",
    "website": "https://www.manexware.com",
    "license": "OEEL-1",
    "depends": ["tms_freight_audit", "purchase", "account"],
    "data": [
        "data/sequence.xml", "views/settlement_views.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
    "application": False,
}
