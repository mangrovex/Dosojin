## Why

The trip registry is unified, but the native order flow and the provider flow still create records in different execution models.

## What Changes

- Consolidate events, incidents and proof of delivery (POD) in `tms.event`, `tms.incident` and `tms.pod`.
- Preserve order links, stop timestamps, historical API contracts and each flow's delivery requirements.
- Verify both flows in a fresh Odoo 20 Enterprise database.

Existing-record migration, production rollout and transmission to SRI are outside this change.
