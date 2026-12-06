## Design

The base transport addon owns the three models. A record belongs to exactly one order flow. The native flow references `tms.order`; the provider flow references its sales order and an assigned historical trip. Company and access follow that order or trip. Keep the historical API and portal scope.

Use the same timestamp and receiver fields where their meaning is equivalent. Keep the native evidence acceptance and the provider signature, checklist and exception rules. A provider trip with service orders cannot close without validated POD for those orders on that trip.

The business rules are carried forward from the two execution flows. No data from the retired tables is moved. This change targets the requested Odoo 20 branch baseline; Odoo 19 compatibility remains unverified.
