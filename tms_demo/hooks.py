from odoo.tools.convert import convert_file


DEMO_DATA_FILES = (
    ("tms_core", "data/tms_core_demo.xml", "partner_demo_customer"),
    ("tms_carrier", "data/tms_carrier_demo.xml", "carrier_profile_demo"),
    ("tms_dispatch", "data/tms_dispatch_demo.xml", "trip_scheduled_external_demo"),
    ("tms_execution", "data/tms_execution_demo.xml", "event_running_departure_demo"),
    ("tms_pricing", "data/tms_pricing_demo.xml", "rate_card_demo"),
    ("tms_freight_audit", "data/tms_freight_audit_demo.xml", "freight_audit_demo"),
    ("tms_settlement", "data/tms_settlement_demo.xml", "settlement_demo"),
    ("tms_tracking", "data/tms_tracking_demo.xml", "tms_core.order_demo_running"),
    ("tms_analytics", "data/tms_analytics_demo.xml", "trip_delayed_unassigned_demo"),
    ("tms_api", "data/tms_api_demo.xml", "api_credential_demo"),
    ("tms_portal", "data/tms_portal_demo.xml", "user_carrier_portal_demo"),
    ("tms_demo", "data/tms_demo_scenarios.xml", "partner_demo_customer_coastal"),
)


def post_init_hook(env):
    """Load the existing TMS demo scenario after every dependency is ready."""
    for module, filename, anchor_xmlid in DEMO_DATA_FILES:
        xmlid = anchor_xmlid if "." in anchor_xmlid else f"{module}.{anchor_xmlid}"
        if env.ref(xmlid, raise_if_not_found=False):
            continue
        convert_file(
            env, module, filename, {}, mode="init", noupdate=True,
            pathname=f"tms_demo/{filename}",
        )
    env["ir.model.data"].search([
        ("module", "=", "tms_dispatch"),
        ("name", "=", "employee_driver_demo_hr_version"),
        ("model", "=", "hr.version"),
    ]).noupdate = True
