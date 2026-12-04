{
    "name": "Transport Sales",
    "summary": "Create transport orders from confirmed sales",
    "version": "20.0.2.0.0",
    "category": "Operations/Transportation",
    "license": "LGPL-3",
    "author": "Manexware",
    "depends": ["transport_finance", "sale_management"],
    "data": [
        "security/transport_sale_security.xml",
        "views/transport_sale_views.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
}
