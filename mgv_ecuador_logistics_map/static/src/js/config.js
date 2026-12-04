/** @odoo-module **/

/**
 * Ecuador Logistics Map shared config. Free initializes proInstalled=false.
 * The Pro module imports this same module and sets proInstalled=true before
 * the dashboard renders, unlocking the Excel/CSV exports.
 */
export const ecuadorLogisticsConfig = {
    proInstalled: false,
    proAppsStoreUrl: 'https://apps.odoo.com/apps/modules/19.0/mgv_ecuador_logistics_map',
    proPrice: '$69',
};
