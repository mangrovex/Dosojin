{
    "name": "Transport Accounting",
    "summary": "Accounting links and operational margin for transport orders",
    "version": "20.0.1.1.0",
    "category": "Operations/Transportation",
    "license": "LGPL-3",
    "author": "Manexware",
    "depends": ["transport", "account"],
    "data": [
        "security/transport_finance_security.xml",
        "views/transport_account_views.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
}
