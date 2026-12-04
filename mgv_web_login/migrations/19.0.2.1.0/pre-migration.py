from odoo import SUPERUSER_ID, api

LEGACY_MODULE = "web_login_styles"


def migrate(cr, version):
    """Remove records left behind when web_login_styles was renamed."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    legacy_data = env["ir.model.data"].search([
        ("module", "=", LEGACY_MODULE),
    ])

    legacy_view_ids = legacy_data.filtered(
        lambda data: data.model == "ir.ui.view"
    ).mapped("res_id")
    if legacy_view_ids:
        env["ir.ui.view"].browse(legacy_view_ids).exists().unlink()

    # Field/model metadata is shared with mgv_web_login. Remove only the old
    # external identifiers, never the underlying model or field records.
    legacy_data.exists().unlink()

    legacy_module = env["ir.module.module"].search([
        ("name", "=", LEGACY_MODULE),
    ], limit=1)
    if legacy_module:
        legacy_module.state = "uninstalled"
