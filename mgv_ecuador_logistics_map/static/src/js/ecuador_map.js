/** @odoo-module **/

import {Component, onMounted, onWillStart, onWillUnmount, useRef, useState} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {standardActionServiceProps} from "@web/webclient/actions/action_service";
import {ecuadorLogisticsConfig} from "@mgv_ecuador_logistics_map/js/config";

class EcuadorLogisticsMap extends Component {
    static template = "mgv_ecuador_logistics_map.EcuadorMapDashboard";
    static props = {...standardActionServiceProps};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        // Chart refs
        this.deliveriesChartRef = useRef("deliveriesChart");
        this.warehousesChartRef = useRef("warehousesChart");
        this.timelineChartRef = useRef("timelineChart");

        // Chart instances
        this.charts = {};

        this.state = useState({
            loading: true,
            selectedState: null,
            hoveredState: null,
            dashboardData: {},
            statesData: [],
            warehousesData: [],
            deliveriesCount: {},
            filterPeriod: 'all',
            viewMode: 'map',
            zoomLevel: 1,
            sortField: 'delivery_count',
            sortOrder: 'desc',
            tooltipX: 0,
            tooltipY: 0,
            maxDeliveries: 1,
            // New features
            darkMode: false,
            isFullscreen: false,
            searchQuery: '',
            searchResults: [],
            showSearchResults: false,
            topStatesMetric: 'deliveries',
            recentActivity: [],
            showShortcuts: false,
            timelineData: [],
        });

        // State coordinate mapping for warehouse positioning
        this.stateCoordinates = {
            'BCN': {x: 70, y: 100},
            'BCS': {x: 55, y: 270},
            'SON': {x: 200, y: 90},
            'CHH': {x: 360, y: 120},
            'COA': {x: 470, y: 110},
            'NLE': {x: 560, y: 110},
            'TAM': {x: 630, y: 160},
            'SIN': {x: 170, y: 230},
            'DUR': {x: 300, y: 270},
            'ZAC': {x: 400, y: 300},
            'SLP': {x: 490, y: 290},
            'NAY': {x: 200, y: 370},
            'JAL': {x: 290, y: 420},
            'AGS': {x: 370, y: 385},
            'GUA': {x: 430, y: 420},
            'QUE': {x: 480, y: 400},
            'HID': {x: 530, y: 400},
            'COL': {x: 240, y: 500},
            'MIC': {x: 350, y: 510},
            'MEX': {x: 490, y: 490},
            'CMX': {x: 505, y: 490},
            'MOR': {x: 500, y: 540},
            'TLA': {x: 560, y: 465},
            'PUE': {x: 570, y: 520},
            'VER': {x: 620, y: 380},
            'GRO': {x: 420, y: 580},
            'OAX': {x: 600, y: 580},
            'CHP': {x: 760, y: 570},
            'TAB': {x: 740, y: 480},
            'CAM': {x: 850, y: 470},
            'YUC': {x: 910, y: 400},
            'ROO': {x: 950, y: 440},
        };

        this.regionColors = {
            'norte': '#017E84',
            'centro': '#714B67',
            'sur': '#9B59B6',
            'sureste': '#00A09D',
            'occidente': '#F39C12',
            'noroeste': '#875A7B',
            'noreste': '#2980B9',
        };

        // Bind keyboard handler
        this.handleKeyboard = this.handleKeyboard.bind(this);
        this.handleClickOutside = this.handleClickOutside.bind(this);

        onWillStart(async () => {
            await this.loadDashboardData();
        });

        onMounted(() => {
            this.setupMapInteractions();
            document.addEventListener('keydown', this.handleKeyboard);
            document.addEventListener('click', this.handleClickOutside);
            // Load dark mode from localStorage
            const savedDarkMode = localStorage.getItem('ecuador_map_dark_mode');
            if (savedDarkMode === 'true') {
                this.state.darkMode = true;
            }
        });

        onWillUnmount(() => {
            document.removeEventListener('keydown', this.handleKeyboard);
            document.removeEventListener('click', this.handleClickOutside);
            // Destroy charts
            Object.values(this.charts).forEach(chart => chart?.destroy());
        });
    }

    handleKeyboard(event) {
        // Don't handle if in input
        if (event.target.tagName === 'INPUT' || event.target.tagName === 'TEXTAREA') {
            return;
        }

        switch (event.key.toLowerCase()) {
            case 'f':
                this.toggleFullscreen();
                break;
            case 'd':
                this.toggleDarkMode();
                break;
            case 'm':
                this.state.viewMode = 'map';
                break;
            case 'l':
                this.state.viewMode = 'list';
                break;
            case 'g':
                this.state.viewMode = 'charts';
                this.renderCharts();
                break;
            case 'r':
                this.refreshData();
                break;
            case '+':
            case '=':
                this.zoomIn();
                break;
            case '-':
                this.zoomOut();
                break;
            case 'escape':
                this.clearSelection();
                this.state.showSearchResults = false;
                this.state.showShortcuts = false;
                break;
            case '?':
                this.state.showShortcuts = !this.state.showShortcuts;
                break;
        }
    }

    handleClickOutside(event) {
        if (!event.target.closest('.search-box')) {
            this.state.showSearchResults = false;
        }
    }

    async loadDashboardData() {
        try {
            const data = await this.orm.call(
                "ecuador.province",
                "get_dashboard_data",
                []
            );
            this.state.dashboardData = data;
            this.state.statesData = data.states_data || [];

            // Calculate max deliveries for activity percentage
            this.state.maxDeliveries = Math.max(
                1,
                ...this.state.statesData.map(s => s.delivery_count || 0)
            );

            // Count active states
            this.state.dashboardData.active_states = this.state.statesData.filter(
                s => (s.delivery_count || 0) > 0 || (s.warehouse_count || 0) > 0
            ).length;

            // Total partners
            this.state.dashboardData.total_partners = this.state.statesData.reduce(
                (sum, s) => sum + (s.partner_count || 0), 0
            );

            const warehouses = await this.orm.call(
                "stock.warehouse",
                "get_warehouses_map_data",
                []
            );
            this.state.warehousesData = warehouses;

            const counts = await this.orm.call(
                "stock.picking",
                "get_state_delivery_counts",
                []
            );
            this.state.deliveriesCount = {};
            counts.forEach(c => {
                this.state.deliveriesCount[c.code] = c;
            });

            // Calculate success rate
            const total = data.total_deliveries || 0;
            const completed = data.completed_today || 0;
            if (total > 0) {
                this.state.dashboardData.success_rate = Math.round((completed / total) * 100) + '%';
            }

            // Calculate region stats
            this.calculateRegionStats();

            // Load recent activity
            await this.loadRecentActivity();

            // Load timeline data
            await this.loadTimelineData();

            this.state.loading = false;
        } catch (error) {
            console.error("Error loading dashboard data:", error);
            this.notification.add("Error cargando datos del mapa", {type: "danger"});
            this.state.loading = false;
        }
    }

    async loadRecentActivity() {
        try {
            const activity = await this.orm.call(
                "stock.picking",
                "get_recent_activity",
                [],
                {limit: 10}
            );
            this.state.recentActivity = activity || [];
        } catch (e) {
            console.warn("Could not load recent activity:", e);
        }
    }

    async loadTimelineData() {
        try {
            const timeline = await this.orm.call(
                "stock.picking",
                "get_delivery_timeline",
                [],
                {days: 7}
            );
            this.state.timelineData = timeline || [];
        } catch (e) {
            console.warn("Could not load timeline data:", e);
        }
    }

    calculateRegionStats() {
        const regionTotals = {};
        let maxRegionCount = 0;

        this.state.statesData.forEach(state => {
            const region = state.region || 'otros';
            if (!regionTotals[region]) {
                regionTotals[region] = 0;
            }
            regionTotals[region] += state.delivery_count || 0;
            maxRegionCount = Math.max(maxRegionCount, regionTotals[region]);
        });

        this.state.dashboardData.region_stats = Object.entries(regionTotals)
            .map(([name, count]) => ({
                name: name.charAt(0).toUpperCase() + name.slice(1),
                count,
                percent: maxRegionCount > 0 ? Math.round((count / maxRegionCount) * 100) : 0
            }))
            .sort((a, b) => b.count - a.count);
    }

    setupMapInteractions() {
        const paths = document.querySelectorAll('.ecuador-province-path');
        paths.forEach(path => {
            path.addEventListener('mouseenter', (e) => this.onStateHover(e, true));
            path.addEventListener('mouseleave', (e) => this.onStateHover(e, false));
            path.addEventListener('mousemove', (e) => this.updateTooltipPosition(e));
        });
    }

    onStateHover(event, isEntering) {
        if (isEntering) {
            const stateCode = event.target.dataset.stateCode;
            const stateData = this.state.statesData.find(s => s.code === stateCode);
            if (stateData) {
                this.state.hoveredState = stateData;
            }
        } else {
            this.state.hoveredState = null;
        }
    }

    updateTooltipPosition(event) {
        this.state.tooltipX = event.clientX + 15;
        this.state.tooltipY = event.clientY - 10;
    }

    getStateColor(stateCode) {
        const count = this.state.deliveriesCount[stateCode];
        if (!count) return '#E8E8E8';

        const total = count.total || 0;
        if (total === 0) return '#E8E8E8';
        if (total < 5) return '#C8E6C9';
        if (total < 10) return '#81C784';
        if (total < 20) return '#4CAF50';
        if (total < 30) return '#388E3C';
        return '#1B5E20';
    }

    getRegionColor(regionName) {
        const key = regionName.toLowerCase();
        return this.regionColors[key] || '#714B67';
    }

    getWarehouseX(warehouse) {
        const coords = this.stateCoordinates[warehouse.state_code];
        return coords ? coords.x : 500;
    }

    getWarehouseY(warehouse) {
        const coords = this.stateCoordinates[warehouse.state_code];
        return coords ? coords.y : 300;
    }

    getMiniMapX(stateCode) {
        const coords = this.stateCoordinates[stateCode];
        return coords ? (coords.x / 1000) * 200 : 100;
    }

    getMiniMapY(stateCode) {
        const coords = this.stateCoordinates[stateCode];
        return coords ? (coords.y / 620) * 150 : 75;
    }

    getActivityPercent(state) {
        if (!state.delivery_count || this.state.maxDeliveries === 0) return 0;
        return Math.round((state.delivery_count / this.state.maxDeliveries) * 100);
    }

    getStatusPercent(state, status) {
        const total = state.delivery_count || 1;
        let value = 0;
        if (status === 'pending') value = state.pending_count || 0;
        else if (status === 'in_progress') value = state.in_progress_count || 0;
        else if (status === 'completed') value = state.completed_count || 0;
        return Math.round((value / total) * 100);
    }

    getActivityColor(pickingState) {
        const colors = {
            'done': '#27AE60',
            'assigned': '#3498DB',
            'confirmed': '#F39C12',
            'waiting': '#E67E22',
            'draft': '#95A5A6',
        };
        return colors[pickingState] || '#714B67';
    }

    getSortedStates() {
        const states = [...this.state.statesData];
        const field = this.state.sortField;
        const order = this.state.sortOrder;

        states.sort((a, b) => {
            let valA = a[field] || 0;
            let valB = b[field] || 0;
            if (typeof valA === 'string') {
                valA = valA.toLowerCase();
                valB = valB.toLowerCase();
            }
            if (order === 'asc') {
                return valA > valB ? 1 : -1;
            }
            return valA < valB ? 1 : -1;
        });

        return states;
    }

    getTopStates() {
        const states = [...this.state.statesData];
        const metric = this.state.topStatesMetric;
        const field = metric === 'deliveries' ? 'delivery_count' :
            metric === 'warehouses' ? 'warehouse_count' : 'partner_count';

        return states
            .map(s => ({
                ...s,
                value: s[field] || 0
            }))
            .sort((a, b) => b.value - a.value)
            .slice(0, 10);
    }

    getTopStatesLabel() {
        const labels = {
            'deliveries': 'entregas',
            'warehouses': 'almacenes',
            'partners': 'contactos'
        };
        return labels[this.state.topStatesMetric] || 'entregas';
    }

    setTopStatesMetric(metric) {
        this.state.topStatesMetric = metric;
    }

    sortBy(field) {
        if (this.state.sortField === field) {
            this.state.sortOrder = this.state.sortOrder === 'asc' ? 'desc' : 'asc';
        } else {
            this.state.sortField = field;
            this.state.sortOrder = 'desc';
        }
    }

    setFilter(period) {
        this.state.filterPeriod = period;
        this.refreshData();
    }

    onStateClick(stateCode) {
        const stateData = this.state.statesData.find(s => s.code === stateCode);
        if (stateData) {
            this.state.selectedState = stateData;
        }
    }

    clearSelection() {
        this.state.selectedState = null;
    }

    zoomIn() {
        this.state.zoomLevel = Math.min(2, this.state.zoomLevel + 0.2);
    }

    zoomOut() {
        this.state.zoomLevel = Math.max(0.5, this.state.zoomLevel - 0.2);
    }

    resetZoom() {
        this.state.zoomLevel = 1;
    }

    toggleViewMode() {
        if (this.state.viewMode === 'map') {
            this.state.viewMode = 'list';
        } else if (this.state.viewMode === 'list') {
            this.state.viewMode = 'charts';
            // Render charts after view change
            setTimeout(() => this.renderCharts(), 100);
        } else {
            this.state.viewMode = 'map';
        }
    }

    toggleDarkMode() {
        this.state.darkMode = !this.state.darkMode;
        localStorage.setItem('ecuador_map_dark_mode', this.state.darkMode.toString());
    }

    toggleFullscreen() {
        if (!document.fullscreenElement) {
            document.documentElement.requestFullscreen().catch(e => {
                console.warn("Fullscreen not supported:", e);
            });
            this.state.isFullscreen = true;
        } else {
            document.exitFullscreen();
            this.state.isFullscreen = false;
        }
    }

    // Search functionality
    onSearchInput(event) {
        const query = event.target.value.toLowerCase().trim();
        this.state.searchQuery = query;

        if (query.length < 2) {
            this.state.searchResults = [];
            return;
        }

        const results = [];

        // Search states
        this.state.statesData.forEach(s => {
            if (s.name.toLowerCase().includes(query) || s.code.toLowerCase().includes(query)) {
                results.push({
                    id: `state_${s.id}`,
                    type: 'state',
                    name: s.name,
                    code: s.code,
                    data: s
                });
            }
        });

        // Search warehouses
        this.state.warehousesData.forEach(w => {
            if (w.name.toLowerCase().includes(query)) {
                results.push({
                    id: `wh_${w.id}`,
                    type: 'warehouse',
                    name: w.name,
                    state_name: w.state_name || '',
                    data: w
                });
            }
        });

        this.state.searchResults = results.slice(0, 10);
        this.state.showSearchResults = true;
    }

    onSearchResultClick(result) {
        if (result.type === 'state') {
            this.onStateClick(result.code);
        } else if (result.type === 'warehouse') {
            this.viewWarehouse(result.data.id);
        }
        this.state.showSearchResults = false;
        this.state.searchQuery = '';
    }

    // Export functionality
    async exportToExcel() {
        if (!ecuadorLogisticsConfig.proInstalled) {
            this._showProUpsell('Excel');
            return;
        }
        try {
            this.notification.add("Generando archivo Excel...", {type: "info"});

            const result = await this.orm.call(
                "ecuador.province",
                "export_dashboard_excel",
                [],
                {filter_period: this.state.filterPeriod}
            );

            if (result && result.file_content) {
                // Download the file
                const link = document.createElement('a');
                link.href = 'data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,' + result.file_content;
                link.download = result.filename || 'mexico_logistics_report.xlsx';
                link.click();

                this.notification.add("Archivo Excel descargado", {type: "success"});
            } else {
                // Fallback: Generate CSV
                this.exportToCSV();
            }
        } catch (error) {
            console.error("Error exporting to Excel:", error);
            // Fallback to CSV
            this.exportToCSV();
        }
    }

    exportToCSV() {
        if (!ecuadorLogisticsConfig.proInstalled) {
            this._showProUpsell('CSV');
            return;
        }
        const headers = ['Estado', 'Codigo', 'Region', 'Almacenes', 'Entregas', 'Contactos'];
        const rows = this.state.statesData.map(s => [
            s.name,
            s.code,
            s.region || '',
            s.warehouse_count || 0,
            s.delivery_count || 0,
            s.partner_count || 0
        ]);

        let csv = headers.join(',') + '\n';
        csv += rows.map(r => r.join(',')).join('\n');

        const blob = new Blob([csv], {type: 'text/csv;charset=utf-8;'});
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = 'mexico_logistics_report.csv';
        link.click();

        this.notification.add("Archivo CSV descargado", {type: "success"});
    }

    _showProUpsell(format) {
        const message = `${format} export is a Ecuador Logistics Map Pro feature.\n\n` +
            `Upgrade to Pro (${ecuadorLogisticsConfig.proPrice}) to export the dashboard data.\n` +
            ecuadorLogisticsConfig.proAppsStoreUrl;
        if (this.notification?.add) {
            this.notification.add(message, {type: 'warning', sticky: true});
        } else {
            alert(message);
        }
    }

    exportToPDF() {
        this.notification.add("Generando PDF...", {type: "info"});

        // Use browser print functionality
        const printContent = document.querySelector('.ecuador-logistics-dashboard');
        if (printContent) {
            window.print();
        }
    }

    printDashboard() {
        window.print();
    }

    // Chart rendering
    renderCharts() {
        if (this.state.viewMode !== 'charts') return;

        // Wait for canvas elements to be available
        setTimeout(() => {
            this.renderDeliveriesChart();
            this.renderWarehousesChart();
            this.renderTimelineChart();
        }, 200);
    }

    renderDeliveriesChart() {
        const canvas = this.deliveriesChartRef.el;
        if (!canvas || typeof Chart === 'undefined') return;

        if (this.charts.deliveries) {
            this.charts.deliveries.destroy();
        }

        const topStates = this.state.statesData
            .sort((a, b) => (b.delivery_count || 0) - (a.delivery_count || 0))
            .slice(0, 10);

        this.charts.deliveries = new Chart(canvas, {
            type: 'bar',
            data: {
                labels: topStates.map(s => s.name),
                datasets: [{
                    label: 'Entregas',
                    data: topStates.map(s => s.delivery_count || 0),
                    backgroundColor: topStates.map(s => this.getStateColor(s.code)),
                    borderRadius: 4,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {display: false}
                },
                scales: {
                    y: {beginAtZero: true}
                }
            }
        });
    }

    renderWarehousesChart() {
        const canvas = this.warehousesChartRef.el;
        if (!canvas || typeof Chart === 'undefined') return;

        if (this.charts.warehouses) {
            this.charts.warehouses.destroy();
        }

        const regionWarehouses = {};
        this.state.statesData.forEach(s => {
            const region = s.region || 'otros';
            regionWarehouses[region] = (regionWarehouses[region] || 0) + (s.warehouse_count || 0);
        });

        const regions = Object.entries(regionWarehouses)
            .filter(([_, count]) => count > 0)
            .sort((a, b) => b[1] - a[1]);

        this.charts.warehouses = new Chart(canvas, {
            type: 'doughnut',
            data: {
                labels: regions.map(([name]) => name.charAt(0).toUpperCase() + name.slice(1)),
                datasets: [{
                    data: regions.map(([_, count]) => count),
                    backgroundColor: regions.map(([name]) => this.getRegionColor(name)),
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'right',
                    }
                }
            }
        });
    }

    renderTimelineChart() {
        const canvas = this.timelineChartRef.el;
        if (!canvas || typeof Chart === 'undefined') return;

        if (this.charts.timeline) {
            this.charts.timeline.destroy();
        }

        // Generate last 7 days labels
        const labels = [];
        const data = [];
        for (let i = 6; i >= 0; i--) {
            const date = new Date();
            date.setDate(date.getDate() - i);
            labels.push(date.toLocaleDateString('es-MX', {weekday: 'short', day: 'numeric'}));

            // Use timeline data if available, otherwise random for demo
            const timelineEntry = this.state.timelineData.find(
                t => t.date === date.toISOString().split('T')[0]
            );
            data.push(timelineEntry ? timelineEntry.count : Math.floor(Math.random() * 30) + 5);
        }

        this.charts.timeline = new Chart(canvas, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    label: 'Entregas',
                    data,
                    borderColor: '#714B67',
                    backgroundColor: 'rgba(113, 75, 103, 0.1)',
                    fill: true,
                    tension: 0.4,
                    pointBackgroundColor: '#714B67',
                    pointRadius: 6,
                    pointHoverRadius: 8,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {display: false}
                },
                scales: {
                    y: {beginAtZero: true}
                }
            }
        });
    }

    async refreshData() {
        this.state.loading = true;
        await this.loadDashboardData();
        if (this.state.viewMode === 'charts') {
            this.renderCharts();
        }
        this.notification.add("Datos actualizados", {type: "success"});
    }

    async viewStateDeliveries(stateId) {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Entregas del Estado',
            res_model: 'stock.picking',
            views: [[false, 'list'], [false, 'form'], [false, 'kanban']],
            domain: [['ecuador_province_id', '=', stateId], ['picking_type_code', '=', 'outgoing']],
            context: {},
        });
    }

    async viewStateWarehouses(stateId) {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Almacenes del Estado',
            res_model: 'stock.warehouse',
            views: [[false, 'list'], [false, 'form']],
            domain: [['ecuador_province_id', '=', stateId]],
            context: {},
        });
    }

    async viewStatePartners(stateId) {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Contactos del Estado',
            res_model: 'res.partner',
            views: [[false, 'list'], [false, 'form']],
            domain: [['ecuador_province_id', '=', stateId]],
            context: {},
        });
    }

    async viewAllDeliveries() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Todas las Entregas',
            res_model: 'stock.picking',
            views: [[false, 'list'], [false, 'form'], [false, 'kanban']],
            domain: [['picking_type_code', '=', 'outgoing']],
            context: {},
        });
    }

    async viewPendingDeliveries() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Entregas Pendientes',
            res_model: 'stock.picking',
            views: [[false, 'list'], [false, 'form'], [false, 'kanban']],
            domain: [
                ['picking_type_code', '=', 'outgoing'],
                ['state', 'in', ['assigned', 'confirmed', 'waiting']]
            ],
            context: {},
        });
    }

    async viewCompletedDeliveries() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Entregas Completadas',
            res_model: 'stock.picking',
            views: [[false, 'list'], [false, 'form'], [false, 'kanban']],
            domain: [
                ['picking_type_code', '=', 'outgoing'],
                ['state', '=', 'done']
            ],
            context: {},
        });
    }

    async viewAllWarehouses() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Todos los Almacenes',
            res_model: 'stock.warehouse',
            views: [[false, 'list'], [false, 'form']],
            domain: [],
            context: {},
        });
    }

    async viewAllPartners() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Todos los Contactos',
            res_model: 'res.partner',
            views: [[false, 'list'], [false, 'form']],
            domain: [['ecuador_province_id', '!=', false]],
            context: {},
        });
    }

    async viewWarehouse(warehouseId) {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Almacen',
            res_model: 'stock.warehouse',
            view_mode: 'form',
            res_id: warehouseId,
            context: {},
        });
    }
}

registry.category("actions").add("mgv_ecuador_logistics_map.dashboard", EcuadorLogisticsMap);

export default EcuadorLogisticsMap;
