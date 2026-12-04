from lxml import etree

from odoo.addons.tms_demo.hooks import DEMO_DATA_FILES
from odoo.tools import file_open


def migrate(cr, version):
    """Preserve records owned by the demo hook across module updates."""
    xmlids = {("tms_dispatch", "employee_driver_demo_hr_version")}
    for module, filename, _anchor in DEMO_DATA_FILES:
        with file_open(f"tms_demo/{filename}", "rb", filter_ext=(".xml",)) as source:
            for record in etree.parse(source).iter("record"):
                xmlid = record.get("id")
                if xmlid:
                    owner, _, name = xmlid.rpartition(".")
                    xmlids.add((owner or module, name))
    cr.executemany(
        "UPDATE ir_model_data SET noupdate = TRUE WHERE module = %s AND name = %s",
        sorted(xmlids),
    )
