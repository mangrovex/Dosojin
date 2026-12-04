{
    "name": "Ecuador Transport Delivery Guide Link",
    "summary": "Links transport execution to Ecuador SRI electronic delivery guides",
    "version": "20.0.2.1.0",
    "category": "Accounting/Localizations/EDI",
    "license": "LGPL-3",
    "author": "Manexware",
    "depends": ["transport", "l10n_ec_edi"],
    "data": [
        "data/transport_delivery_guide_sequence.xml",
        "views/transport_delivery_guide_views.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
}
