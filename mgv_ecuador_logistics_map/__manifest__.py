# -*- coding: utf-8 -*-
{
    'name': 'Ecuador Logistics Map Free',
    'version': '20.0.1.0.0',
    'author': 'Jose de Jesus De la Vega Garcia',
    'website': 'https://github.com/JesusDelaVega',
    'maintainer': 'Jose de Jesus De la Vega Garcia',
    'support': 'programador@outlook.es',
    'category': 'Inventory/Delivery',
    'license': 'LGPL-3',
    'price': 0,
    'currency': 'USD',

    'summary': 'Interactive Ecuador logistics dashboard — FREE. Upgrade to Pro for Excel/CSV exports.',

    'description': """
                   Ecuador Logistics Map Free / Mapa Logistico de Ecuador Gratuito
                   ==============================================================

                   EN: FREE OWL dashboard with an interactive SVG map of Ecuador to visualize the logistics of your Odoo instance.
                   Upgrade to Pro for Excel/CSV exports.

                   ES: Dashboard OWL GRATUITO con mapa SVG de Ecuador para visualizar la logistica de tu instancia Odoo.
                   Actualiza a Pro para exportar a Excel/CSV.


                   FEATURES / CARACTERISTICAS
                   --------------------------

                   * INTERACTIVE SVG MAP / MAPA SVG INTERACTIVO
                     - 24 clickable provinces / 24 provincias seleccionables
                     - Heatmap by delivery density / Heatmap por densidad de entregas
                     - Zoom, tooltips and detailed panel on state select / Zoom, tooltips y panel detallado al seleccionar estado
                     - No Google Maps, Mapbox or external APIs / Sin Google Maps, Mapbox ni APIs externas

                   * DASHBOARD WITH THREE VIEWS / DASHBOARD CON TRES VISTAS
                     - Map: geographic view with warehouse markers / Mapa: vista geografica con marcadores de almacenes
                     - List: sortable table by state, warehouses and customers / Lista: tabla ordenable por estado, almacenes y clientes
                     - Charts: top 10 states, distribution by region (Chart.js) / Graficas: top 10 estados, distribucion por region (Chart.js)

                   * REAL-TIME KPIS / KPIS EN TIEMPO REAL
                     - Total deliveries, pending, completed today / Total de entregas, pendientes, completadas hoy
                     - Active states, warehouses and contacts / Estados activos, almacenes y contactos
                     - Top 5 states by deliveries, warehouses or contacts / Top 5 estados por entregas, almacenes o contactos

                   * PRODUCTIVITY / PRODUCTIVIDAD
                     - Quick search of states and warehouses / Busqueda rapida de estados y almacenes
                     - Persistent dark mode (localStorage) / Modo oscuro persistente (localStorage)
                     - Full screen / Pantalla completa
                     - Keyboard shortcuts (M/L/G map/list/charts, F fullscreen, D dark, R refresh) / Atajos de teclado (M/L/G mapa/lista/graficas, F fullscreen, D dark, R refresh)
                     - Period filters: today, week, month, all / Filtros por periodo: hoy, semana, mes, todo


                   UPGRADE TO PRO / ACTUALIZA A PRO
                   --------------------------------
* Excel export / Exportacion a Excel
                   * CSV export / Exportacion a CSV

                   Visit https://apps.odoo.com/apps/modules/19.0/mgv_ecuador_logistics_map to upgrade.


                   IDEAL FOR / IDEAL PARA
                   ----------------------
* Distributors with national coverage in Ecuador / Distribuidores con cobertura nacional en Ecuador
                   * E-commerce with multi-state deliveries / E-commerce con entregas multi-estado
                   * Manufacturers with multiple warehouses / Manufactura con multiples almacenes
                   * Logistics and transportation companies / Empresas de logistica y transporte


                   INCLUDED DATA / DATOS INCLUIDOS
                   -------------------------------
* The 24 provinces of Ecuador with code, name, region and coordinates / Las 24 provincias del Ecuador con código, nombre, región y coordenadas

                   Language / Idioma: English & Spanish (translated UI) / Ingles y Espanol (interfaz traducida).
                   """,

    'depends': ['base', 'stock', 'web'],

    'data': [
        'security/logistics_security.xml',
        'data/ecuador_provinces_data.xml',
        'views/ecuador_province_views.xml',
        'views/stock_warehouse_views.xml',
        'views/stock_picking_views.xml',
        'views/res_partner_views.xml',
        'views/logistics_dashboard_views.xml',
        'views/menu_views.xml',

        'security/ir.access.csv',
    ],

    'assets': {
        'web.assets_backend': [
            ('include', 'web._assets_helpers'),
            'mgv_ecuador_logistics_map/static/src/js/config.js',
            'mgv_ecuador_logistics_map/static/lib/chart.umd.min.js',
            'mgv_ecuador_logistics_map/static/src/css/logistics_map.css',
            'mgv_ecuador_logistics_map/static/src/js/ecuador_map.js',
            'mgv_ecuador_logistics_map/static/src/xml/ecuador_map_template.xml',
        ],
    },

    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
    ],

    'installable': True,
    'auto_install': False,
    'application': True,
    'sequence': 1,
}
