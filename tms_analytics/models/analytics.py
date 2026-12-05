from odoo import api, fields, models
from odoo.fields import Domain

TRIP_STATE_GROUPS = {
    "scheduled": ("draft", "planned", "assigned", "ready"),
    "running": ("dispatched", "in_transit", "arrived"),
    "completed": ("completed",),
    "cancelled": ("cancelled",),
}


class TmsAnalyticsService(models.AbstractModel):
    _name = "tms.analytics.service"
    _description = "Servicio analítico TMS"

    @api.model
    def control_tower(self):
        Order = self.env["sale.order"]
        grouped = Order._read_group([], ["state"], ["__count", "sale_amount:sum", "actual_cost:sum"])
        states = {
            state: {"count": count, "revenue": revenue, "cost": cost}
            for state, count, revenue, cost in grouped
        }
        exceptions = sum(states.get(state, {}).get("count", 0) for state in ("on_hold", "incident", "rejected"))
        active = sum(
            values["count"] for state, values in states.items()
            if state not in ("closed", "cancelled")
        )
        revenue = sum(values["revenue"] for values in states.values())
        cost = sum(values["cost"] for values in states.values())
        return {
            "active_orders": active,
            "exceptions": exceptions,
            "revenue": revenue,
            "actual_cost": cost,
            "actual_margin": revenue - cost,
            "states": states,
        }

    @api.model
    def trip_workspace(self, filters=None):
        filters = filters or {}
        domain = self._trip_workspace_domain(filters)
        trips = self.env["tms.trip"].search(
            domain,
            order="planned_departure desc, id desc",
            limit=250,
        )
        matching_count = self.env["tms.trip"].search_count(domain)
        grouped = self.env["tms.trip"]._read_group(
            self._trip_workspace_domain(filters, include_state_group=False),
            ["state"],
            ["__count"],
        )
        state_counts = {state: count for state, count in grouped}
        now = fields.Datetime.now()
        delayed_count = self.env["tms.trip"].search_count(Domain.AND([
            self._trip_workspace_domain(filters, include_state_group=False),
            [
                ("state", "not in", ("completed", "cancelled")),
                ("planned_arrival", "<", now),
            ],
        ]))
        return {
            "kpis": {
                        key: sum(state_counts.get(state, 0) for state in states)
                        for key, states in TRIP_STATE_GROUPS.items()
                    }
                    | {"delayed": delayed_count, "total": sum(state_counts.values())},
            "rows": [self._trip_workspace_row(trip, now) for trip in trips],
            "count": matching_count,
            "options": self._trip_workspace_options(filters),
            "truncated": matching_count > len(trips),
        }

    @api.model
    def _trip_workspace_domain(self, filters, include_state_group=True):
        domain = [("is_legacy_trip", "=", True)]
        if include_state_group and filters.get("state_group") in TRIP_STATE_GROUPS:
            domain.append(("state", "in", TRIP_STATE_GROUPS[filters["state_group"]]))
        if include_state_group and filters.get("delayed"):
            domain.extend([
                ("state", "not in", ("completed", "cancelled")),
                ("planned_arrival", "<", fields.Datetime.now()),
            ])
        if filters.get("resource_source") in ("external", "own", "unassigned"):
            domain.append(("resource_source", "=", filters["resource_source"]))
        if filters.get("date_from"):
            domain.append(("planned_departure", ">=", filters["date_from"]))
        if filters.get("date_to"):
            domain.append(("planned_departure", "<=", f"{filters['date_to']} 23:59:59"))
        if filters.get("carrier_id"):
            domain.append(("carrier_profile_id", "=", int(filters["carrier_id"])))
        search = (filters.get("search") or "").strip()
        if search:
            domain = Domain.AND([
                domain,
                Domain.OR([
                    [("name", "ilike", search)],
                    [("vehicle_id.license_plate", "ilike", search)],
                    [("driver_id.name", "ilike", search)],
                    [("carrier_profile_id.partner_id.name", "ilike", search)],
                    [("origin_id.name", "ilike", search)],
                    [("destination_id.name", "ilike", search)],
                ]),
            ])
        return domain

    @api.model
    def _trip_workspace_row(self, trip, now):
        def _safe_datetime(value):
            return fields.Datetime.to_string(value) if value else ""

        weight_capacity = trip.weight_capacity or 0.0
        volume_capacity = trip.volume_capacity or 0.0
        weight_used = trip.weight_used or 0.0
        volume_used = trip.volume_used or 0.0
        capacity = []
        if weight_capacity:
            capacity.append(f"{weight_used:.1f}/{weight_capacity:.1f} t")
        if volume_capacity:
            capacity.append(f"{volume_used:.1f}/{volume_capacity:.1f} m3")
        capacity_text = " / ".join(capacity) if capacity else "Sin capacidad definida"

        return {
            "id": trip.id,
            "name": trip.name,
            "state": trip.state,
            "state_label": dict(trip._fields["state"].selection).get(trip.state, trip.state),
            "resource_source": trip.resource_source,
            "resource_source_label": dict(trip._fields["resource_source"].selection).get(
                trip.resource_source, trip.resource_source
            ),
            "carrier": trip.carrier_profile_id.partner_id.display_name or "",
            "driver": trip.driver_id.display_name or "",
            "plate": trip.vehicle_id.license_plate or "",
            "origin": trip.origin_id.display_name or "",
            "destination": trip.destination_id.display_name or "",
            "planned_departure": _safe_datetime(trip.planned_departure),
            "planned_arrival": _safe_datetime(trip.planned_arrival),
            "actual_departure": _safe_datetime(trip.actual_departure),
            "actual_arrival": _safe_datetime(trip.actual_arrival),
            "distance_planned": trip.distance_planned or 0.0,
            "distance_actual": trip.distance_actual or 0.0,
            "vehicle": trip.vehicle_id.license_plate or "",
            "trailer": trip.trailer_id.license_plate or "",
            "capacity_text": capacity_text,
            "legs_count": len(trip.leg_ids),
            "stops_count": len(trip.legacy_stop_ids),
            "service_orders": ", ".join(trip.service_order_ids.mapped("name")),
            "delayed": trip.state not in ("completed", "cancelled") and trip.planned_arrival < now,
        }

    @api.model
    def _trip_workspace_options(self, filters):
        option_filters = dict(filters, carrier_id=False)
        grouped = self.env["tms.trip"]._read_group(
            self._trip_workspace_domain(option_filters),
            ["carrier_profile_id"],
            ["__count"],
        )
        carriers = self.env["tms.carrier.profile"].concat(
            *(carrier for carrier, _count in grouped if carrier)
        ).sorted(
            key=lambda carrier: carrier.partner_id.display_name or ""
        )
        return {
            "carriers": [
                {"id": carrier.id, "name": carrier.partner_id.display_name}
                for carrier in carriers
            ],
        }
