{
    "name": "TMS Freight Audit",
    "summary": "Auditoría contractual, operativa y contable de fletes",
    "version": "20.0.1.0.0",
    "category": "Manexware/Transportation",
    "author": "Manexware",
    "website": "https://www.manexware.com",
    "license": "OEEL-1",
    "depends": ["tms_pricing", "tms_execution", "purchase", "account"],
    "data": [
        "data/sequence.xml", "views/freight_audit_views.xml",
        'security/ir.access.csv',
    ],
    "installable": True,
    "application": False,
}
