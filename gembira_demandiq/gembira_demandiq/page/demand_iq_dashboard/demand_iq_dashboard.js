frappe.pages["demand-iq-dashboard"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("DemandIQ Dashboard"),
        single_column: true
    });

    const PAGE_LENGTH = 50;
    const state = {
        from_date: "2025-08-10",
        to_date: "2025-11-07",
        warehouse: "",
        page: 1,
        page_length: PAGE_LENGTH,

        filters: {
            item_code: "",
            item_name: "",
            warehouse_filter: "",
            demand_pattern: ""
        },
        applied_filters: null,

        data: null,
        loading: false,
        analysis_loading: false,
        exporting: false,
        request_id: 0,
        methodology: null,
        methodology_loading: false,
        methodology_loaded: false,
        active_tab: "demand",
        phase2_data: {},
        phase2_loading: {},
        phase2_request_id: {},
        phase2_errors: {},
        phase2_filters: {},
        phase2_jobs: {},
        context_version: 0,
        phase2_filter_timers: {}
    };

    // =====================================================
    // CSS
    // =====================================================

    const css = `
        .demandiq-dashboard {
            padding: 8px 0 28px;
            color: var(--text-color);
        }

        .demandiq-toolbar {
            display: flex;
            flex-wrap: wrap;
            align-items: flex-end;
            gap: 12px;
            padding: 16px;
            margin-bottom: 18px;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 10px;
        }

        .demandiq-filter {
            display: flex;
            flex-direction: column;
            gap: 6px;
            min-width: 170px;
            flex: 1;
        }

        .demandiq-filter label {
            font-size: 12px;
            font-weight: 600;
            color: var(--text-muted);
        }

        .demandiq-filter input,
        .demandiq-filter select {
            width: 100%;
            height: 36px;
            padding: 6px 10px;
            border: 1px solid var(--border-color);
            border-radius: 6px;
            background: var(--control-bg);
            color: var(--text-color);
        }

        .demandiq-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }

        .demandiq-actions button {
            height: 36px;
        }

        .demandiq-kpis {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 14px;
            margin-bottom: 18px;
        }

        .demandiq-card {
            min-width: 0;
            padding: 18px;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 10px;
        }

        .demandiq-kpi-label {
            color: var(--text-muted);
            font-size: 12px;
            margin-bottom: 9px;
        }

        .demandiq-kpi-value {
            font-size: 26px;
            line-height: 1.2;
            font-weight: 700;
            letter-spacing: -0.5px;
            overflow-wrap: anywhere;
        }

        .demandiq-section-title {
            font-size: 15px;
            font-weight: 650;
            margin: 0 0 16px;
        }

        .demandiq-pattern-layout {
            display: grid;
            grid-template-columns: minmax(0, 1fr) 160px;
            gap: 20px;
            align-items: center;
        }

        .demandiq-pattern-row {
            display: grid;
            grid-template-columns: 165px minmax(50px, 1fr) 75px;
            gap: 12px;
            align-items: center;
            margin: 13px 0;
            font-size: 12px;
        }

        .demandiq-pattern-name {
            color: var(--text-muted);
            overflow-wrap: anywhere;
        }

        .demandiq-bar-track {
            height: 9px;
            background: var(--subtle-fg);
            opacity: 0.22;
            border-radius: 10px;
            overflow: hidden;
        }

        .demandiq-bar {
            height: 100%;
            min-width: 0;
            border-radius: 10px;
            background: var(--primary);
        }

        .demandiq-pattern-count {
            text-align: right;
            font-weight: 600;
            font-variant-numeric: tabular-nums;
        }

        .demandiq-pattern-total {
            text-align: center;
            padding: 12px;
            border-left: 1px solid var(--border-color);
        }

        .demandiq-pattern-total strong {
            display: block;
            font-size: 25px;
        }

        .demandiq-pattern-total span {
            color: var(--text-muted);
            font-size: 11px;
        }

        .demandiq-table-card {
            margin-top: 18px;
            padding: 18px;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 10px;
        }

        .demandiq-table-heading {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 10px;
            margin-bottom: 14px;
        }

        .demandiq-table-heading .demandiq-section-title {
            margin: 0;
        }

        .demandiq-table-wrap {
            width: 100%;
            overflow-x: auto;
        }

        .demandiq-table {
            width: 100%;
            min-width: 1250px;
            border-collapse: collapse;
            font-size: 12px;
        }

        .demandiq-table th {
            padding: 11px 9px;
            text-align: left;
            white-space: nowrap;
            color: var(--text-muted);
            font-weight: 600;
            background: var(--subtle-fg);
            border-bottom: 1px solid var(--border-color);
        }

        .demandiq-table td {
            padding: 11px 9px;
            border-bottom: 1px solid var(--border-color);
            white-space: nowrap;
        }

        .demandiq-table tr:last-child td {
            border-bottom: 0;
        }

        .demandiq-table .numeric {
            text-align: right;
            font-variant-numeric: tabular-nums;
        }

        .demandiq-table .item-code {
            font-weight: 650;
        }

        .demandiq-table .item-name {
            max-width: 260px;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .demandiq-pattern-tag {
            display: inline-block;
            padding: 3px 7px;
            border-radius: 5px;
            background: var(--subtle-fg);
            font-size: 10px;
            font-weight: 650;
        }

        .demandiq-table-footer {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
            margin-top: 16px;
            color: var(--text-muted);
            font-size: 12px;
        }

        .demandiq-pagination {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .demandiq-empty,
        .demandiq-loading {
            padding: 36px 16px;
            text-align: center;
            color: var(--text-muted);
        }

        .demandiq-empty-state {
            padding: 54px 20px;
            text-align: center;
            color: var(--text-muted);
            background: var(--card-bg);
            border: 1px dashed var(--border-color);
            border-radius: 10px;
        }

        .demandiq-empty-state .fa {
            display: block;
            margin-bottom: 12px;
            font-size: 30px;
            opacity: 0.55;
        }

        .demandiq-empty-state strong {
            display: block;
            margin-bottom: 6px;
            color: var(--text-color);
            font-size: 15px;
        }

        .demandiq-filter-row th {
            padding: 7px 6px;
            background: var(--card-bg);
            border-bottom: 1px solid var(--border-color);
        }

        .demandiq-column-filter {
            width: 100%;
            min-width: 90px;
            height: 30px;
            padding: 4px 7px;
            border: 1px solid var(--border-color);
            border-radius: 5px;
            background: var(--control-bg);
            color: var(--text-color);
            font-size: 11px;
        }

        .demandiq-filter-hint {
            color: var(--text-muted);
            font-size: 11px;
        }

        .demandiq-help {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 14px;
            height: 14px;
            margin-left: 4px;
            border: 1px solid var(--text-muted);
            border-radius: 50%;
            color: var(--text-muted);
            font-size: 9px;
            font-weight: 700;
            cursor: help;
            vertical-align: 1px;
        }

        .demandiq-pattern-tag {
            cursor: help;
        }

        .demandiq-table-heading-actions {
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }

        .demandiq-error {
            padding: 14px;
            margin-bottom: 16px;
            border: 1px solid var(--red-400);
            border-radius: 8px;
            color: var(--red-600);
            background: var(--bg-light-gray);
        }

        .demandiq-loading-overlay {
            opacity: 0.55;
            pointer-events: none;
        }

        .demandiq-tabs {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin: 0 0 16px;
            padding: 5px;
            background: var(--subtle-fg);
            border-radius: 9px;
        }

        .demandiq-tab-button {
            border: 0;
            border-radius: 6px;
            padding: 9px 14px;
            background: transparent;
            color: var(--text-muted);
            font-size: 12px;
            font-weight: 600;
        }

        .demandiq-tab-button.active {
            background: var(--card-bg);
            color: var(--text-color);
            box-shadow: 0 1px 3px rgba(0,0,0,.10);
        }

        .demandiq-tab-panel {
            display: none;
        }

        .demandiq-tab-panel.active {
            display: block;
        }

        .demandiq-phase2-toolbar {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            margin-bottom: 14px;
        }

        .demandiq-phase2-toolbar input {
            min-width: 220px;
            max-width: 340px;
            height: 34px;
            padding: 6px 10px;
            border: 1px solid var(--border-color);
            border-radius: 6px;
            background: var(--control-bg);
            color: var(--text-color);
        }

        .demandiq-phase2-kpis {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 12px;
            margin-bottom: 16px;
        }

        .demandiq-phase2-table {
            width: 100%;
            min-width: 1180px;
            border-collapse: collapse;
            font-size: 11px;
        }

        .demandiq-phase2-table th,
        .demandiq-phase2-table td {
            padding: 9px 8px;
            border-bottom: 1px solid var(--border-color);
            white-space: nowrap;
            text-align: left;
        }

        .demandiq-phase2-table .demandiq-filter-row th {
            padding: 5px 6px;
            background: var(--control-bg);
        }
        .demandiq-phase2-table .demandiq-filter-row input {
            width: 100%;
            min-width: 72px;
            padding: 4px 6px;
            font-size: 11px;
            border: 1px solid var(--border-color);
            border-radius: 4px;
            background: var(--card-bg);
            color: var(--text-color);
        }

        .demandiq-phase2-table th {
            color: var(--text-muted);
            background: var(--subtle-fg);
            font-weight: 650;
        }

        .demandiq-phase2-table td.numeric,
        .demandiq-phase2-table th.numeric {
            text-align: right;
            font-variant-numeric: tabular-nums;
        }

        .demandiq-phase2-table-wrap {
            width: 100%;
            overflow-x: auto;
        }

        .demandiq-phase2-status {
            display: inline-block;
            padding: 3px 7px;
            border-radius: 5px;
            background: var(--subtle-fg);
            font-size: 10px;
            font-weight: 650;
        }

        .demandiq-phase2-pagination {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .demandiq-phase2-footer {
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 10px;
            margin-top: 14px;
            color: var(--text-muted);
            font-size: 11px;
        }

        .demandiq-tab-intro {
            margin: 0 0 14px;
            color: var(--text-muted);
            font-size: 12px;
            line-height: 1.5;
        }

        .demandiq-financial-note {
            padding: 11px 13px;
            margin: 0 0 14px;
            border: 1px solid var(--border-color);
            border-radius: 7px;
            color: var(--text-muted);
            background: var(--subtle-fg);
            font-size: 11px;
            line-height: 1.55;
        }

        .demandiq-financial-detail-button {
            padding: 3px 7px;
            font-size: 10px;
        }

        .demandiq-financial-detail-row td {
            padding: 12px !important;
            white-space: normal !important;
            background: var(--bg-color);
        }

        .demandiq-financial-detail {
            min-width: 680px;
        }

        .demandiq-financial-detail h5 {
            margin: 0 0 9px;
            font-size: 12px;
            font-weight: 650;
        }

        .demandiq-financial-detail table {
            width: 100%;
            border-collapse: collapse;
            font-size: 11px;
        }

        .demandiq-financial-detail th,
        .demandiq-financial-detail td {
            padding: 7px;
            border: 1px solid var(--border-color);
            text-align: left;
            white-space: nowrap;
        }

        .demandiq-financial-detail th {
            color: var(--text-muted);
            background: var(--subtle-fg);
        }

        .demandiq-financial-detail .numeric {
            text-align: right;
            font-variant-numeric: tabular-nums;
        }

        @media (max-width: 900px) {
            .demandiq-phase2-kpis {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }

        @media (max-width: 600px) {
            .demandiq-tab-button {
                flex: 1 1 calc(50% - 6px);
            }

            .demandiq-phase2-kpis {
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 8px;
            }
        }

        .demandiq-methodology-toolbar {
            display: flex;
            justify-content: flex-end;
            margin: -6px 0 14px;
        }

        .demandiq-methodology-panel {
            margin-bottom: 18px;
            padding: 18px;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 10px;
        }

        .demandiq-methodology-panel[hidden] {
            display: none !important;
        }

        .demandiq-methodology-heading {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 12px;
            margin-bottom: 16px;
        }

        .demandiq-methodology-heading h3 {
            margin: 0 0 5px;
            font-size: 15px;
            font-weight: 650;
        }

        .demandiq-methodology-subtitle,
        .demandiq-methodology-description {
            color: var(--text-muted);
            font-size: 12px;
            line-height: 1.55;
        }

        .demandiq-methodology-grid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 14px;
        }

        .demandiq-methodology-section {
            min-width: 0;
            padding: 15px;
            border: 1px solid var(--border-color);
            border-radius: 8px;
            background: var(--bg-color);
        }

        .demandiq-methodology-section h4 {
            margin: 0 0 7px;
            font-size: 13px;
            font-weight: 650;
        }

        .demandiq-methodology-section p {
            margin: 0 0 12px;
        }

        .demandiq-methodology-list {
            display: grid;
            gap: 10px;
            margin: 0;
        }

        .demandiq-methodology-item {
            padding-top: 9px;
            border-top: 1px solid var(--border-color);
        }

        .demandiq-methodology-item:first-child {
            padding-top: 0;
            border-top: 0;
        }

        .demandiq-methodology-item-head {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            gap: 12px;
            margin-bottom: 3px;
        }

        .demandiq-methodology-item-head strong {
            font-size: 12px;
        }

        .demandiq-methodology-value {
            flex-shrink: 0;
            font-weight: 700;
            font-variant-numeric: tabular-nums;
        }

        .demandiq-methodology-item p {
            margin: 0;
            color: var(--text-muted);
            font-size: 11px;
            line-height: 1.5;
        }

        .demandiq-methodology-subheading {
            margin: 14px 0 8px;
            font-size: 12px;
            font-weight: 650;
        }

        .demandiq-methodology-formula {
            padding: 9px 10px;
            margin-top: 7px;
            border-radius: 6px;
            background: var(--subtle-fg);
            font-size: 11px;
            line-height: 1.5;
            overflow-wrap: anywhere;
        }

        .demandiq-methodology-notes {
            display: grid;
            gap: 6px;
            padding-left: 18px;
            margin: 8px 0 0;
            color: var(--text-muted);
            font-size: 11px;
            line-height: 1.5;
        }

        .demandiq-methodology-weight {
            margin: 8px 0;
        }

        .demandiq-methodology-weight-track {
            height: 7px;
            margin-top: 5px;
            overflow: hidden;
            border-radius: 10px;
            background: var(--subtle-fg);
        }

        .demandiq-methodology-weight-fill {
            height: 100%;
            border-radius: 10px;
            background: var(--primary);
        }

        @media (max-width: 900px) {
            .demandiq-methodology-grid {
                grid-template-columns: 1fr;
            }
            .demandiq-kpis {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }

        @media (max-width: 600px) {
            .demandiq-kpis {
                grid-template-columns: 1fr 1fr;
                gap: 8px;
            }

            .demandiq-card {
                padding: 13px;
            }

            .demandiq-kpi-value {
                font-size: 21px;
            }

            .demandiq-pattern-layout {
                grid-template-columns: 1fr;
            }

            .demandiq-pattern-total {
                border-left: 0;
                border-top: 1px solid var(--border-color);
                padding-top: 14px;
            }

            .demandiq-pattern-row {
                grid-template-columns: 115px minmax(30px, 1fr) 55px;
                gap: 7px;
            }
        }
    `;

    frappe.dom.set_style(css);

    // =====================================================
    // PAGE ROOT
    // =====================================================

    const root = $(`
        <div class="demandiq-dashboard">

            <div class="demandiq-toolbar">

                <div class="demandiq-filter">
                    <label>${__("Tanggal Awal")}</label>
                    <input type="date" class="demandiq-from-date">
                </div>

                <div class="demandiq-filter">
                    <label>${__("Tanggal Akhir")}</label>
                    <input type="date" class="demandiq-to-date">
                </div>

                <div class="demandiq-filter">
                    <label>${__("Gudang")}</label>
                    <select class="demandiq-warehouse">
                        <option value="">
                            ${__("Semua Toko")}
                        </option>
                    </select>
                </div>

                <div class="demandiq-actions">

                    <button class="btn btn-primary demandiq-apply">
                        <i class="fa fa-filter"></i>
                        ${__("Terapkan Filter")}
                    </button>

                </div>

            </div>

            <nav class="demandiq-tabs" role="tablist" aria-label="${__("Menu Analisis DemandIQ")}">
                <button type="button" class="demandiq-tab-button active" data-tab="demand" role="tab" aria-selected="true">${__("Profil Penjualan")}</button>
                <button type="button" class="demandiq-tab-button" data-tab="availability" role="tab" aria-selected="false">${__("Ketersediaan Stok")}</button>
                <button type="button" class="demandiq-tab-button" data-tab="quality" role="tab" aria-selected="false">${__("Analisis Stockout")}</button>
                <button type="button" class="demandiq-tab-button" data-tab="impact" role="tab" aria-selected="false">${__("Dampak Stockout")}</button>
            </nav>

            <section class="demandiq-tab-panel active" data-tab-panel="demand">
                <div class="demandiq-methodology-toolbar">
                    <button class="btn btn-default btn-sm demandiq-methodology-toggle" data-methodology-tab="demand" aria-expanded="false">
                        <i class="fa fa-book"></i> ${__("Metodologi Perhitungan")}
                    </button>
                </div>
                <section class="demandiq-methodology-panel" data-methodology-panel="demand" hidden></section>
                <div class="demandiq-content">
                <div class="demandiq-empty-state">
                    <i class="fa fa-filter"></i>
                    <strong>${__("Siap Menganalisis Penjualan")}</strong>
                    <span>${__("Pilih filter, lalu klik Terapkan Filter untuk memuat data DemandIQ.")}</span>
                </div>
                </div>
            </section>

            <section class="demandiq-tab-panel" data-tab-panel="availability">
                <p class="demandiq-tab-intro">${__("Kalender status stok harian berdasarkan rekonstruksi Stock Ledger Entry. Saldo ditampilkan per SKU dan gudang; kuantitas tidak dijumlahkan lintas SKU.")}</p>
                <div class="demandiq-methodology-toolbar">
                    <button class="btn btn-default btn-sm demandiq-methodology-toggle" data-methodology-tab="availability" aria-expanded="false"><i class="fa fa-book"></i> ${__("Metodologi Perhitungan")}</button>
                </div>
                <section class="demandiq-methodology-panel" data-methodology-panel="availability" hidden></section>
                <div class="demandiq-phase2-content" data-phase2-content="availability">
                    <div class="demandiq-empty-state"><strong>${__("Ketersediaan Stok")}</strong>${__("Pilih filter lalu klik Terapkan Filter untuk memuat analisis.")}</div>
                </div>
            </section>

            <section class="demandiq-tab-panel" data-tab-panel="quality">
                <p class="demandiq-tab-intro">${__("Mengukur hari tersedia, hari stockout, saldo negatif, cakupan data, dan penjualan yang tercatat pada hari stockout.")}</p>
                <div class="demandiq-methodology-toolbar">
                    <button class="btn btn-default btn-sm demandiq-methodology-toggle" data-methodology-tab="quality" aria-expanded="false"><i class="fa fa-book"></i> ${__("Metodologi Perhitungan")}</button>
                </div>
                <section class="demandiq-methodology-panel" data-methodology-panel="quality" hidden></section>
                <div class="demandiq-phase2-content" data-phase2-content="quality">
                    <div class="demandiq-empty-state"><strong>${__("Analisis Stockout")}</strong>${__("Pilih filter lalu klik Terapkan Filter untuk memuat analisis.")}</div>
                </div>
            </section>

            <section class="demandiq-tab-panel" data-tab-panel="impact">
                <p class="demandiq-tab-intro">${__("Pemeringkatan SKU dan gudang berdasarkan paparan stockout, frekuensi penjualan, dan irisan hari penjualan dengan stockout.")}</p>
                <div class="demandiq-methodology-toolbar">
                    <button class="btn btn-default btn-sm demandiq-methodology-toggle" data-methodology-tab="impact" aria-expanded="false"><i class="fa fa-book"></i> ${__("Metodologi Perhitungan")}</button>
                </div>
                <section class="demandiq-methodology-panel" data-methodology-panel="impact" hidden></section>
                <div class="demandiq-phase2-content" data-phase2-content="impact">
                    <div class="demandiq-empty-state"><strong>${__("Dampak Stockout")}</strong>${__("Pilih filter lalu klik Terapkan Filter untuk memuat analisis.")}</div>
                </div>
            </section>

        </div>
    `);

    $(page.main).empty().append(root);

    root.find(".demandiq-from-date").val(state.from_date);
    root.find(".demandiq-to-date").val(state.to_date);

    // =====================================================
    // HELPERS
    // =====================================================

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, function (char) {
            return {
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#039;"
            }[char];
        });
    }

    function formatNumber(value, decimals = 0) {
        const number = Number(value ?? 0);

        if (!Number.isFinite(number)) {
            return "-";
        }

        return number.toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals
        });
    }

    function getPatternLabel(pattern) {
        const labels = {
            SMOOTH: __("Stabil"),
            ERRATIC: __("Tidak Stabil"),
            INTERMITTENT: __("Terputus-putus"),
            LUMPY: __("Jarang dan Tidak Stabil"),
            INSUFFICIENT_HISTORY: __("Riwayat Belum Cukup"),
            RETURN_ONLY: __("Hanya Retur"),
            NO_POSITIVE_SALES: __("Tidak Ada Penjualan Positif")
        };

        return labels[pattern] || pattern || "-";
    }

    const PATTERN_HELP = {
        SMOOTH: __("Penjualan terjadi cukup rutin dan jumlah barang yang terjual relatif stabil."),
        ERRATIC: __("Penjualan cukup sering terjadi, tetapi jumlah barang yang terjual naik-turun cukup besar."),
        INTERMITTENT: __("Penjualan jarang terjadi, tetapi ketika terjadi jumlahnya relatif tidak banyak berubah."),
        LUMPY: __("Penjualan jarang terjadi dan jumlah barang yang terjual juga sangat berubah-ubah."),
        INSUFFICIENT_HISTORY: __("Riwayat penjualan belum cukup untuk menentukan pola penjualan dengan memadai."),
        RETURN_ONLY: __("Selama periode analisis, yang tercatat hanya pengembalian barang. Tidak ditemukan penjualan positif."),
        NO_POSITIVE_SALES: __("Selama periode analisis, tidak ditemukan penjualan barang dengan jumlah lebih dari nol. Ini tidak otomatis berarti barang tidak diminati; barang mungkin tidak tersedia atau belum ada transaksi." )
    };

    const TERM_HELP = {
        item_code: __("Kode unik barang di sistem."),
        item_name: __("Nama atau deskripsi barang sesuai Item Master."),
        warehouse: __("Gudang atau toko tempat penjualan barang tercatat."),
        demand_pattern: __("Pengelompokan pola penjualan berdasarkan frekuensi dan variasi penjualan."),
        gross_demand_qty: __("Total kuantitas penjualan sebelum dikurangi barang retur."),
        return_qty: __("Total kuantitas barang yang dikembalikan pelanggan."),
        net_demand_qty: __("Penjualan kotor dikurangi kuantitas retur."),
        average_daily_demand: __("Rata-rata kuantitas penjualan bersih per hari kalender selama periode analisis."),
        adi: __("Interval Penjualan Rata-rata (ADI): rata-rata jarak hari antarhari yang memiliki penjualan positif. Nilai lebih tinggi berarti penjualan lebih jarang."),
        nonzero_demand_cv_squared: __("CV²: ukuran seberapa besar perubahan jumlah penjualan pada hari-hari yang memiliki penjualan positif. Nilai lebih tinggi berarti jumlah penjualan lebih tidak stabil."),
        sales_days: __("Jumlah hari dalam periode analisis ketika terdapat penjualan positif."),
        transaction_days: __("Jumlah hari yang memiliki catatan transaksi dalam agregasi DemandIQ."),
        positive_demand_qty_sum: __("Total kuantitas penjualan positif; retur tidak dihitung sebagai penjualan."),
        adi_threshold: __("Batas ADI 1,32 digunakan untuk membedakan pola penjualan yang relatif sering dan yang jarang terjadi."),
        cv_threshold: __("Batas CV² 0,49 digunakan untuk membedakan variasi jumlah penjualan yang relatif rendah dan tinggi.")
    };

    function helpIcon(text) {
        return `<span class="demandiq-help" title="${escapeHtml(text)}" aria-label="${escapeHtml(text)}">?</span>`;
    }

    function getFilterArgs() {
        const filters = state.applied_filters || {};
        return {
            item_code: filters.item_code || "",
            item_name: filters.item_name || "",
            warehouse_filter: filters.warehouse_filter || "",
            demand_pattern: filters.demand_pattern || ""
        };
    }

    function callDashboard(args) {
        return new Promise((resolve, reject) => {
            frappe.call({
                method: "gembira_demandiq.api.dashboard.get_dashboard_data",
                args,
                callback: response => {
                    if (response && response.message) resolve(response.message);
                    else reject(new Error("Empty response from DemandIQ."));
                },
                error: reject
            });
        });
    }

    // =====================================================
    // METHODOLOGY CONFIGURATION
    // =====================================================

    function formatMethodologyValue(parameter) {
        const value = Number(parameter.value);
        const unit = parameter.unit || "";

        if (!Number.isFinite(value)) {
            return escapeHtml(parameter.value ?? "-");
        }

        const formatted = formatNumber(value, Number.isInteger(value) ? 0 : 2);

        if (unit === "%") return `${formatted}%`;
        if (unit === "ratio") return formatted;
        if (unit === "sales days") return `${formatted} ${__("days")}`;

        return unit ? `${formatted} ${escapeHtml(unit)}` : formatted;
    }

    function renderMethodologyParameters(parameters) {
        if (!Array.isArray(parameters) || !parameters.length) return "";

        return `
            <div class="demandiq-methodology-list">
                ${parameters.map(parameter => `
                    <div class="demandiq-methodology-item">
                        <div class="demandiq-methodology-item-head">
                            <strong>${escapeHtml(parameter.label || parameter.key || "")}</strong>
                            <span class="demandiq-methodology-value">${formatMethodologyValue(parameter)}</span>
                        </div>
                        <p>${escapeHtml(parameter.description || "")}</p>
                    </div>
                `).join("")}
            </div>
        `;
    }

    function renderMethodologyFormulas(formulas) {
        if (!Array.isArray(formulas) || !formulas.length) return "";

        return `
            <h5 class="demandiq-methodology-subheading">${__("Calculation Formulas")}</h5>
            ${formulas.map(formula => `
                <div class="demandiq-methodology-item">
                    <strong>${escapeHtml(formula.label || "")}</strong>
                    <div class="demandiq-methodology-formula">${escapeHtml(formula.formula || "")}</div>
                    ${formula.description ? `<p>${escapeHtml(formula.description)}</p>` : ""}
                </div>
            `).join("")}
        `;
    }

    function renderMethodologyNotes(notes) {
        if (!Array.isArray(notes) || !notes.length) return "";

        return `
            <h5 class="demandiq-methodology-subheading">${__("Important Notes & Limitations")}</h5>
            <ul class="demandiq-methodology-notes">
                ${notes.map(note => `<li>${escapeHtml(note)}</li>`).join("")}
            </ul>
        `;
    }

    function renderMethodologyRows(rows, key, heading, detailKey) {
        if (!Array.isArray(rows) || !rows.length) return "";

        return `
            <h5 class="demandiq-methodology-subheading">${escapeHtml(heading)}</h5>
            <div class="demandiq-methodology-list">
                ${rows.map(row => `
                    <div class="demandiq-methodology-item">
                        <div class="demandiq-methodology-item-head">
                            <strong>${escapeHtml(row[key] || "")}</strong>
                            ${row.minimum_score !== undefined
                                ? `<span class="demandiq-methodology-value">${key === "level" && row.raw_level === "LOW" ? __("Skor <") : __("Skor ≥")} ${formatNumber(row.minimum_score, 0)}</span>`
                                : ""}
                        </div>
                        ${row.condition ? `<div class="demandiq-methodology-formula">${escapeHtml(row.condition)}</div>` : ""}
                        <p>${escapeHtml(row[detailKey] || "")}</p>
                    </div>
                `).join("")}
            </div>
        `;
    }

    function renderMethodologyWeights(rows) {
        if (!Array.isArray(rows) || !rows.length) return "";

        return `
            <h5 class="demandiq-methodology-subheading">${__("Impact Score Weights")}</h5>
            ${rows.map(row => {
                const percentage = Math.max(0, Math.min(100, Number(row.percentage || 0)));
                return `
                    <div class="demandiq-methodology-weight">
                        <div class="demandiq-methodology-item-head">
                            <strong>${escapeHtml(row.label || row.key || "")}</strong>
                            <span class="demandiq-methodology-value">${formatNumber(percentage, 0)}%</span>
                        </div>
                        <div class="demandiq-methodology-weight-track">
                            <div class="demandiq-methodology-weight-fill" style="width:${percentage.toFixed(2)}%"></div>
                        </div>
                        <p>${escapeHtml(row.description || "")}</p>
                    </div>
                `;
            }).join("")}
        `;
    }

    // Column-level methodology guide. Descriptions are aligned with the active
    // repository calculations in demand_profile, stock_availability,
    // stockout_quality, stockout_impact and stockout_financial_impact.
    const METHODOLOGY_COLUMN_GUIDE = {
        demand: [
            { key: "item_code", label: "Item Code", definition: "Kode barang pada master Item ERPNext. Satu baris profil mewakili kombinasi barang dan gudang.", calculation: "Diambil dari item_code pada hasil agregasi transaksi penjualan yang sudah dikirim (submitted).", interpretation: "Gunakan untuk mengidentifikasi SKU yang dianalisis." },
            { key: "item_name", label: "Item Name", definition: "Nama atau deskripsi barang dari master Item.", calculation: "Nilai identitas barang yang menyertai item_code; bukan hasil perhitungan statistik.", interpretation: "Membantu mengenali barang tanpa mengubah dasar perhitungan." },
            { key: "warehouse", label: "Gudang", definition: "Gudang yang menjadi ruang lingkup profil penjualan.", calculation: "Diambil dari gudang pada baris transaksi penjualan yang diagregasi.", interpretation: "Profil dihitung per kombinasi SKU-gudang, bukan digabung lintas gudang." },
            { key: "demand_pattern", label: "Pola Penjualan", definition: "Klasifikasi pola penjualan berdasarkan frekuensi hari penjualan dan variasi kuantitas harian positif.", calculation: "Menggunakan ADI dan CV². ADI ≥ 1,32 berarti intermittent; CV² ≥ 0,49 berarti variasi tinggi. Minimal 3 hari penjualan positif diperlukan untuk klasifikasi reguler.", interpretation: "Smooth: sering dan stabil; Erratic: sering tetapi bervariasi; Intermittent: jarang dan relatif stabil; Lumpy: jarang dan bervariasi. Riwayat tidak cukup, retur saja, dan tanpa penjualan positif memiliki status tersendiri." },
            { key: "gross_demand_qty", label: "Penjualan Kotor", definition: "Total kuantitas penjualan positif sebelum dikurangi retur.", calculation: "Penjumlahan kuantitas penjualan non-retur dari Sales Invoice yang submitted selama periode analisis.", interpretation: "Mewakili penjualan yang tercatat. Ini bukan estimasi permintaan yang tidak terpenuhi saat stockout." },
            { key: "return_qty", label: "Returns", definition: "Total kuantitas retur penjualan selama periode analisis.", calculation: "Penjumlahan kuantitas transaksi Sales Invoice return yang submitted, dinormalisasi sebagai kuantitas retur positif.", interpretation: "Ditampilkan terpisah agar pengaruh retur terlihat. Retur tidak dihitung sebagai hari penjualan positif." },
            { key: "net_demand_qty", label: "Penjualan Bersih", definition: "Penjualan kotor setelah dikurangi kuantitas retur.", calculation: "Penjualan Bersih = Penjualan Kotor − Returns.", interpretation: "Menunjukkan kuantitas bersih tercatat. Klasifikasi pola tetap menggunakan kuantitas penjualan kotor harian positif." },
            { key: "average_daily_demand", label: "Rata-rata / Hari", definition: "Rata-rata penjualan kotor per hari kalender dalam rentang analisis.", calculation: "Penjualan Kotor ÷ jumlah hari kalender inklusif dari tanggal awal sampai tanggal akhir. Hari tanpa penjualan diperlakukan sebagai nol.", interpretation: "Menggambarkan rata-rata penjualan harian pada seluruh periode, bukan hanya hari yang terjadi penjualan." },
            { key: "adi", label: "ADI", definition: "Average Demand Interval: rata-rata jarak hari kalender per hari penjualan positif.", calculation: "ADI = jumlah hari kalender ÷ jumlah hari dengan penjualan kotor positif.", interpretation: "Nilai lebih besar berarti penjualan lebih jarang. Tidak tersedia bila tidak ada hari penjualan positif." },
            { key: "nonzero_demand_cv_squared", label: "CV²", definition: "Koefisien variasi kuadrat dari kuantitas penjualan harian positif.", calculation: "CV² = (simpangan baku populasi kuantitas harian positif ÷ rata-rata kuantitas harian positif)². Hari tanpa penjualan tidak masuk perhitungan CV².", interpretation: "Nilai lebih besar menunjukkan kuantitas pada hari penjualan lebih bervariasi. Membutuhkan sedikitnya dua hari penjualan positif untuk dihitung." },
            { key: "sales_days", label: "Hari Penjualan", definition: "Jumlah hari kalender yang memiliki penjualan kotor positif.", calculation: "Menghitung tanggal unik dengan total kuantitas penjualan non-retur harian lebih dari nol.", interpretation: "Menjadi dasar ADI, frekuensi penjualan, dan kelayakan klasifikasi pola." }
        ],
        availability: [
            { key: "posting_date", label: "Tanggal", definition: "Tanggal kalender yang diringkas untuk pasangan SKU-gudang.", calculation: "Setiap tanggal dalam rentang analisis diproses sebagai satu unit rekonstruksi saldo harian.", interpretation: "Baris menunjukkan kondisi stok harian, bukan satu transaksi ledger individual." },
            { key: "item_code", label: "Kode Barang", definition: "Kode SKU yang saldo dan pergerakannya direkonstruksi.", calculation: "Diambil dari pasangan item-gudang yang ditemukan dalam cakupan analisis.", interpretation: "Identitas barang untuk membaca rekam stok harian." },
            { key: "item_name", label: "Nama Barang", definition: "Nama atau deskripsi SKU dari master Item.", calculation: "Metadata master Item; tidak dihitung dari ledger.", interpretation: "Label identifikasi barang." },
            { key: "warehouse", label: "Gudang", definition: "Gudang tempat pergerakan dan saldo stok dihitung.", calculation: "Diambil dari warehouse pada Stock Ledger Entry.", interpretation: "Saldo tidak digabung antar-gudang." },
            { key: "opening_balance", label: "Saldo Awal", definition: "Saldo stok tepat sebelum pergerakan pada tanggal tersebut.", calculation: "Menggunakan saldo penutupan sebelumnya atau saldo ledger terakhir sebelum tanggal awal. Jika saldo awal tidak dapat dibuktikan, nilainya tidak diketahui.", interpretation: "Menjadi titik awal rekonstruksi saldo intrahari." },
            { key: "incoming_qty", label: "Barang Masuk", definition: "Total kuantitas pergerakan masuk pada tanggal tersebut.", calculation: "Akumulasi kuantitas masuk dari baris Stock Ledger Entry hari itu berdasarkan perubahan aktual saldo transaksi.", interpretation: "Menunjukkan arus masuk; tidak selalu sama dengan satu jenis dokumen transaksi." },
            { key: "outgoing_qty", label: "Barang Keluar", definition: "Total kuantitas pergerakan keluar pada tanggal tersebut.", calculation: "Akumulasi nilai absolut kuantitas keluar dari baris Stock Ledger Entry hari itu.", interpretation: "Ditampilkan sebagai kuantitas keluar positif." },
            { key: "net_movement_qty", label: "Pergerakan Bersih", definition: "Perubahan kuantitas bersih dari pergerakan ledger reguler.", calculation: "Pergerakan Bersih = Barang Masuk − Barang Keluar; penyesuaian rekonsiliasi dan penyesuaian tak terjelaskan dicatat terpisah dalam rekonstruksi saldo.", interpretation: "Nilai positif menambah stok; negatif mengurangi stok." },
            { key: "minimum_balance", label: "Saldo Minimum", definition: "Saldo terendah yang teramati pada awal hari atau setelah transaksi intrahari.", calculation: "Nilai minimum dari Saldo Awal dan saldo setelah setiap transaksi ledger pada tanggal tersebut.", interpretation: "Dipakai untuk klasifikasi ketersediaan. Saldo akhir positif tidak menghapus kejadian saldo sempat habis di tengah hari." },
            { key: "closing_balance", label: "Saldo Akhir", definition: "Saldo stok setelah seluruh pergerakan hari tersebut.", calculation: "Saldo transaksi terakhir pada tanggal itu; menjadi dasar saldo awal hari berikutnya.", interpretation: "Menunjukkan posisi akhir hari, berbeda dari Saldo Minimum." },
            { key: "availability_status", label: "Status", definition: "Klasifikasi stok harian berdasarkan Saldo Minimum dan toleransi saldo.", calculation: "AVAILABLE jika minimum > 0,000001; STOCKOUT jika minimum berada pada rentang −0,000001 sampai 0,000001; NEGATIVE_STOCK jika minimum < −0,000001; UNKNOWN jika saldo minimum tidak dapat ditentukan.", interpretation: "Status menjelaskan kondisi terburuk yang teramati pada hari tersebut. UNKNOWN bukan berarti stok habis." },
            { key: "availability_source", label: "Sumber Saldo", definition: "Asal saldo awal yang dipakai untuk memulai rekonstruksi harian.", calculation: "Mengikuti metadata sumber saldo awal, misalnya saldo ledger sebelum periode atau saldo yang dibawa dari hari sebelumnya.", interpretation: "Membantu menilai keterlacakan saldo. Sumber ini bukan jenis transaksi masuk/keluar." },
            { key: "ledger_rows", label: "Baris Ledger", definition: "Jumlah baris Stock Ledger Entry yang diproses untuk SKU-gudang pada tanggal tersebut.", calculation: "Counter bertambah satu untuk setiap baris ledger yang masuk ke akumulator harian.", interpretation: "Menunjukkan banyaknya catatan pembentuk rekonstruksi, bukan jumlah unit barang." }
        ],
        quality: [
            { key: "item_code", label: "Kode Barang", definition: "Kode SKU pada profil kualitas stockout.", calculation: "Diambil dari pasangan SKU-gudang yang dianalisis.", interpretation: "Satu profil dihitung untuk satu SKU pada satu gudang." },
            { key: "item_name", label: "Nama Barang", definition: "Nama atau deskripsi SKU dari master Item.", calculation: "Metadata master Item; bukan hasil agregasi.", interpretation: "Identifikasi barang." },
            { key: "warehouse", label: "Gudang", definition: "Gudang tempat kondisi stok dibandingkan dengan penjualan harian.", calculation: "Diambil dari pasangan SKU-gudang dalam analisis.", interpretation: "Hasil satu gudang tidak mewakili gudang lain." },
            { key: "sales_days", label: "Hari Penjualan", definition: "Jumlah hari dengan penjualan kotor positif selama periode.", calculation: "Menghitung hari unik ketika total penjualan kotor harian lebih dari nol.", interpretation: "Menjadi denominator untuk persentase hari penjualan yang beririsan dengan stockout." },
            { key: "available_days", label: "Hari Tersedia", definition: "Jumlah hari dengan status stok AVAILABLE.", calculation: "Menghitung hari kalender yang saldo minimumnya melewati toleransi positif.", interpretation: "Hari stok yang terkonfirmasi tersedia." },
            { key: "stockout_days", label: "Hari Stockout", definition: "Jumlah hari dengan status STOCKOUT, tidak termasuk NEGATIVE_STOCK.", calculation: "Menghitung hari ketika saldo minimum berada pada atau di bawah toleransi nol tetapi tidak lebih rendah dari negatif toleransi.", interpretation: "Hari stok habis tanpa masuk kategori saldo negatif." },
            { key: "negative_stock_days", label: "Hari Stok Negatif", definition: "Jumlah hari dengan saldo minimum lebih kecil dari negatif toleransi.", calculation: "Menghitung hari berstatus NEGATIVE_STOCK.", interpretation: "Dipisahkan dari stockout biasa karena menunjukkan saldo negatif pada ledger." },
            { key: "unknown_days", label: "Hari Tidak Diketahui", definition: "Jumlah hari ketika status ketersediaan tidak dapat dipastikan.", calculation: "Menghitung hari berstatus UNKNOWN karena saldo awal atau saldo minimum tidak dapat dibuktikan.", interpretation: "Hari ini tidak dimasukkan ke denominator availability rate dan stockout rate, tetapi mengurangi cakupan data." },
            { key: "availability_rate", label: "Tingkat Ketersediaan", definition: "Persentase hari tersedia dari seluruh hari dengan status stok yang diketahui.", calculation: "Hari Tersedia ÷ (Hari Tersedia + Hari Stockout + Hari Stok Negatif) × 100%.", interpretation: "Semakin tinggi berarti lebih banyak hari diketahui berada dalam kondisi tersedia. Hari UNKNOWN dikecualikan dari denominator." },
            { key: "stockout_rate", label: "Tingkat Stockout", definition: "Persentase paparan stok habis, termasuk hari saldo negatif, dari hari dengan status diketahui.", calculation: "(Hari Stockout + Hari Stok Negatif) ÷ (Hari Tersedia + Hari Stockout + Hari Stok Negatif) × 100%.", interpretation: "Mengukur paparan stockout pada hari yang statusnya diketahui; bukan estimasi kuantitas penjualan hilang." },
            { key: "availability_coverage_pct", label: "Cakupan Data", definition: "Persentase hari kalender yang status ketersediaan stoknya dapat ditentukan.", calculation: "(Hari Tersedia + Hari Stockout + Hari Stok Negatif) ÷ seluruh Hari Kalender × 100%.", interpretation: "Semakin tinggi berarti semakin banyak periode yang memiliki bukti status stok. UNKNOWN menurunkan cakupan." },
            { key: "sales_days_stockout_pct", label: "Penjualan saat Stockout", definition: "Persentase hari penjualan yang terjadi ketika status stok STOCKOUT atau NEGATIVE_STOCK.", calculation: "(Hari Penjualan saat STOCKOUT + Hari Penjualan saat NEGATIVE_STOCK) ÷ Hari Penjualan × 100%. Jika tidak ada hari penjualan, hasil tidak tersedia.", interpretation: "Menunjukkan irisan kejadian penjualan dengan kondisi stok bermasalah; bukan bukti langsung besarnya permintaan yang tidak terpenuhi." }
        ],
        impact: [
            { key: "item_code", label: "Kode Barang", definition: "Kode SKU yang dinilai dampak stockout-nya.", calculation: "Diambil dari profil SKU-gudang yang dianalisis.", interpretation: "Identitas barang untuk investigasi." },
            { key: "item_name", label: "Nama Barang", definition: "Nama atau deskripsi SKU dari master Item.", calculation: "Metadata master Item.", interpretation: "Identifikasi barang." },
            { key: "warehouse", label: "Gudang", definition: "Gudang tempat paparan stockout dan penjualan diukur.", calculation: "Diambil dari pasangan SKU-gudang.", interpretation: "Skor dan estimasi finansial dihitung per gudang." },
            { key: "demand_pattern", label: "Pola Penjualan", definition: "Klasifikasi pola berdasarkan ADI dan CV² dari profil penjualan.", calculation: "Mengikuti matriks Smooth, Erratic, Intermittent, dan Lumpy; memerlukan minimal tiga hari penjualan positif.", interpretation: "Memberi konteks perilaku penjualan, bukan komponen nilai rupiah." },
            { key: "demand_frequency_pct", label: "Frekuensi Penjualan", definition: "Persentase hari kalender yang memiliki penjualan positif.", calculation: "Hari Penjualan ÷ Hari Kalender × 100%.", interpretation: "Semakin tinggi berarti penjualan tercatat pada lebih banyak hari dalam periode." },
            { key: "stockout_rate", label: "Tingkat Stockout", definition: "Persentase hari paparan stockout termasuk saldo negatif dari hari dengan status stok diketahui.", calculation: "(Hari Stockout + Hari Stok Negatif) ÷ (Hari Tersedia + Hari Stockout + Hari Stok Negatif) × 100%.", interpretation: "Mengukur frekuensi paparan stok bermasalah pada data yang diketahui." },
            { key: "availability_coverage_pct", label: "Cakupan Data", definition: "Persentase hari kalender yang memiliki status ketersediaan stok yang diketahui.", calculation: "Hari dengan status AVAILABLE, STOCKOUT, atau NEGATIVE_STOCK ÷ Hari Kalender × 100%.", interpretation: "Digunakan sebagai syarat kecukupan data. Batas minimum konfigurasi saat ini 80%." },
            { key: "sales_days_stockout_pct", label: "Irisan Penjualan-Stockout", definition: "Persentase hari penjualan yang bertepatan dengan STOCKOUT atau NEGATIVE_STOCK.", calculation: "Hari penjualan pada STOCKOUT atau NEGATIVE_STOCK ÷ seluruh Hari Penjualan × 100%.", interpretation: "Menunjukkan penjualan yang tercatat ketika stok bermasalah; bukan ukuran lost demand." },
            { key: "impact_score", label: "Skor Dampak", definition: "Skor prioritas operasional 0–100 untuk membantu menentukan SKU-gudang yang perlu ditinjau.", calculation: "(Tingkat Stockout × 40%) + (Frekuensi Penjualan × 35%) + (Irisan Penjualan-Stockout × 25%). Setiap input dibatasi pada rentang 0–100.", interpretation: "Skor lebih tinggi berarti kombinasi paparan stockout dan frekuensi penjualan lebih kuat. Skor bukan estimasi lost sales, kerugian finansial, atau rekomendasi jumlah pemesanan." },
            { key: "impact_level", label: "Level Dampak", definition: "Kategori prioritas berdasarkan skor dampak dan persyaratan kualitas data.", calculation: "Ambang skor: Kritis ≥70, Tinggi ≥50, Sedang ≥30, Rendah <30. Confidence dan aturan investigasi dapat menghasilkan Perlu Investigasi atau Data Belum Cukup.", interpretation: "Kategori membantu mengurutkan investigasi. Ambang merupakan aturan screening bisnis, bukan hukum statistik." },
            { key: "confidence_status", label: "Keyakinan Data", definition: "Status apakah data cukup untuk interpretasi skor dampak.", calculation: "Memeriksa minimum cakupan ketersediaan 80% dan minimum tiga hari penjualan positif. Bila syarat belum lengkap, paparan stockout ≥20% dapat ditandai Perlu Investigasi; selain itu Data Belum Cukup.", interpretation: "Confidence menilai kelayakan data, bukan probabilitas bahwa dampak benar-benar terjadi." },
            { key: "estimated_lost_demand_qty", label: "Estimasi Lost Demand", definition: "Estimasi kuantitas penjualan yang berpotensi tidak terpenuhi selama periode STOCKOUT.", calculation: "Untuk setiap rangkaian STOCKOUT: MAX(0, rata-rata penjualan kotor harian pada hari AVAILABLE × jumlah hari stockout − penjualan kotor aktual saat stockout). Total menjumlahkan seluruh periode.", interpretation: "Estimasi Method B berbasis penjualan yang teramati pada hari tersedia. NEGATIVE_STOCK dan UNKNOWN tidak diperlakukan sebagai periode STOCKOUT untuk rumus ini." },
            { key: "estimated_lost_gross_profit", label: "Estimasi Lost Gross Profit", definition: "Estimasi potensi laba kotor yang terkait dengan Lost Demand, untuk screening analitis.", calculation: "Per periode dengan Lost Demand positif: Lost Demand × (Harga Grosir Area dari Item Price − HPP/valuation rate yang berlaku sebelum awal stockout). Nilai periode dijumlahkan hanya jika seluruh periode yang memerlukan data memiliki harga dan HPP valid serta mata uang sesuai.", interpretation: "Bukan kerugian akuntansi aktual. Jika ada periode Lost Demand positif dengan data harga/HPP tidak valid atau tidak lengkap, total agregat tidak diterbitkan sebagai angka parsial." },
            { key: "financial_estimate_status", label: "Status Estimasi Finansial", definition: "Status validitas dan ketersediaan komponen estimasi finansial.", calculation: "Ditetapkan dari kondisi stockout, tersedianya hari AVAILABLE, Lost Demand positif, pemetaan Price List area, kecocokan mata uang, harga grosir, HPP, dan gross profit per unit positif.", interpretation: "Status menjelaskan mengapa estimasi tersedia atau tidak. Nilai kosong bukan berarti kerugian nol." },
            { key: "_financial_details", label: "Rincian Finansial", definition: "Rincian per periode stockout yang membentuk estimasi Lost Demand dan Lost Gross Profit.", calculation: "Menampilkan rentang tanggal, hari, penjualan aktual, estimasi permintaan, Lost Demand, harga grosir, HPP, gross profit per unit, estimasi Lost GP, serta status periode.", interpretation: "Gunakan untuk menelusuri komponen dan validitas per periode. Periode tanpa Lost Demand positif tidak memerlukan harga/HPP untuk menghitung nilai." }
        ]
    };

    function renderMethodologyColumnGuide(tabKey) {
        const columns = METHODOLOGY_COLUMN_GUIDE[tabKey] || [];
        if (!columns.length) return "";

        return `
            <div class="demandiq-methodology-section demandiq-methodology-columns">
                <h4>${__("Panduan Membaca Kolom Hasil")}</h4>
                <p>${__("Penjelasan berikut mencakup seluruh kolom tabel pada tab ini: definisi, dasar perhitungan, dan cara membaca hasilnya.")}</p>
                <div class="demandiq-methodology-grid">
                    ${columns.map(column => `
                        <article class="demandiq-methodology-item">
                            <div class="demandiq-methodology-item-head">
                                <strong>${escapeHtml(column.label)}</strong>
                            </div>
                            <p><strong>${__("Apa artinya?")}</strong> ${escapeHtml(column.definition)}</p>
                            <p><strong>${__("Bagaimana dihitung?")}</strong> ${escapeHtml(column.calculation)}</p>
                            <p><strong>${__("Cara membaca:")}</strong> ${escapeHtml(column.interpretation)}</p>
                        </article>
                    `).join("")}
                </div>
            </div>
        `;
    }

    function renderMethodologySection(config) {
        if (!config) return "";

        return `
            <section class="demandiq-methodology-section">
                ${renderMethodologyParameters(config.parameters)}
                ${renderMethodologyFormulas(config.formulas)}
                ${renderMethodologyRows(config.classification, "pattern", __("Matriks Pola Penjualan"), "description")}
                ${renderMethodologyRows(config.statuses, "status", __("Matriks Status Ketersediaan"), "description")}
                ${renderMethodologyRows(config.impact_levels, "level", __("Matriks Level Dampak"), "description")}
                ${renderMethodologyWeights(config.weights)}
                ${config.formula ? `
                    <h5 class="demandiq-methodology-subheading">${__("Rumus Skor Dampak")}</h5>
                    <div class="demandiq-methodology-formula">${escapeHtml(config.formula)}</div>
                ` : ""}
            </section>
        `;
    }

    const METHODOLOGY_TAB_MAP = {
        demand: "demand_profile",
        availability: "stock_availability",
        quality: "stockout_quality",
        impact: "stockout_impact"
    };

    const METHODOLOGY_ID = {
        demand_profile: {
            title: "Profil Penjualan",
            description: "Mengelompokkan pola penjualan berdasarkan jarak antarhari penjualan dan variasi kuantitas pada hari yang memiliki penjualan positif."
        },
        stock_availability: {
            title: "Ketersediaan Stok",
            description: "Merekonstruksi status stok harian dari Stock Ledger Entry, termasuk saldo intrahari dan saldo yang dibawa ke hari berikutnya."
        },
        stockout_quality: {
            title: "Kualitas Data Stockout",
            description: "Mengukur ketersediaan dan paparan stockout pada pasangan SKU-gudang dalam periode analisis."
        },
        stockout_impact: {
            title: "Dampak Stockout",
            description: "Memberi indikator prioritas untuk membantu investigasi SKU-gudang. Skor bukan estimasi lost sales dan bukan rekomendasi jumlah pemesanan."
        }
    };

    const PARAMETER_ID = {
        adi_threshold: ["Ambang ADI", "Rasio batas untuk membedakan pola penjualan yang relatif sering dan relatif jarang."],
        cv_squared_threshold: ["Ambang CV²", "Rasio batas untuk membedakan variasi kuantitas penjualan yang relatif rendah dan tinggi."],
        min_demand_occurrences: ["Minimum Hari Penjualan Positif", "Jumlah minimum hari dengan penjualan positif agar pola penjualan dapat diklasifikasikan."],
        balance_tolerance: ["Toleransi Saldo", "Selisih kecil di sekitar nol yang diperlakukan sebagai nol saat menentukan status stok."],
        min_availability_coverage_pct: ["Minimum Cakupan Ketersediaan", "Cakupan minimum hari dengan status ketersediaan yang diketahui agar penilaian dampak memiliki dasar data yang memadai."],
        min_demand_sales_days: ["Minimum Hari Penjualan", "Jumlah minimum hari penjualan positif untuk memenuhi persyaratan riwayat penjualan."],
        stockout_investigation_threshold: ["Ambang Investigasi Stockout", "Jika data belum cukup tetapi tingkat stockout mencapai ambang ini, profil diberi status perlu investigasi."]
    };

    const WEIGHT_ID = {
        stockout_exposure: ["Paparan Stockout", "Kontribusi tingkat stockout terhadap skor dampak."],
        demand_frequency: ["Frekuensi Penjualan", "Kontribusi frekuensi hari penjualan positif terhadap skor dampak."],
        sales_stockout_overlap: ["Irisan Penjualan dan Stockout", "Kontribusi persentase hari penjualan yang terjadi saat stockout atau saldo negatif."]
    };

    function localizeMethodologySection(config, sectionKey) {
        if (!config) return config;

        const localized = { ...config };
        const text = METHODOLOGY_ID[sectionKey] || {};
        localized.title = text.title || localized.title || sectionKey;
        localized.description = text.description || localized.description || "";

        localized.parameters = (localized.parameters || []).map(parameter => {
            const translated = PARAMETER_ID[parameter.key];
            return translated ? {
                ...parameter,
                label: translated[0],
                description: translated[1]
            } : parameter;
        });

        localized.weights = (localized.weights || []).map(weight => {
            const translated = WEIGHT_ID[weight.key];
            return translated ? {
                ...weight,
                label: translated[0],
                description: translated[1]
            } : weight;
        });

        if (Array.isArray(localized.classification)) {
            const classificationDescriptions = {
                SMOOTH: "Penjualan relatif sering terjadi dan variasi kuantitas pada hari penjualan relatif rendah.",
                ERRATIC: "Penjualan relatif sering terjadi, tetapi variasi kuantitas pada hari penjualan tinggi.",
                INTERMITTENT: "Penjualan relatif jarang terjadi, tetapi variasi kuantitas pada hari penjualan relatif rendah.",
                LUMPY: "Penjualan relatif jarang terjadi dan variasi kuantitas pada hari penjualan tinggi.",
                INSUFFICIENT_HISTORY: "Jumlah hari penjualan positif belum memenuhi minimum riwayat untuk klasifikasi.",
                RETURN_ONLY: "Hanya ditemukan transaksi retur tanpa penjualan positif.",
                NO_POSITIVE_SALES: "Tidak ditemukan penjualan dengan kuantitas positif pada periode analisis."
            };
            localized.classification = localized.classification.map(row => ({
                ...row,
                pattern: getPatternLabel(row.pattern),
                description: classificationDescriptions[row.pattern] || row.description || ""
            }));
        }

        const statusLabels = {
            AVAILABLE: "Stok Tersedia",
            STOCKOUT: "Stok Habis",
            NEGATIVE_STOCK: "Stok Negatif",
            UNKNOWN: "Tidak Diketahui"
        };
        const statusDescriptions = {
            AVAILABLE: "Saldo minimum harian berada di atas toleransi nol sehingga stok dinyatakan tersedia.",
            STOCKOUT: "Saldo minimum harian berada pada atau di bawah toleransi nol, tetapi tidak negatif melewati toleransi.",
            NEGATIVE_STOCK: "Saldo minimum harian lebih kecil daripada negatif toleransi saldo.",
            UNKNOWN: "Saldo awal atau saldo minimum tidak dapat dibuktikan dari data ledger yang tersedia."
        };
        if (Array.isArray(localized.statuses)) {
            localized.statuses = localized.statuses.map(row => ({
                ...row,
                status: statusLabels[row.status] || row.status,
                description: statusDescriptions[row.status] || row.description || ""
            }));
        }

        const impactLabels = {
            CRITICAL: "Kritis",
            HIGH: "Tinggi",
            MEDIUM: "Sedang",
            LOW: "Rendah",
            INVESTIGATE: "Perlu Investigasi",
            INSUFFICIENT_DATA: "Data Belum Cukup"
        };
        const impactDescriptions = {
            CRITICAL: "Skor berada pada atau di atas ambang kritis.",
            HIGH: "Skor berada pada atau di atas ambang tinggi dan di bawah ambang kritis.",
            MEDIUM: "Skor berada pada atau di atas ambang sedang dan di bawah ambang tinggi.",
            LOW: "Skor berada di bawah ambang sedang dengan data yang memenuhi persyaratan confidence.",
            INVESTIGATE: "Data belum memenuhi seluruh persyaratan confidence, tetapi paparan stockout mencapai ambang investigasi.",
            INSUFFICIENT_DATA: "Data belum memenuhi persyaratan untuk menghasilkan klasifikasi dampak yang dapat dipercaya."
        };
        if (Array.isArray(localized.impact_levels)) {
            localized.impact_levels = localized.impact_levels.map(row => ({
                ...row,
                raw_level: row.level,
                level: impactLabels[row.level] || row.level,
                description: impactDescriptions[row.level] || row.description || ""
            }));
        }

        if (Array.isArray(localized.formulas)) {
            localized.formulas = localized.formulas.map(formula => ({
                ...formula,
                label: ({
                    adi: "Interval Penjualan Rata-rata (ADI)",
                    cv_squared: "Koefisien Variasi Kuadrat (CV²)",
                    availability_rate: "Tingkat Ketersediaan",
                    stockout_rate: "Tingkat Stockout",
                    availability_coverage: "Cakupan Data Ketersediaan",
                    unknown_rate: "Tingkat Data Tidak Diketahui",
                    sales_days_stockout_pct: "Persentase Hari Penjualan saat Stockout"
                })[formula.key] || formula.label,
                description: formula.description || ""
            }));
        }

        if (Array.isArray(localized.limitations)) {
            localized.limitations = localized.limitations.map(note => {
                const translations = {
                    "Does not estimate lost sales.": "Tidak menghitung estimasi lost sales.",
                    "Does not infer demand during stockout.": "Tidak memperkirakan penjualan yang tidak tercatat selama stok habis.",
                    "Does not compare quantities across different stock UOMs.": "Tidak menjumlahkan kuantitas antar-SKU dengan satuan stok yang berbeda.",
                    "Does not generate reorder quantities.": "Tidak menghasilkan rekomendasi jumlah pemesanan ulang."
                };
                return translations[note] || note;
            });
        }

        return localized;
    }

    function renderMethodology(config, tabKey) {
        const sectionKey = METHODOLOGY_TAB_MAP[tabKey];
        const section = localizeMethodologySection(config && config[sectionKey], sectionKey);
        const panel = root.find(`[data-methodology-panel="${tabKey}"]`);

        if (!section) {
            panel.html(`<div class="demandiq-methodology-description">${__("Informasi metodologi belum tersedia untuk tab ini.")}</div>`);
            return;
        }

        panel.html(`
            <div class="demandiq-methodology-heading">
                <div>
                    <h3>${__("Metodologi & Parameter Perhitungan")} — ${escapeHtml(section.title)}</h3>
                    <div class="demandiq-methodology-subtitle">${__("Matriks, parameter, dan rumus yang digunakan oleh analisis.")}</div>
                </div>
                <span class="demandiq-methodology-subtitle">${__("Hanya Baca")}</span>
            </div>
            ${renderMethodologySection(section)}
            ${renderMethodologyColumnGuide(tabKey)}
            ${tabKey === "demand" && config.scope ? `
                <div class="demandiq-methodology-section" style="margin-top:14px;">
                    <h4>${__("Cakupan & Sumber Data")}</h4>
                    <p>${__("Sumber data penjualan: Faktur Penjualan. Satu profil mewakili kombinasi SKU dan gudang.")}</p>
                </div>
            ` : ""}
        `);
    }

    function loadMethodology(tabKey) {
        const panel = root.find(`[data-methodology-panel="${tabKey}"]`);
        if (!state.applied_filters) {
            panel.html(`<div class="demandiq-methodology-description">${__("Terapkan filter terlebih dahulu untuk memuat metodologi perhitungan.")}</div>`);
            return;
        }
        if (state.methodology_loaded) {
            renderMethodology(state.methodology, tabKey);
            return;
        }
        if (state.methodology_loading) return;

        state.methodology_loading = true;
        panel.html(`<div class="demandiq-loading">${__("Memuat metodologi perhitungan...")}</div>`);

        frappe.call({
            method: "gembira_demandiq.api.dashboard.get_methodology_config",
            callback: function (response) {
                state.methodology_loading = false;
                if (!response || !response.message) {
                    panel.html(`<div class="demandiq-error">${__("Konfigurasi metodologi tidak berhasil dimuat.")}</div>`);
                    return;
                }
                state.methodology = response.message;
                state.methodology_loaded = true;
                renderMethodology(state.methodology, tabKey);
            },
            error: function () {
                state.methodology_loading = false;
                panel.html(`<div class="demandiq-error">${__("Gagal memuat metodologi. Periksa log server.")}</div>`);
            }
        });
    }

    root.on("click", ".demandiq-methodology-toggle", function () {
        const tabKey = $(this).data("methodology-tab");
        const panel = root.find(`[data-methodology-panel="${tabKey}"]`);
        const isHidden = panel.prop("hidden");
        panel.prop("hidden", !isHidden);
        $(this).attr("aria-expanded", String(isHidden));
        if (isHidden) loadMethodology(tabKey);
    });

    // =====================================================
    // KPI
    // =====================================================

    function renderKpis(kpi) {
        const cards = [
            {
                label: __("Total Profil Penjualan"),
                help: __("Jumlah kombinasi barang dan gudang yang dianalisis."),
                value: formatNumber(kpi.total_profiles)
            },
            {
                label: __("SKU Unik"),
                help: __("Jumlah kode barang berbeda dalam hasil analisis."),
                value: formatNumber(kpi.unique_skus)
            },
            {
                label: __("Jumlah Gudang"),
                help: __("Jumlah gudang atau toko yang memiliki profil penjualan dalam hasil analisis."),
                value: formatNumber(kpi.unique_warehouses)
            },
            {
                label: __("Periode Analisis"),
                help: __("Jumlah hari kalender dari tanggal awal sampai tanggal akhir analisis."),
                value: `${formatNumber(kpi.calendar_days)} ${__("Hari")}`
            }
        ];

        return `
            <div class="demandiq-kpis">
                ${cards.map(card => `
                    <div class="demandiq-card">
                        <div class="demandiq-kpi-label" title="${escapeHtml(card.help || "")}">
                            ${escapeHtml(card.label)}${card.help ? helpIcon(card.help) : ""}
                        </div>

                        <div class="demandiq-kpi-value">
                            ${escapeHtml(card.value)}
                        </div>
                    </div>
                `).join("")}
            </div>
        `;
    }


    // =====================================================
    // DEMAND PATTERN DISTRIBUTION
    // =====================================================

    function renderPatterns(patterns) {
        const maxValue = Math.max(
            1,
            ...patterns.map(row => Number(row.profile_count || 0))
        );

        const total = patterns.reduce(
            (sum, row) => sum + Number(row.profile_count || 0),
            0
        );

        return `
            <div class="demandiq-card">

                <h3 class="demandiq-section-title">
                    ${__("Distribusi Pola Penjualan")}
                </h3>

                <div class="demandiq-pattern-layout">

                    <div>
                        ${patterns.map(row => {
                            const count = Number(row.profile_count || 0);
                            const width = (count / maxValue) * 100;

                            return `
                                <div class="demandiq-pattern-row">

                                    <div class="demandiq-pattern-name"
                                         title="${escapeHtml(PATTERN_HELP[row.pattern] || row.pattern)}">
                                        ${escapeHtml(getPatternLabel(row.pattern))}${helpIcon(PATTERN_HELP[row.pattern] || row.pattern)}
                                    </div>

                                    <div class="demandiq-bar-track">
                                        <div class="demandiq-bar"
                                             style="width:${width.toFixed(2)}%">
                                        </div>
                                    </div>

                                    <div class="demandiq-pattern-count">
                                        ${formatNumber(count)}
                                    </div>

                                </div>
                            `;
                        }).join("")}
                    </div>

                    <div class="demandiq-pattern-total">
                        <strong>${formatNumber(total)}</strong>
                        <span>${__("Total Profil")}</span>
                    </div>

                </div>
            </div>
        `;
    }


    // =====================================================
    // TABLE COLUMN FILTERS
    // =====================================================

    function renderColumnFilters() {
        const patternOptions = [
            "", "SMOOTH", "ERRATIC", "INTERMITTENT", "LUMPY",
            "INSUFFICIENT_HISTORY", "RETURN_ONLY", "NO_POSITIVE_SALES"
        ];

        return `
            <tr class="demandiq-filter-row">
                <th><input type="text" class="demandiq-column-filter" data-filter="item_code" placeholder="${__("Cari kode barang")}" value="${escapeHtml(state.filters.item_code)}"></th>
                <th><input type="text" class="demandiq-column-filter" data-filter="item_name" placeholder="${__("Cari nama barang")}" value="${escapeHtml(state.filters.item_name)}"></th>
                <th><input type="text" class="demandiq-column-filter" data-filter="warehouse_filter" placeholder="${__("Cari gudang")}" value="${escapeHtml(state.filters.warehouse_filter)}"></th>
                <th>
                    <select class="demandiq-column-filter" data-filter="demand_pattern">
                        ${patternOptions.map(pattern => `<option value="${escapeHtml(pattern)}" ${state.filters.demand_pattern === pattern ? "selected" : ""}>${pattern ? escapeHtml(getPatternLabel(pattern)) : escapeHtml(__("Semua Pola"))}</option>`).join("")}
                    </select>
                </th>
                <th colspan="7"><div class="demandiq-filter-hint">${__("Gunakan filter teks untuk kode barang, nama barang, dan gudang, atau pilih pola penjualan. Klik Terapkan Filter untuk menerapkannya.")}</div></th>
            </tr>
        `;
    }

    // =====================================================
    // TABLE
    // =====================================================

    function renderTable(table) {
        const rows = table.rows || [];

        const columns = [
            {
                label: __("Item Code"),
                key: "item_code",
                help: TERM_HELP.item_code,
                className: "item-code"
            },
            {
                label: __("Item Name"),
                key: "item_name",
                help: TERM_HELP.item_name,
                className: "item-name"
            },
            {
                label: __("Gudang"),
                key: "warehouse",
                help: TERM_HELP.warehouse
            },
            {
                label: __("Pola Penjualan"),
                key: "demand_pattern",
                help: TERM_HELP.demand_pattern
            },
            {
                label: __("Penjualan Kotor"),
                key: "gross_demand_qty",
                help: TERM_HELP.gross_demand_qty,
                numeric: true,
                decimals: 2
            },
            {
                label: __("Returns"),
                key: "return_qty",
                help: TERM_HELP.return_qty,
                numeric: true,
                decimals: 2
            },
            {
                label: __("Penjualan Bersih"),
                key: "net_demand_qty",
                help: TERM_HELP.net_demand_qty,
                numeric: true,
                decimals: 2
            },
            {
                label: __("Rata-rata / Hari"),
                key: "average_daily_demand",
                help: TERM_HELP.average_daily_demand,
                numeric: true,
                decimals: 3
            },
            {
                label: __("ADI"),
                key: "adi",
                help: TERM_HELP.adi + " " + TERM_HELP.adi_threshold,
                numeric: true,
                decimals: 2
            },
            {
                label: __("CV²"),
                key: "nonzero_demand_cv_squared",
                help: TERM_HELP.nonzero_demand_cv_squared + " " + TERM_HELP.cv_threshold,
                numeric: true,
                decimals: 2
            },
            {
                label: __("Hari Penjualan"),
                key: "sales_days",
                help: TERM_HELP.sales_days,
                numeric: true
            }
        ];

        const header = columns.map(column => `
            <th class="${column.numeric ? "numeric" : ""}" title="${escapeHtml(column.help || column.label)}">
                ${escapeHtml(column.label)}${column.help ? helpIcon(column.help) : ""}
            </th>
        `).join("");

        const body = rows.map(row => `
            <tr>
                ${columns.map(column => {
                    const value = row[column.key];

                    if (column.key === "demand_pattern") {
                        return `
                            <td>
                                <span class="demandiq-pattern-tag"
                                      title="${escapeHtml(PATTERN_HELP[value] || value || "")}">
                                    ${escapeHtml(getPatternLabel(value))}${helpIcon(PATTERN_HELP[value] || value || "")}
                                </span>
                            </td>
                        `;
                    }

                    const display = column.numeric
                        ? formatNumber(value, column.decimals || 0)
                        : escapeHtml(value ?? "-");

                    return `
                        <td class="${column.numeric ? "numeric" : ""} ${column.className || ""}"
                            title="${escapeHtml(value ?? "")}">
                            ${display}
                        </td>
                    `;
                }).join("")}
            </tr>
        `).join("");

        const start = table.total_rows
            ? ((table.page - 1) * table.page_length) + 1
            : 0;

        const end = Math.min(
            table.page * table.page_length,
            table.total_rows
        );

        return `
            <div class="demandiq-table-card">

                <div class="demandiq-table-heading">
                    <h3 class="demandiq-section-title">
                        ${__("Profil Penjualan")}
                    </h3>
                    <div class="demandiq-table-heading-actions">
                        <span class="demandiq-filter-hint">${__("Ekspor mencakup seluruh baris yang sesuai dengan filter.")}</span>
                        <button class="btn btn-default btn-sm demandiq-export" ${state.exporting ? "disabled" : ""}>
                            <i class="fa fa-file-excel-o"></i> ${__("Ekspor ke Excel")}
                        </button>
                    </div>
                </div>

                <div class="demandiq-table-wrap">

                    <table class="demandiq-table">

                        <thead>
                            <tr>${header}</tr>
                            ${renderColumnFilters()}
                        </thead>

                        <tbody>
                            ${body || `
                                <tr>
                                    <td colspan="${columns.length}">
                                        <div class="demandiq-empty">
                                            ${__("Tidak ada profil penjualan.")}
                                        </div>
                                    </td>
                                </tr>
                            `}
                        </tbody>

                    </table>

                </div>

                <div class="demandiq-table-footer">

                    <div>
                        ${__("Menampilkan")} ${formatNumber(start)}
                        – ${formatNumber(end)}
                        ${__("dari")} ${formatNumber(table.total_rows)}
                    </div>

                    <div class="demandiq-pagination">

                        <button
                            class="btn btn-default btn-sm demandiq-prev"
                            ${table.page <= 1 ? "disabled" : ""}
                        >
                            ${__("Sebelumnya")}
                        </button>

                        <span>
                            ${__("Halaman")} ${formatNumber(table.page)}
                            ${__("dari")} ${formatNumber(table.total_pages)}
                        </span>

                        <button
                            class="btn btn-default btn-sm demandiq-next"
                            ${table.page >= table.total_pages ? "disabled" : ""}
                        >
                            ${__("Berikutnya")}
                        </button>

                    </div>

                </div>

            </div>
        `;
    }

    // =====================================================
    // RENDER DASHBOARD
    // =====================================================

    function renderDashboard(data) {
        const content = root.find(".demandiq-content");

        content.html(
            renderKpis(data.kpi) +
            renderPatterns(data.patterns) +
            renderTable(data.table)
        );
    }

    // =====================================================
    // WAREHOUSE OPTIONS
    // =====================================================

    function populateWarehouses(warehouses) {
        const select = root.find(".demandiq-warehouse");
        const currentValue = state.warehouse;

        select.empty().append(
            $("<option>", {
                value: "",
                text: __("Semua Toko")
            })
        );

        (warehouses || []).forEach(row => {
            select.append(
                $("<option>", {
                    value: row.value,
                    text: row.label
                })
            );
        });

        select.val(currentValue);
    }

    // =====================================================
    // LOADING STATE
    // =====================================================

    function setAnalysisLoading(loading) {
        const phase2Busy = Object.values(state.phase2_loading || {}).some(Boolean);
        state.analysis_loading = Boolean(loading || phase2Busy);
        root.find(".demandiq-apply").prop("disabled", state.analysis_loading);
    }

    function setLoading(loading) {
        state.loading = loading;
        setAnalysisLoading(loading);
        root.find(".demandiq-content").toggleClass("demandiq-loading-overlay", loading);
    }

    // =====================================================
    // LOAD DASHBOARD
    // =====================================================

    function loadDashboard() {
        if (!state.applied_filters || state.analysis_loading) return;

        const requestId = ++state.request_id;
        setLoading(true);

        frappe.call({
            method: "gembira_demandiq.api.dashboard.get_dashboard_data",

            args: {
                from_date: state.from_date,
                to_date: state.to_date,
                warehouse: state.warehouse,
                page: state.page,
                page_length: state.page_length,
                ...getFilterArgs()
            },

            callback: function (response) {
                if (requestId !== state.request_id) {
                    return;
                }

                setLoading(false);

                if (!response.message) {
                    root.find(".demandiq-content").html(`
                        <div class="demandiq-error">
                            ${__("The server returned an empty response.")}
                        </div>
                    `);
                    return;
                }

                state.data = response.message;
                renderDashboard(response.message);
            },

            error: function () {
                if (requestId !== state.request_id) {
                    return;
                }

                setLoading(false);

                frappe.msgprint({
                    title: __("Kesalahan DemandIQ"),
                    indicator: "red",
                    message: __(
                        "Unable to load DemandIQ data. Please check your permissions and server logs."
                    )
                });
            }
        });
    }

    // =====================================================
    // PHASE 2 - TAB DATA
    // =====================================================

    const PHASE2_METHODS = {
        availability: "gembira_demandiq.api.phase2_dashboard.get_availability_data"
    };

    const STOCKOUT_IMPACT_JOB_METHODS = {
        start: "gembira_demandiq.api.stockout_impact_jobs.start_stockout_impact_job",
        status: "gembira_demandiq.api.stockout_impact_jobs.get_stockout_impact_job_status",
        result: "gembira_demandiq.api.stockout_impact_jobs.get_stockout_impact_job_result"
    };

    const STOCKOUT_QUALITY_JOB_METHODS = {
        start: "gembira_demandiq.api.stockout_quality_jobs.start_stockout_quality_job",
        status: "gembira_demandiq.api.stockout_quality_jobs.get_stockout_quality_job_status",
        result: "gembira_demandiq.api.stockout_quality_jobs.get_stockout_quality_job_result"
    };

    const STOCK_AVAILABILITY_JOB_METHODS = {
        start: "gembira_demandiq.api.stock_availability_jobs.start_stock_availability_job",
        status: "gembira_demandiq.api.stock_availability_jobs.get_stock_availability_job_status",
        result: "gembira_demandiq.api.stock_availability_jobs.get_stock_availability_job_result"
    };

    const STOCKOUT_QUALITY_POLL_INTERVAL = 2000;

    const PHASE2_LABELS = {
        AVAILABLE: "Tersedia",
        STOCKOUT: "Stok Habis",
        NEGATIVE_STOCK: "Stok Negatif",
        UNKNOWN: "Tidak Diketahui",
        CRITICAL: "Kritis",
        HIGH: "Tinggi",
        MEDIUM: "Sedang",
        LOW: "Rendah",
        INVESTIGATE: "Perlu Investigasi",
        INSUFFICIENT_DATA: "Data Belum Cukup",
        SUFFICIENT: "Memadai",
        INSUFFICIENT_AVAILABILITY_COVERAGE: "Cakupan Stok Belum Cukup",
        INSUFFICIENT_DEMAND_HISTORY: "Riwayat Penjualan Belum Cukup",
        PRE_PERIOD_LEDGER: "Saldo Ledger Sebelum Periode",
        CARRIED_FORWARD: "Saldo Dibawa dari Hari Sebelumnya",
        FIRST_LEDGER_DERIVED: "Saldo Awal Diturunkan dari Ledger Pertama",
        UNKNOWN_SOURCE: "Sumber Tidak Diketahui",
        NO_STOCKOUT: "Tidak Ada Stockout",
        NO_AVAILABLE_DAYS: "Tidak Ada Hari Tersedia",
        NO_ESTIMATED_LOST_DEMAND: "Tidak Ada Estimasi Lost Demand",
        INCOMPLETE_PRICE_DATA: "Harga Jual Tidak Lengkap",
        INCOMPLETE_HPP_DATA: "HPP Tidak Lengkap",
        NON_POSITIVE_GROSS_PROFIT: "Gross Profit Tidak Positif",
        ESTIMATED: "Estimasi Tersedia",
        NO_AVAILABILITY_PROFILE: "Profil Ketersediaan Tidak Ada",
        MISSING_SELLING_PRICE: "Harga Jual Tidak Ditemukan",
        MISSING_WHOLESALE_PRICE: "Harga Grosir Area Tidak Ditemukan",
        UNMAPPED_WAREHOUSE_AREA: "Warehouse Belum Dipetakan ke Area",
        WHOLESALE_PRICE_CURRENCY_MISMATCH: "Mata Uang Harga Grosir Berbeda",
        MISSING_HPP: "HPP Tidak Ditemukan"
    };

    function phase2Label(value) {
        return PHASE2_LABELS[value] || value || "-";
    }

    function phase2Number(value, decimals = 0) {
        if (value === null || value === undefined || value === "") return "-";
        return formatNumber(value, decimals);
    }

    function phase2Percent(value) {
        return value === null || value === undefined ? "-" : `${formatNumber(value, 2)}%`;
    }

    function phase2Currency(value, currency) {
        if (value === null || value === undefined || value === "") return "-";
        const amount = Number(value);
        if (!Number.isFinite(amount)) return "-";

        const currencyCode = /^[A-Z]{3}$/.test(String(currency || ""))
            ? String(currency)
            : "IDR";

        try {
            return new Intl.NumberFormat("id-ID", {
                style: "currency",
                currency: currencyCode,
                minimumFractionDigits: 0,
                maximumFractionDigits: 2
            }).format(amount);
        } catch (error) {
            return `${currencyCode} ${formatNumber(amount, 2)}`;
        }
    }

    function financialStatusLabel(value) {
        return phase2Label(value);
    }

    function renderFinancialPeriodDetails(row, rowIndex) {
        const periods = Array.isArray(row.financial_estimate_stockout_periods)
            ? row.financial_estimate_stockout_periods
            : [];

        if (!periods.length) {
            return `<tr class="demandiq-financial-detail-row" data-financial-detail-row="${rowIndex}" hidden>
                <td colspan="${phase2Columns("impact").length}">
                    <div class="demandiq-financial-detail">${__("Tidak ada rincian periode stockout untuk profil ini.")}</div>
                </td>
            </tr>`;
        }

        const currency = row.financial_estimate_currency || "IDR";
        const detailRows = periods.map(period => `
            <tr>
                <td>${escapeHtml(period.from_date || "-")} – ${escapeHtml(period.to_date || "-")}</td>
                <td class="numeric">${phase2Number(period.days, 0)}</td>
                <td class="numeric">${phase2Number(period.estimated_lost_demand_qty, 2)}</td>
                <td class="numeric">
                    ${phase2Currency(
                        period.wholesale_price ?? period.historical_weighted_net_selling_price,
                        currency
                    )}
                    <div class="demandiq-financial-price-list">${escapeHtml(
                        period.wholesale_price_list || row.financial_estimate_price_list || ""
                    )}</div>
                </td>
                <td class="numeric">${phase2Currency(period.hpp, currency)}</td>
                <td class="numeric">${phase2Currency(period.gross_profit_per_unit, currency)}</td>
                <td class="numeric">${phase2Currency(period.estimated_lost_gross_profit, currency)}</td>
                <td><span class="demandiq-phase2-status">${escapeHtml(financialStatusLabel(period.status))}</span></td>
            </tr>
        `).join("");

        return `<tr class="demandiq-financial-detail-row" data-financial-detail-row="${rowIndex}" hidden>
            <td colspan="${phase2Columns("impact").length}">
                <div class="demandiq-financial-detail">
                    <h5>${__("Rincian Estimasi per Periode Stockout")}</h5>
                    <div class="demandiq-phase2-table-wrap">
                        <table>
                            <thead>
                                <tr>
                                    <th>${__("Periode Stockout")}</th>
                                    <th class="numeric">${__("Hari")}</th>
                                    <th class="numeric">${__("Lost Demand")}</th>
                                    <th class="numeric">${__("Harga Grosir Area")}</th>
                                    <th class="numeric">${__("HPP")}</th>
                                    <th class="numeric">${__("Gross Profit / Unit")}</th>
                                    <th class="numeric">${__("Estimasi Lost GP")}</th>
                                    <th>${__("Status")}</th>
                                </tr>
                            </thead>
                            <tbody>${detailRows}</tbody>
                        </table>
                    </div>
                    <div class="demandiq-filter-hint" style="margin-top:8px;">
                        ${__("Harga jual menggunakan referensi periode AVAILABLE sebelumnya. HPP menggunakan valuation rate terakhir sebelum stockout.")}
                    </div>
                </div>
            </td>
        </tr>`;
    }

    function phase2KpiCards(kpi, tabKey) {
        let cards = [];
        if (tabKey === "availability") {
            cards = [
                ["Baris Kalender Stok", kpi.total_rows],
                ["SKU Unik", kpi.unique_skus],
                ["Hari Tersedia", kpi.available_rows],
                ["Hari Stockout", kpi.stockout_rows],
                ["Saldo Negatif", kpi.negative_stock_rows],
                ["Status Tidak Diketahui", kpi.unknown_rows],
                ["Hari dengan Pergerakan", kpi.movement_rows],
                ["Saldo Dibawa ke Hari Berikutnya", kpi.carried_forward_rows]
            ];
        } else if (tabKey === "quality") {
            cards = [
                ["Profil SKU-Gudang", kpi.total_profiles],
                ["SKU Unik", kpi.unique_skus],
                ["Tingkat Ketersediaan", phase2Percent(kpi.availability_rate)],
                ["Tingkat Stockout", phase2Percent(kpi.stockout_rate)],
                ["Cakupan Data", phase2Percent(kpi.availability_coverage_pct)],
                ["Hari Paparan Stockout", kpi.stockout_exposure_days],
                ["Hari Stok Negatif", kpi.negative_stock_days],
                ["Hari Tidak Diketahui", kpi.unknown_days]
            ];
        } else {
            cards = [
                ["Profil SKU-Gudang", kpi.total_profiles],
                ["SKU Unik", kpi.unique_skus],
                ["Rata-rata Skor Dampak", phase2Number(kpi.average_impact_score, 2)],
                ["Profil dengan Stockout", kpi.profiles_with_stockout],
                ["Prioritas Kritis", (kpi.impact_levels || {}).CRITICAL || 0],
                ["Prioritas Tinggi", (kpi.impact_levels || {}).HIGH || 0],
                ["Perlu Investigasi", (kpi.impact_levels || {}).INVESTIGATE || 0],
                ["Data Belum Cukup", (kpi.impact_levels || {}).INSUFFICIENT_DATA || 0],
                ["Estimasi Financial Loss", phase2Currency(kpi.total_estimated_lost_gross_profit, kpi.financial_estimate_currency || "IDR")]
            ];
        }

        return `
            <div class="demandiq-phase2-kpis">
                ${cards.map(card => `
                    <div class="demandiq-card">
                        <div class="demandiq-kpi-label">${escapeHtml(card[0])}</div>
                        <div class="demandiq-kpi-value">${escapeHtml(card[1] ?? "-")}</div>
                    </div>
                `).join("")}
            </div>
        `;
    }

    function phase2Columns(tabKey) {
        if (tabKey === "availability") {
            return [
                ["Tanggal", "posting_date"],
                ["Kode Barang", "item_code"],
                ["Nama Barang", "item_name"],
                ["Gudang", "warehouse"],
                ["Saldo Awal", "opening_balance", "number"],
                ["Barang Masuk", "incoming_qty", "number"],
                ["Barang Keluar", "outgoing_qty", "number"],
                ["Pergerakan Bersih", "net_movement_qty", "number"],
                ["Saldo Minimum", "minimum_balance", "number"],
                ["Saldo Akhir", "closing_balance", "number"],
                ["Status", "availability_status", "status"],
                ["Sumber Saldo", "availability_source", "status"],
                ["Baris Ledger", "ledger_rows", "number"]
            ];
        }
        if (tabKey === "quality") {
            return [
                ["Kode Barang", "item_code"],
                ["Nama Barang", "item_name"],
                ["Gudang", "warehouse"],
                ["Hari Penjualan", "sales_days", "number"],
                ["Hari Tersedia", "available_days", "number"],
                ["Hari Stockout", "stockout_days", "number"],
                ["Hari Stok Negatif", "negative_stock_days", "number"],
                ["Hari Tidak Diketahui", "unknown_days", "number"],
                ["Tingkat Ketersediaan", "availability_rate", "percent"],
                ["Tingkat Stockout", "stockout_rate", "percent"],
                ["Cakupan Data", "availability_coverage_pct", "percent"],
                ["Penjualan saat Stockout", "sales_days_stockout_pct", "percent"]
            ];
        }
        return [
            ["Kode Barang", "item_code"],
            ["Nama Barang", "item_name"],
            ["Gudang", "warehouse"],
            ["Pola Penjualan", "demand_pattern", "status"],
            ["Frekuensi Penjualan", "demand_frequency_pct", "percent"],
            ["Tingkat Stockout", "stockout_rate", "percent"],
            ["Cakupan Data", "availability_coverage_pct", "percent"],
            ["Irisan Penjualan-Stockout", "sales_days_stockout_pct", "percent"],
            ["Skor Dampak", "impact_score", "number"],
            ["Level Dampak", "impact_level", "status"],
            ["Keyakinan Data", "confidence_status", "status"],
            ["Estimasi Lost Demand", "estimated_lost_demand_qty", "number"],
            ["Estimasi Lost Gross Profit", "estimated_lost_gross_profit", "currency"],
            ["Status Estimasi Finansial", "financial_estimate_status", "financial_status"],
            ["Rincian Finansial", "_financial_details", "details"]
        ];
    }

    const PHASE2_COLUMN_HELP = {
        posting_date: "Tanggal kalender yang dihitung dalam periode analisis.",
        item_code: "Kode unik barang pada ERPNext.",
        item_name: "Nama atau deskripsi barang dari master Item.",
        warehouse: "Gudang tempat saldo dan aktivitas stok dihitung.",
        opening_balance: "Saldo stok pada awal hari sebelum pergerakan hari tersebut.",
        incoming_qty: "Total kuantitas stok masuk pada tanggal tersebut.",
        outgoing_qty: "Total kuantitas stok keluar pada tanggal tersebut.",
        net_movement_qty: "Selisih kuantitas masuk dikurangi kuantitas keluar.",
        minimum_balance: "Saldo terendah yang tercatat/terhitung pada hari tersebut.",
        closing_balance: "Saldo stok pada akhir hari setelah seluruh pergerakan.",
        availability_status: "Klasifikasi ketersediaan stok pada hari tersebut.",
        availability_source: "Sumber data yang digunakan untuk menentukan saldo/ketersediaan.",
        ledger_rows: "Jumlah baris Stock Ledger Entry yang membentuk data hari tersebut.",
        sales_days: "Jumlah hari dengan penjualan tercatat pada profil SKU-gudang.",
        available_days: "Jumlah hari yang diklasifikasikan AVAILABLE.",
        stockout_days: "Jumlah hari yang diklasifikasikan STOCKOUT.",
        negative_stock_days: "Jumlah hari dengan saldo stok negatif.",
        unknown_days: "Jumlah hari yang status ketersediaannya tidak dapat dipastikan.",
        availability_rate: "Proporsi hari AVAILABLE dari hari dengan status ketersediaan yang diketahui.",
        stockout_rate: "Proporsi hari STOCKOUT dari hari dengan status ketersediaan yang diketahui.",
        availability_coverage_pct: "Cakupan hari yang status ketersediaannya dapat ditentukan.",
        sales_days_stockout_pct: "Persentase hari penjualan yang beririsan dengan periode STOCKOUT.",
        demand_pattern: "Klasifikasi pola permintaan berdasarkan profil penjualan.",
        demand_frequency_pct: "Persentase hari dalam periode analisis yang memiliki penjualan.",
        impact_score: "Skor prioritas dampak stockout; bukan nilai kerugian finansial.",
        impact_level: "Kategori prioritas berdasarkan skor dampak operasional.",
        confidence_status: "Penilaian kecukupan dan kualitas data untuk interpretasi dampak.",
        estimated_lost_demand_qty: "Estimasi kuantitas permintaan yang tidak terpenuhi selama stockout.",
        estimated_lost_gross_profit: "Estimasi lost gross profit untuk screening, bukan kerugian akuntansi aktual.",
        financial_estimate_status: "Status ketersediaan data harga jual dan HPP untuk estimasi finansial.",
        _financial_details: "Rincian periode stockout dan komponen estimasi finansial."
    };

    function renderPhase2Table(data, tabKey) {
        const rows = data.table?.rows || [];
        const columns = phase2Columns(tabKey);
        const table = data.table || {};
        const start = table.total_rows ? ((table.page - 1) * table.page_length) + 1 : 0;
        const end = Math.min(table.page * table.page_length, table.total_rows || 0);

        const bodyRows = rows.map((row, rowIndex) => {
            const cells = columns.map(col => {
                const value = row[col[1]];

                if (col[2] === "number") {
                    return `<td class="numeric">${phase2Number(value, 2)}</td>`;
                }
                if (col[2] === "percent") {
                    return `<td class="numeric">${phase2Percent(value)}</td>`;
                }
                if (col[1] === "demand_pattern") {
                    const patternLabel = getPatternLabel(value);
                    const patternHelp = PATTERN_HELP[value] || value || "";
                    return `<td><span class="demandiq-pattern-tag" title="${escapeHtml(patternHelp)}">${escapeHtml(patternLabel)}${patternHelp ? helpIcon(patternHelp) : ""}</span></td>`;
                }
                if (col[2] === "status" || col[2] === "financial_status") {
                    return `<td><span class="demandiq-phase2-status">${escapeHtml(phase2Label(value))}</span></td>`;
                }
                if (col[2] === "currency") {
                    return `<td class="numeric">${phase2Currency(value, row.financial_estimate_currency)}</td>`;
                }
                if (col[2] === "details") {
                    return `<td><button type="button" class="btn btn-default btn-xs demandiq-financial-detail-button" data-row="${rowIndex}">${__("Lihat Detail")}</button></td>`;
                }

                return `<td title="${escapeHtml(value ?? "")}">${escapeHtml(value ?? "-")}</td>`;
            }).join("");

            const detail = tabKey === "impact"
                ? renderFinancialPeriodDetails(row, rowIndex)
                : "";

            return `<tr>${cells}</tr>${detail}`;
        }).join("");

        return `
            <div class="demandiq-table-card">
                <div class="demandiq-table-heading">
                    <h3 class="demandiq-section-title">${tabKey === "availability" ? __("Rincian Ketersediaan Harian") : tabKey === "quality" ? __("Profil Kualitas Stockout") : __("Peringkat Dampak Stockout")}</h3>
                    <span class="demandiq-filter-hint">${__("Menampilkan")} ${formatNumber(start)}–${formatNumber(end)} ${__("dari")} ${formatNumber(table.total_rows || 0)} ${__("baris")}</span>
                </div>
                <div class="demandiq-phase2-table-wrap">
                    <table class="demandiq-phase2-table">
                        <thead>
                            <tr>${columns.map(col => `<th class="${["number", "percent", "currency"].includes(col[2]) ? "numeric" : ""}"><span>${escapeHtml(col[0])}</span>${helpIcon(PHASE2_COLUMN_HELP[col[1]] || col[0])}</th>`).join("")}</tr>
                            <tr class="demandiq-filter-row">${columns.map(col => {
                                if (col[2] === "details") return `<th></th>`;
                                const value = state.phase2_filters[tabKey]?.[col[1]] || "";
                                return `<th><input type="search" class="demandiq-column-filter" data-phase2-column-filter="${escapeHtml(col[1])}" data-tab="${tabKey}" aria-label="${escapeHtml(__("Filter") + " " + col[0])}" placeholder="${escapeHtml(__("Filter"))}" value="${escapeHtml(value)}"></th>`;
                            }).join("")}</tr>
                        </thead>
                        <tbody>
                            ${bodyRows || `<tr><td colspan="${columns.length}"><div class="demandiq-empty">${__("Tidak ada data untuk filter ini.")}</div></td></tr>`}
                        </tbody>
                    </table>
                </div>
                <div class="demandiq-phase2-footer">
                    <span>${__("Halaman")} ${formatNumber(table.page || 1)} ${__("dari")} ${formatNumber(table.total_pages || 0)}</span>
                    <div class="demandiq-phase2-pagination">
                        <button class="btn btn-default btn-xs demandiq-phase2-prev" data-tab="${tabKey}" ${(table.page || 1) <= 1 ? "disabled" : ""}>${__("Sebelumnya")}</button>
                        <button class="btn btn-default btn-xs demandiq-phase2-next" data-tab="${tabKey}" ${(table.page || 1) >= (table.total_pages || 1) ? "disabled" : ""}>${__("Berikutnya")}</button>
                    </div>
                </div>
            </div>
        `;
    }

    function phase2Args(tabKey, page) {
        return {
            from_date: state.from_date,
            to_date: state.to_date,
            warehouse: state.warehouse,
            item_code: state.phase2_filters[tabKey]?.item_code || "",
            item_name: state.phase2_filters[tabKey]?.item_name || "",
            warehouse_filter: state.phase2_filters[tabKey]?.warehouse || "",
            column_filters: JSON.stringify(state.phase2_filters[tabKey] || {}),
            page: page || 1,
            page_length: PAGE_LENGTH
        };
    }

    function renderPhase2Tab(tabKey, data) {
        const content = root.find(`[data-phase2-content="${tabKey}"]`);
        const financialNote = tabKey === "impact"
            ? `<div class="demandiq-financial-note">
                <strong>${__("Catatan estimasi finansial:")}</strong>
                ${__("Estimasi Lost Gross Profit adalah screening estimate, bukan kerugian aktual atau angka akuntansi final. Estimasi lost demand memakai rata-rata penjualan kotor pada hari AVAILABLE selama periode analisis. Harga jual dan HPP dinilai per periode stockout.")}
            </div>`
            : "";

        content.html(
            phase2KpiCards(data.kpi || {}, tabKey) +
            financialNote +
            `<div class="demandiq-phase2-toolbar">
                <span class="demandiq-filter-hint">${__("Gunakan filter pada setiap kolom; hasil difilter otomatis tanpa menghitung ulang analisis.")}</span>
                <button class="btn btn-default btn-sm demandiq-phase2-export" data-tab="${tabKey}" ${state.exporting ? "disabled" : ""}><i class="fa fa-file-excel-o"></i> ${__("Export Excel (CSV)")}</button>
            </div>` +
            renderPhase2Table(data, tabKey)
        );
    }

    function invalidatePhase2Requests() {
        Object.keys(PHASE2_METHODS).concat(["quality", "impact"]).forEach(tabKey => {
            state.phase2_request_id[tabKey] = (state.phase2_request_id[tabKey] || 0) + 1;
            state.phase2_loading[tabKey] = false;
        });
    }

    function callPhase2Method(method, args) {
        return new Promise((resolve, reject) => {
            frappe.call({
                method,
                args: args || {},
                callback: function (response) {
                    if (response && response.message !== undefined) {
                        resolve(response.message);
                    } else {
                        reject(new Error("Empty response from DemandIQ."));
                    }
                },
                error: reject
            });
        });
    }

    function renderPhase2Error(tabKey, message) {
        root.find(`[data-phase2-content="${tabKey}"]`).html(
            `<div class="demandiq-error">${escapeHtml(message || __("Gagal memuat data. Periksa izin akses dan log server."))}</div>`
        );
    }

    async function loadStockoutQualityJob(tabKey, page, requestId, cacheKey, content) {
        const jobCacheKey = [
            state.from_date,
            state.to_date,
            state.warehouse
        ].join("|");
        let job = state.phase2_jobs[tabKey];

        try {
            // Job hanya bergantung pada tanggal dan gudang, bukan filter pencarian tabel.
            // Karena itu job yang sama dapat dipakai ulang untuk pencarian dan pagination.
            if (!job || job.cacheKey !== jobCacheKey || !job.jobId) {
                content.html(`<div class="demandiq-loading">${__("Menyiapkan background job Stock Quality...")}</div>`);

                const started = await callPhase2Method(
                    STOCKOUT_QUALITY_JOB_METHODS.start,
                    {
                        from_date: state.from_date,
                        to_date: state.to_date,
                        warehouse: state.warehouse
                    }
                );

                if (state.phase2_request_id[tabKey] !== requestId) return;
                if (!started || !started.job_id) {
                    throw new Error(__("Server tidak mengembalikan Job ID."));
                }

                job = {
                    cacheKey: jobCacheKey,
                    jobId: started.job_id,
                    status: started.status || "queued"
                };
                state.phase2_jobs[tabKey] = job;
            }

            while (state.phase2_request_id[tabKey] === requestId) {
                const status = await callPhase2Method(
                    STOCKOUT_QUALITY_JOB_METHODS.status,
                    { job_id: job.jobId }
                );

                if (state.phase2_request_id[tabKey] !== requestId) return;

                job.status = status.status || "unknown";

                if (job.status === "completed") {
                    content.html(`<div class="demandiq-loading">${__("Memuat hasil Stock Quality...")}</div>`);

                    const result = await callPhase2Method(
                        STOCKOUT_QUALITY_JOB_METHODS.result,
                        {
                            job_id: job.jobId,
                            item_code: state.phase2_filters[tabKey]?.item_code || "",
                            item_name: state.phase2_filters[tabKey]?.item_name || "",
                            warehouse_filter: state.phase2_filters[tabKey]?.warehouse || "",
                            column_filters: JSON.stringify(state.phase2_filters[tabKey] || {}),
                            page,
                            page_length: PAGE_LENGTH
                        }
                    );

                    if (state.phase2_request_id[tabKey] !== requestId) return;
                    if (!result || !result.table || !result.kpi) {
                        throw new Error(__("Hasil background job tidak lengkap."));
                    }

                    state.phase2_loading[tabKey] = false;
                    setAnalysisLoading(false);
                    state.phase2_data[tabKey] = {
                        cacheKey,
                        page,
                        data: result
                    };
                    renderPhase2Tab(tabKey, result);
                    return;
                }

                if (job.status === "failed") {
                    state.phase2_loading[tabKey] = false;
                    setAnalysisLoading(false);
                    delete state.phase2_jobs[tabKey];
                    renderPhase2Error(
                        tabKey,
                        status.error || __("Background job Stock Quality gagal diproses.")
                    );
                    return;
                }

                if (job.status !== "queued" && job.status !== "running") {
                    throw new Error(__("Status background job tidak dikenali."));
                }

                content.html(
                    `<div class="demandiq-loading">${__("Stock Quality sedang diproses di background...")}<br><small>${escapeHtml(job.status.toUpperCase())}</small></div>`
                );

                await new Promise(resolve => setTimeout(resolve, STOCKOUT_QUALITY_POLL_INTERVAL));
            }
        } catch (error) {
            if (state.phase2_request_id[tabKey] !== requestId) return;

            state.phase2_loading[tabKey] = false;
            setAnalysisLoading(false);
            console.error("DemandIQ Stock Quality background job failed:", error);
            renderPhase2Error(
                tabKey,
                error && error.message
                    ? error.message
                    : __("Gagal menjalankan background job Stock Quality. Periksa log server.")
            );
        }
    }


    async function loadStockAvailabilityJob(tabKey, page, requestId, cacheKey, content) {
        const jobCacheKey = [
            state.from_date,
            state.to_date,
            state.warehouse
        ].join("|");
        let job = state.phase2_jobs[tabKey];

        try {
            // Job hanya bergantung pada tanggal dan gudang.
            // Search dan pagination membaca hasil JSON job yang sama.
            if (!job || job.cacheKey !== jobCacheKey || !job.jobId) {
                content.html(`<div class="demandiq-loading">${__("Menyiapkan background job Stock Availability...")}</div>`);

                const started = await callPhase2Method(
                    STOCK_AVAILABILITY_JOB_METHODS.start,
                    {
                        from_date: state.from_date,
                        to_date: state.to_date,
                        warehouse: state.warehouse
                    }
                );

                if (state.phase2_request_id[tabKey] !== requestId) return;
                if (!started || !started.job_id) {
                    throw new Error(__("Server tidak mengembalikan Job ID."));
                }

                job = {
                    cacheKey: jobCacheKey,
                    jobId: started.job_id,
                    status: started.status || "queued"
                };
                state.phase2_jobs[tabKey] = job;
            }

            while (state.phase2_request_id[tabKey] === requestId) {
                const status = await callPhase2Method(
                    STOCK_AVAILABILITY_JOB_METHODS.status,
                    { job_id: job.jobId }
                );

                if (state.phase2_request_id[tabKey] !== requestId) return;

                job.status = status.status || "unknown";

                if (job.status === "completed") {
                    content.html(`<div class="demandiq-loading">${__("Memuat hasil Stock Availability...")}</div>`);

                    const result = await callPhase2Method(
                        STOCK_AVAILABILITY_JOB_METHODS.result,
                        {
                            job_id: job.jobId,
                            item_code: state.phase2_filters[tabKey]?.item_code || "",
                            item_name: state.phase2_filters[tabKey]?.item_name || "",
                            warehouse_filter: state.phase2_filters[tabKey]?.warehouse || "",
                            column_filters: JSON.stringify(state.phase2_filters[tabKey] || {}),
                            page,
                            page_length: PAGE_LENGTH
                        }
                    );

                    if (state.phase2_request_id[tabKey] !== requestId) return;
                    if (!result || !result.table || !result.kpi) {
                        throw new Error(__("Hasil background job tidak lengkap."));
                    }

                    state.phase2_loading[tabKey] = false;
                    setAnalysisLoading(false);
                    state.phase2_data[tabKey] = {
                        cacheKey,
                        page,
                        data: result
                    };
                    renderPhase2Tab(tabKey, result);
                    return;
                }

                if (job.status === "failed") {
                    state.phase2_loading[tabKey] = false;
                    setAnalysisLoading(false);
                    delete state.phase2_jobs[tabKey];
                    renderPhase2Error(
                        tabKey,
                        status.error || __("Background job Stock Availability gagal diproses.")
                    );
                    return;
                }

                if (job.status !== "queued" && job.status !== "running") {
                    throw new Error(__("Status background job tidak dikenali."));
                }

                content.html(
                    `<div class="demandiq-loading">${__("Stock Availability sedang diproses di background...")}<br><small>${escapeHtml(job.status.toUpperCase())}</small></div>`
                );

                await new Promise(resolve => setTimeout(resolve, STOCKOUT_QUALITY_POLL_INTERVAL));
            }
        } catch (error) {
            if (state.phase2_request_id[tabKey] !== requestId) return;

            state.phase2_loading[tabKey] = false;
            setAnalysisLoading(false);
            console.error("DemandIQ Stock Availability background job failed:", error);
            renderPhase2Error(
                tabKey,
                error && error.message
                    ? error.message
                    : __("Gagal menjalankan background job Stock Availability. Periksa log server.")
            );
        }
    }

    async function loadStockoutImpactJob(tabKey, page, requestId, cacheKey, content) {
        const jobCacheKey = [
            state.from_date,
            state.to_date,
            state.warehouse
        ].join("|");
        let job = state.phase2_jobs[tabKey];

        try {
            // Impact job hanya bergantung pada tanggal dan gudang.
            // Search dan pagination menggunakan hasil JSON job yang sama.
            if (!job || job.cacheKey !== jobCacheKey || !job.jobId) {
                content.html(`<div class="demandiq-loading">${__("Menyiapkan background job Stockout Impact...")}</div>`);

                const started = await callPhase2Method(
                    STOCKOUT_IMPACT_JOB_METHODS.start,
                    {
                        from_date: state.from_date,
                        to_date: state.to_date,
                        warehouse: state.warehouse
                    }
                );

                if (state.phase2_request_id[tabKey] !== requestId) return;
                if (!started || !started.job_id) {
                    throw new Error(__("Server tidak mengembalikan Job ID."));
                }

                job = {
                    cacheKey: jobCacheKey,
                    jobId: started.job_id,
                    status: started.status || "queued"
                };
                state.phase2_jobs[tabKey] = job;
            }

            while (state.phase2_request_id[tabKey] === requestId) {
                const status = await callPhase2Method(
                    STOCKOUT_IMPACT_JOB_METHODS.status,
                    { job_id: job.jobId }
                );

                if (state.phase2_request_id[tabKey] !== requestId) return;

                job.status = status.status || "unknown";

                if (job.status === "completed") {
                    content.html(`<div class="demandiq-loading">${__("Memuat hasil Stockout Impact...")}</div>`);

                    const result = await callPhase2Method(
                        STOCKOUT_IMPACT_JOB_METHODS.result,
                        {
                            job_id: job.jobId,
                            item_code: state.phase2_filters[tabKey]?.item_code || "",
                            item_name: state.phase2_filters[tabKey]?.item_name || "",
                            warehouse_filter: state.phase2_filters[tabKey]?.warehouse || "",
                            column_filters: JSON.stringify(state.phase2_filters[tabKey] || {}),
                            page,
                            page_length: PAGE_LENGTH
                        }
                    );

                    if (state.phase2_request_id[tabKey] !== requestId) return;
                    if (!result || !result.table || !result.kpi) {
                        throw new Error(__("Hasil background job tidak lengkap."));
                    }

                    state.phase2_loading[tabKey] = false;
                    setAnalysisLoading(false);
                    state.phase2_data[tabKey] = {
                        cacheKey,
                        page,
                        data: result
                    };
                    renderPhase2Tab(tabKey, result);
                    return;
                }

                if (job.status === "failed") {
                    state.phase2_loading[tabKey] = false;
                    setAnalysisLoading(false);
                    delete state.phase2_jobs[tabKey];
                    renderPhase2Error(
                        tabKey,
                        status.error || __("Background job Stockout Impact gagal diproses.")
                    );
                    return;
                }

                if (job.status !== "queued" && job.status !== "running") {
                    throw new Error(__("Status background job tidak dikenali."));
                }

                content.html(
                    `<div class="demandiq-loading">${__("Stockout Impact sedang diproses di background...")}<br><small>${escapeHtml(job.status.toUpperCase())}</small></div>`
                );

                await new Promise(resolve => setTimeout(resolve, STOCKOUT_QUALITY_POLL_INTERVAL));
            }
        } catch (error) {
            if (state.phase2_request_id[tabKey] !== requestId) return;

            state.phase2_loading[tabKey] = false;
            setAnalysisLoading(false);
            console.error("DemandIQ Stockout Impact background job failed:", error);
            renderPhase2Error(
                tabKey,
                error && error.message
                    ? error.message
                    : __("Gagal menjalankan background job Stockout Impact. Periksa log server.")
            );
        }
    }

    function loadPhase2Tab(tabKey, page = 1, force = false) {
        if (!state.applied_filters) return;

        const cacheKey = [
            state.from_date,
            state.to_date,
            state.warehouse,
            JSON.stringify(state.phase2_filters[tabKey] || {})
        ].join("|");

        if (!force && state.phase2_data[tabKey]?.cacheKey === cacheKey && state.phase2_data[tabKey]?.page === page) {
            renderPhase2Tab(tabKey, state.phase2_data[tabKey].data);
            return;
        }

        const requestId = (state.phase2_request_id[tabKey] || 0) + 1;
        state.phase2_request_id[tabKey] = requestId;
        state.phase2_loading[tabKey] = true;
        setAnalysisLoading(true);

        const content = root.find(`[data-phase2-content="${tabKey}"]`);
        content.html(`<div class="demandiq-loading">${__("Sedang memuat analisis...")}</div>`);

        if (tabKey === "availability") {
            loadStockAvailabilityJob(tabKey, page, requestId, cacheKey, content);
            return;
        }

        if (tabKey === "quality") {
            loadStockoutQualityJob(tabKey, page, requestId, cacheKey, content);
            return;
        }

        if (tabKey === "impact") {
            loadStockoutImpactJob(tabKey, page, requestId, cacheKey, content);
            return;
        }

        const method = PHASE2_METHODS[tabKey];
        if (!method) {
            state.phase2_loading[tabKey] = false;
            setAnalysisLoading(false);
            return;
        }

        frappe.call({
            method,
            args: phase2Args(tabKey, page),
            callback: function (response) {
                if (state.phase2_request_id[tabKey] !== requestId) return;

                state.phase2_loading[tabKey] = false;
                setAnalysisLoading(false);
                if (!response || !response.message) {
                    content.html(`<div class="demandiq-error">${__("Server tidak mengembalikan data analisis.")}</div>`);
                    return;
                }

                state.phase2_data[tabKey] = {
                    cacheKey,
                    page,
                    data: response.message
                };
                renderPhase2Tab(tabKey, response.message);
            },
            error: function (error) {
                if (state.phase2_request_id[tabKey] !== requestId) return;

                state.phase2_loading[tabKey] = false;
                setAnalysisLoading(false);
                console.error(`DemandIQ ${tabKey} failed:`, error);
                content.html(`<div class="demandiq-error">${__("Gagal memuat data. Periksa izin akses dan log server.")}</div>`);
            }
        });
    }

    function activateTab(tabKey) {
        state.active_tab = tabKey;
        root.find(".demandiq-tab-button").removeClass("active").attr("aria-selected", "false");
        root.find(`.demandiq-tab-button[data-tab="${tabKey}"]`).addClass("active").attr("aria-selected", "true");
        root.find(".demandiq-tab-panel").removeClass("active");
        root.find(`[data-tab-panel="${tabKey}"]`).addClass("active");

        // Klik tab hanya mengganti tampilan. Tidak boleh memulai background job.
        // Job hanya dimulai secara eksplisit melalui tombol Terapkan Filter.
        if (tabKey !== "demand") {
            const cached = state.phase2_data[tabKey];
            const content = root.find(`[data-phase2-content="${tabKey}"]`);

            if (cached && cached.data) {
                renderPhase2Tab(tabKey, cached.data);
            } else if (state.phase2_loading[tabKey]) {
                // Request yang sudah dimulai melalui Terapkan Filter tetap berjalan.
            } else {
                content.html(`<div class="demandiq-empty-state"><strong>${escapeHtml(tabKey === "availability" ? __("Ketersediaan Stok") : tabKey === "quality" ? __("Analisis Stockout") : __("Dampak Stockout"))}</strong><span>${escapeHtml(state.applied_filters ? __("Belum ada hasil untuk tab ini. Tekan Terapkan Filter untuk menjalankan analisis.") : __("Pilih tanggal dan gudang, lalu tekan Terapkan Filter untuk menjalankan analisis."))}</span></div>`);
            }
        }
    }

    root.on("click", ".demandiq-tab-button", function () {
        activateTab($(this).data("tab"));
    });

    root.on("click", ".demandiq-financial-detail-button", function () {
        const rowIndex = Number($(this).attr("data-row"));
        if (!Number.isInteger(rowIndex) || rowIndex < 0) return;

        const detailRow = root.find(`[data-financial-detail-row="${rowIndex}"]`);
        if (!detailRow.length) return;

        const willShow = detailRow.prop("hidden");
        detailRow.prop("hidden", !willShow);
        $(this).text(willShow ? __("Tutup Detail") : __("Lihat Detail"));
    });

    root.on("input", "[data-phase2-column-filter]", function () {
        if (!state.applied_filters) return;
        const tabKey = $(this).data("tab");
        const field = $(this).data("phase2-column-filter");
        if (!field) return;
        if (!state.phase2_filters[tabKey] || typeof state.phase2_filters[tabKey] !== "object") {
            state.phase2_filters[tabKey] = {};
        }
        state.phase2_filters[tabKey][field] = $(this).val() || "";
        clearTimeout(state.phase2_filter_timers[tabKey]);
        state.phase2_filter_timers[tabKey] = setTimeout(() => {
            if (state.active_tab !== tabKey) return;
            state.phase2_data[tabKey] = null;
            loadPhase2Tab(tabKey, 1, true);
        }, 350);
    });

    async function exportPhase2Tab(tabKey) {
        const job = state.phase2_jobs[tabKey];
        const methods = tabKey === "availability" ? STOCK_AVAILABILITY_JOB_METHODS
            : tabKey === "quality" ? STOCKOUT_QUALITY_JOB_METHODS
            : STOCKOUT_IMPACT_JOB_METHODS;
        if (!job || job.status !== "completed" || state.exporting) {
            frappe.msgprint(__("Hasil analisis belum siap untuk diekspor."));
            return;
        }

        const filters = state.phase2_filters[tabKey] || {};
        const commonArgs = {
            job_id: job.jobId,
            item_code: filters.item_code || "",
            item_name: filters.item_name || "",
            warehouse_filter: filters.warehouse || "",
            column_filters: JSON.stringify(filters),
            page_length: 100
        };
        state.exporting = true;
        root.find(`.demandiq-phase2-export[data-tab="${tabKey}"]`).prop("disabled", true);
        try {
            const first = await callPhase2Method(methods.result, { ...commonArgs, page: 1 });
            const rows = [...(first.table?.rows || [])];
            const pages = Number(first.table?.total_pages || 1);
            for (let pageNumber = 2; pageNumber <= pages; pageNumber++) {
                const result = await callPhase2Method(methods.result, { ...commonArgs, page: pageNumber });
                rows.push(...(result.table?.rows || []));
            }
            if (!rows.length) {
                frappe.msgprint(__("Tidak ada baris untuk diekspor."));
                return;
            }
            const columns = phase2Columns(tabKey).filter(column => column[1] !== "_financial_details");
            const csv = [
                columns.map(column => csvCell(column[0])).join(","),
                ...rows.map(row => columns.map(column => csvCell(row[column[1]])).join(","))
            ].join("\r\n");
            const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = `DemandIQ_${tabKey}_${state.from_date}_${state.to_date}.csv`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            URL.revokeObjectURL(url);
            frappe.show_alert({ message: __("Berhasil mengekspor {0} baris.").replace("{0}", formatNumber(rows.length)), indicator: "green" });
        } catch (error) {
            console.error("DemandIQ Phase 2 export failed:", error);
            frappe.msgprint({ title: __("Ekspor Gagal"), indicator: "red", message: __("Gagal mengekspor hasil analisis. Periksa log server.") });
        } finally {
            state.exporting = false;
            root.find(`.demandiq-phase2-export[data-tab="${tabKey}"]`).prop("disabled", false);
        }
    }

    root.on("click", ".demandiq-phase2-export", function () {
        exportPhase2Tab($(this).data("tab"));
    });

    root.on("click", ".demandiq-phase2-prev", function () {
        if (!state.applied_filters || state.analysis_loading) return;
        const tabKey = $(this).data("tab");
        const current = state.phase2_data[tabKey]?.page || 1;
        if (current > 1) loadPhase2Tab(tabKey, current - 1, true);
    });

    root.on("click", ".demandiq-phase2-next", function () {
        if (!state.applied_filters || state.analysis_loading) return;
        const tabKey = $(this).data("tab");
        const cached = state.phase2_data[tabKey];
        if (cached && cached.page < (cached.data.table?.total_pages || 1)) {
            loadPhase2Tab(tabKey, cached.page + 1, true);
        }
    });

    // =====================================================
    // APPLY GLOBAL FILTERS
    // =====================================================

    root.on("click", ".demandiq-apply", function () {
        if (state.analysis_loading) return;

        const fromDate = root.find(".demandiq-from-date").val();
        const toDate = root.find(".demandiq-to-date").val();

        if (!fromDate || !toDate) {
            frappe.msgprint(
                __("Pilih tanggal awal dan tanggal akhir.")
            );
            return;
        }

        if (fromDate > toDate) {
            frappe.msgprint(
                __("Tanggal awal tidak boleh melebihi tanggal akhir.")
            );
            return;
        }

        clearTimeout(state.demand_filter_timer);

        const nextWarehouse = root.find(".demandiq-warehouse").val() || "";
        const previousContextKey = state.applied_filters
            ? [state.from_date, state.to_date, state.warehouse].join("|")
            : null;
        const nextContextKey = [fromDate, toDate, nextWarehouse].join("|");
        const contextChanged = previousContextKey !== nextContextKey;

        state.from_date = fromDate;
        state.to_date = toDate;
        state.warehouse = nextWarehouse;
        state.applied_filters = { ...state.filters };
        state.page = 1;

        if (contextChanged) {
            // Tanggal/gudang berubah: semua hasil Phase 2 dari konteks lama
            // memang tidak lagi valid dan harus dibersihkan bersama-sama.
            state.context_version += 1;
            state.request_id += 1;
            state.data = null;
            state.phase2_filters = {};
            Object.keys(state.phase2_filter_timers).forEach(key => clearTimeout(state.phase2_filter_timers[key]));
            state.phase2_filter_timers = {};

            // Batalkan request lama agar respons konteks sebelumnya tidak
            // dapat menimpa cache atau tampilan konteks yang baru.
            invalidatePhase2Requests();
            state.phase2_data = {};
            state.phase2_jobs = {};
        }

        // Jika konteks tanggal/gudang tetap sama, cache dan Job ID tab lain
        // dipertahankan. Apply Filter hanya memuat ulang tab yang sedang aktif.
        if (state.active_tab === "demand") {
            loadDashboard();
        } else {
            loadPhase2Tab(state.active_tab, 1, true);
        }
    });


    // =====================================================
    // COLUMN FILTER INPUTS
    // =====================================================

    function scheduleDemandColumnFilter() {
        clearTimeout(state.demand_filter_timer);
        state.demand_filter_timer = setTimeout(() => {
            if (!state.applied_filters || state.active_tab !== "demand") return;
            state.applied_filters = { ...state.filters };
            state.page = 1;
            state.data = null;
            loadDashboard();
        }, 350);
    }

    root.on("input", '.demandiq-column-filter:not(select)', function () {
        const field = $(this).data("filter");
        if (field) {
            state.filters[field] = $(this).val() || "";
            scheduleDemandColumnFilter();
        }
    });

    root.on("change", '.demandiq-column-filter[data-filter="demand_pattern"]', function () {
        state.filters.demand_pattern = $(this).val() || "";
        scheduleDemandColumnFilter();
    });

    // =====================================================
    // EXPORT ALL FILTERED ROWS
    // =====================================================

    function csvCell(value) {
        const text = value === null || value === undefined ? "" : String(value);
        return '"' + text.replace(/"/g, '""') + '"';
    }

    function downloadCsv(rows) {
        const columns = [
            ["Item Code", "item_code"],
            ["Item Name", "item_name"],
            ["Warehouse", "warehouse"],
            ["Pola Penjualan", "demand_pattern"],
            ["Penjualan Kotor", "gross_demand_qty"],
            ["Returns", "return_qty"],
            ["Penjualan Bersih", "net_demand_qty"],
            ["Rata-rata Penjualan Harian", "average_daily_demand"],
            ["ADI", "adi"],
            ["CV²", "nonzero_demand_cv_squared"],
            ["Sales Days", "sales_days"]
        ];

        const lines = [
            columns.map(column => csvCell(column[0])).join(","),
            ...rows.map(row => columns.map(column => csvCell(row[column[1]])).join(","))
        ];

        const blob = new Blob(["\uFEFF" + lines.join("\r\n")], {
            type: "text/csv;charset=utf-8;"
        });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        const from = state.from_date || "from";
        const to = state.to_date || "to";
        link.href = url;
        link.download = `DemandIQ_${from}_${to}.csv`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    }

    async function exportAllFilteredRows() {
        if (!state.data || state.exporting || !state.applied_filters || state.analysis_loading) return;

        state.exporting = true;
        root.find(".demandiq-export").prop("disabled", true);

        try {
            const commonArgs = {
                from_date: state.from_date,
                to_date: state.to_date,
                warehouse: state.warehouse,
                page_length: 100,
                ...getFilterArgs()
            };

            const firstPage = await callDashboard({ ...commonArgs, page: 1 });
            const allRows = [...(firstPage.table?.rows || [])];
            const totalPages = Number(firstPage.table?.total_pages || 1);

            for (let pageNumber = 2; pageNumber <= totalPages; pageNumber++) {
                const pageData = await callDashboard({ ...commonArgs, page: pageNumber });
                allRows.push(...(pageData.table?.rows || []));
            }

            if (!allRows.length) {
                frappe.msgprint(__("Tidak ada baris untuk diekspor."));
                return;
            }

            downloadCsv(allRows);
            frappe.show_alert({
                message: __("Berhasil mengekspor {0} baris.").replace("{0}", formatNumber(allRows.length)),
                indicator: "green"
            });
        } catch (error) {
            console.error("DemandIQ export failed:", error);
            frappe.msgprint({
                title: __("Ekspor Gagal"),
                indicator: "red",
                message: __("Unable to export DemandIQ data. Please try again or check the server logs.")
            });
        } finally {
            state.exporting = false;
            root.find(".demandiq-export").prop("disabled", false);
        }
    }

    root.on("click", ".demandiq-export", exportAllFilteredRows);

    // =====================================================
    // PAGINATION
    // =====================================================

    root.on("click", ".demandiq-prev", function () {
        if (
            state.data &&
            state.applied_filters &&
            state.page > 1 &&
            !state.analysis_loading
        ) {
            state.page -= 1;
            loadDashboard();
        }
    });

    root.on("click", ".demandiq-next", function () {
        if (
            state.data &&
            state.applied_filters &&
            state.page < state.data.table.total_pages &&
            !state.analysis_loading
        ) {
            state.page += 1;
            loadDashboard();
        }
    });

    // =====================================================
    // INITIAL FILTER OPTIONS LOAD
    // =====================================================

    function loadWarehouseOptions() {
        frappe.call({
            method: "gembira_demandiq.api.dashboard.get_filter_options",
            callback: function (response) {
                if (!response.message) {
                    frappe.msgprint({
                        title: __("DemandIQ"),
                        indicator: "red",
                        message: __("Gagal memuat pilihan gudang.")
                    });
                    return;
                }

                populateWarehouses(response.message.warehouses || []);
            },
            error: function () {
                frappe.msgprint({
                    title: __("DemandIQ"),
                    indicator: "red",
                    message: __("Gagal memuat pilihan gudang. Periksa izin akses dan log server.")
                });
            }
        });
    }

    // Hanya metadata gudang yang dimuat saat halaman dibuka. Semua analisis menunggu Apply Filter.
    loadWarehouseOptions();
};
