/** @odoo-module **/
import {Component, onWillStart, useState} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";

export class ControlTower extends Component {
    static template = "tms_analytics.ControlTower";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            data: {kpis: {}, rows: [], count: 0, options: {carriers: []}},
            loading: true,
            filters: {
                state_group: "",
                delayed: false,
                resource_source: "",
                carrier_partner_id: "",
                date_from: "",
                date_to: "",
                search: "",
            },
        });
        this.openOrders = this.openOrders.bind(this);
        onWillStart(() => this.loadTrips());
    }

    openOrders(domain = []) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "Órdenes de servicio",
            res_model: "sale.order",
            views: [[false, "list"], [false, "form"]],
            domain,
        });
    }

    async loadTrips() {
        this.state.loading = true;
        try {
            this.state.data = await this.orm.call(
                "tms.analytics.service",
                "trip_workspace",
                [this.state.filters],
            );
        } finally {
            this.state.loading = false;
        }
    }

    setFilter(name, event) {
        this.state.filters[name] = event.target.value;
        return this.loadTrips();
    }

    setStateGroup(stateGroup) {
        this.state.filters.state_group =
            this.state.filters.state_group === stateGroup ? "" : stateGroup;
        this.state.filters.delayed = false;
        return this.loadTrips();
    }

    setDelayed() {
        this.state.filters.delayed = !this.state.filters.delayed;
        this.state.filters.state_group = "";
        return this.loadTrips();
    }

    clearFilters() {
        Object.assign(this.state.filters, {
            state_group: "",
            delayed: false,
            resource_source: "",
            carrier_partner_id: "",
            date_from: "",
            date_to: "",
            search: "",
        });
        return this.loadTrips();
    }

    openTrip(trip) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "Viaje",
            res_model: "tms.trip",
            res_id: trip.id,
            views: [[trip.form_view_id, "form"]],
        });
    }
}

registry.category("actions").add("tms_analytics.ControlTower", ControlTower);
