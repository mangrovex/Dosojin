{
    "name": "TMS Analytics",
    "summary": "Rentabilidad y torre de control OWL",
    "version": "20.0.1.0.0",
    "category": "Manexware/Transportation",
    "author": "Manexware",
    "website": "https://www.manexware.com",
    "license": "OEEL-1",
    "depends": ["transport", "tms_dispatch", "tms_tracking", "tms_settlement", "web"],
    "data": ["views/analytics_views.xml"],
    "assets": {
        "web.assets_backend": [
            "tms_analytics/static/src/js/control_tower.js",
            "tms_analytics/static/src/xml/control_tower.xml",
            "tms_analytics/static/src/scss/control_tower.scss",
        ],
    },
    "installable": True,
    "application": False,
}
