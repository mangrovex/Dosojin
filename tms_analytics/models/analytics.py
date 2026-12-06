from odoo import api, fields, models
from odoo.fields import Domain

TRIP_STATE_GROUPS = {
    "scheduled": ("draft", "planned", "assigned", "ready"),
    "running": ("dispatched", "in_transit", "arrived", "delivered"),
    "completed": ("completed",),
    "cancelled": ("cancelled",),
}

DELIVERY_RECORDED_STATES = ("arrived", "delivered", "completed", "cancelled")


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
            order="planned_start desc, id desc",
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
                ("state", "not in", DELIVERY_RECORDED_STATES),
                ("planned_end", "<", now),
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
        domain = Domain.TRUE
        if include_state_group and filters.get("state_group") in TRIP_STATE_GROUPS:
            domain &= Domain("state", "in", TRIP_STATE_GROUPS[filters["state_group"]])
        if include_state_group and filters.get("delayed"):
            domain &= Domain([
                ("state", "not in", DELIVERY_RECORDED_STATES),
                ("planned_end", "<", fields.Datetime.now()),
            ])
        resource = filters.get("resource_source")
        if resource in ("external", "own", "unassigned"):
            historical = Domain("is_legacy_trip", "=", True)
            domain &= (historical & Domain("resource_source", "=", resource)) | (
                ~historical & self._native_resource_domain(resource)
            )
        if filters.get("date_from"):
            domain &= Domain("planned_start", ">=", filters["date_from"])
        if filters.get("date_to"):
            domain &= Domain("planned_start", "<=", f"{filters['date_to']} 23:59:59")
        if filters.get("carrier_id"):
            domain &= Domain("carrier_profile_id", "=", int(filters["carrier_id"]))
        if filters.get("carrier_partner_id"):
            partner_id = int(filters["carrier_partner_id"])
            domain &= (Domain("carrier_id", "=", partner_id)
                       | Domain("carrier_profile_id.partner_id", "=", partner_id))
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
                    [("carrier_id.name", "ilike", search)],
                    [("external_driver_id.name", "ilike", search)],
                    [("external_vehicle_plate", "ilike", search)],
                    [("dispatch_origin_location_id.name", "ilike", search)],
                    [("dispatch_destination_location_id.name", "ilike", search)],
                    *(
                        [[("fleet_vehicle_plate", "ilike", search)], [("driver_employee_id.name", "ilike", search)]]
                        if "fleet_vehicle_id" in self.env["tms.trip"]._fields else []
                    ),
                ]),
            ])
        return domain

    @api.model
    def _native_resource_domain(self, resource):
        external = Domain("execution_mode", "=", "subcontracted") & Domain.OR([
            Domain("carrier_id", "!=", False),
            Domain("external_driver_id", "!=", False),
            Domain("external_vehicle_plate", "!=", False),
        ])
        own = Domain.FALSE
        if "fleet_vehicle_id" in self.env["tms.trip"]._fields:
            own = Domain("execution_mode", "=", "own") & (
                Domain("fleet_vehicle_id", "!=", False) | Domain("driver_employee_id", "!=", False)
            )
        return {"external": external, "own": own, "unassigned": ~(external | own)}[resource]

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

        if trip.is_legacy_trip:
            carrier = trip.carrier_profile_id.partner_id
            resource = trip.resource_source
            driver = trip.driver_id.display_name
            plate = trip.vehicle_id.license_plate
            origin = trip.origin_id
            destination = trip.destination_id
            orders = trip.service_order_ids
            stop_count = len(trip.legacy_stop_ids)
            arrival = trip.actual_arrival
            form = "tms_dispatch.view_trip_form"
        else:
            carrier = trip.carrier_id
            if trip.execution_mode == "subcontracted":
                driver = trip.external_driver_id.display_name
                plate = trip.external_vehicle_plate
                resource = "external" if carrier or driver or plate else "unassigned"
            else:
                has_fleet = "fleet_vehicle_id" in trip._fields
                employee = trip.driver_employee_id if has_fleet else False
                driver = employee.display_name if employee else ""
                plate = trip.fleet_vehicle_plate if has_fleet else ""
                resource = "own" if employee or (has_fleet and trip.fleet_vehicle_id) else "unassigned"
            origin = trip.dispatch_origin_location_id
            destination = trip.dispatch_destination_location_id
            orders = trip.order_ids
            stop_count = len(trip.stop_ids)
            arrival = trip.actual_delivery_at
            form = "transport.transport_trip_view_form"

        return {
            "id": trip.id,
            "name": trip.name,
            "state": trip.state,
            "state_label": dict(trip._fields["state"].selection).get(trip.state, trip.state),
            "resource_source": resource,
            "resource_source_label": dict(trip._fields["resource_source"]._description_selection(self.env)).get(resource),
            "form_view_id": self.env.ref(form).id,
            "pending_pod_count": trip.pending_pod_count,

            "carrier": carrier.display_name or "",
            "driver": driver or "",
            "plate": plate or "",
            "origin": origin.display_name or "",
            "destination": destination.display_name or "",
            "planned_departure": _safe_datetime(trip.planned_start),
            "planned_arrival": _safe_datetime(trip.planned_end),
            "actual_departure": _safe_datetime(trip.actual_start),
            "actual_arrival": _safe_datetime(arrival),
            "distance_planned": trip.distance_planned or 0.0,
            "distance_actual": trip.distance_actual or 0.0,
            "vehicle": plate or "",
            "trailer": trip.trailer_id.license_plate or "",
            "capacity_text": capacity_text,
            "legs_count": len(trip.leg_ids),
            "stops_count": stop_count,
            "service_orders": ", ".join(orders.mapped("name")),
            "delayed": bool(trip.planned_end and trip.planned_end < now and trip.state not in DELIVERY_RECORDED_STATES),
        }

    @api.model
    def _trip_workspace_options(self, filters):
        domain = self._trip_workspace_domain(dict(filters, carrier_id=False, carrier_partner_id=False))
        Trip = self.env["tms.trip"]
        profiles = Trip._read_group(domain, ["carrier_profile_id"], ["__count"])
        native = Trip._read_group(domain, ["carrier_id"], ["__count"])
        partner_ids = {profile.partner_id.id for profile, _count in profiles if profile.partner_id}
        partner_ids.update(partner.id for partner, _count in native if partner)
        partners = self.env["res.partner"].browse(sorted(partner_ids))
        return {
            "carriers": [
                {"id": partner.id, "name": partner.display_name}
                for partner in partners.sorted(key=lambda partner: partner.display_name or "")
            ],
        }
