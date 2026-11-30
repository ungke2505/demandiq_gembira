
//home/gembira/frappe-bench/apps/gembira_demandiq/gembira_demandiq/gembira_demandiq/page/demand_iq_dashboard/demand_iq_dashboard.js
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
        exporting: false,
        request_id: 0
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

        @media (max-width: 900px) {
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
                    <label>${__("From Date")}</label>
                    <input type="date" class="demandiq-from-date">
                </div>

                <div class="demandiq-filter">
                    <label>${__("To Date")}</label>
                    <input type="date" class="demandiq-to-date">
                </div>

                <div class="demandiq-filter">
                    <label>${__("Warehouse")}</label>
                    <select class="demandiq-warehouse">
                        <option value="">
                            ${__("All Store")}
                        </option>
                    </select>
                </div>

                <div class="demandiq-actions">

                    <button class="btn btn-primary demandiq-apply">
                        <i class="fa fa-filter"></i>
                        ${__("Apply Filters")}
                    </button>

                </div>

            </div>

            <div class="demandiq-content">
                <div class="demandiq-empty-state">
                    <i class="fa fa-filter"></i>
                    <strong>${__("Ready to analyze demand")}</strong>
                    <span>${__("Select your filters, then click Apply Filters to load DemandIQ data.")}</span>
                </div>
            </div>

        </div>
    `);

    $(page.main).empty().append(root);

    root.find(".demandiq-from-date").val(state.from_date);
    root.find(".demandiq-to-date").val(state.to_date);
    state.applied_filters = { ...state.filters };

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
            SMOOTH: __("Smooth"),
            ERRATIC: __("Erratic"),
            INTERMITTENT: __("Intermittent"),
            LUMPY: __("Lumpy"),
            INSUFFICIENT_HISTORY: __("Insufficient History"),
            RETURN_ONLY: __("Return Only"),
            NO_POSITIVE_SALES: __("No Positive Sales")
        };

        return labels[pattern] || pattern || "-";
    }

    const PATTERN_HELP = {
        SMOOTH: __("Penjualan terjadi cukup rutin dan jumlah barang yang terjual relatif stabil."),
        ERRATIC: __("Penjualan cukup sering terjadi, tetapi jumlah barang yang terjual naik-turun cukup besar."),
        INTERMITTENT: __("Penjualan jarang terjadi, tetapi ketika terjadi jumlahnya relatif tidak banyak berubah."),
        LUMPY: __("Penjualan jarang terjadi dan jumlah barang yang terjual juga sangat berubah-ubah."),
        INSUFFICIENT_HISTORY: __("Riwayat penjualan belum cukup untuk menentukan pola permintaan dengan memadai."),
        RETURN_ONLY: __("Selama periode analisis, yang tercatat hanya pengembalian barang. Tidak ditemukan penjualan positif."),
        NO_POSITIVE_SALES: __("Selama periode analisis, tidak ditemukan penjualan barang dengan jumlah lebih dari nol. Ini tidak otomatis berarti barang tidak diminati; barang mungkin tidak tersedia atau belum ada transaksi." )
    };

    const TERM_HELP = {
        item_code: __("Kode unik barang di sistem."),
        item_name: __("Nama atau deskripsi barang sesuai Item Master."),
        warehouse: __("Gudang atau toko tempat permintaan barang tercatat."),
        demand_pattern: __("Pengelompokan pola permintaan berdasarkan frekuensi dan variasi penjualan."),
        gross_demand_qty: __("Total kuantitas penjualan sebelum dikurangi barang retur."),
        return_qty: __("Total kuantitas barang yang dikembalikan pelanggan."),
        net_demand_qty: __("Penjualan kotor dikurangi kuantitas retur."),
        average_daily_demand: __("Rata-rata kuantitas penjualan bersih per hari kalender selama periode analisis."),
        adi: __("Average Demand Interval: rata-rata jarak hari antar hari yang memiliki penjualan positif. Nilai lebih tinggi berarti penjualan lebih jarang."),
        nonzero_demand_cv_squared: __("CV²: ukuran seberapa besar perubahan jumlah penjualan pada hari-hari yang memiliki penjualan positif. Nilai lebih tinggi berarti jumlah penjualan lebih tidak stabil."),
        sales_days: __("Jumlah hari dalam periode analisis ketika terdapat penjualan positif."),
        transaction_days: __("Jumlah hari yang memiliki catatan transaksi dalam agregasi DemandIQ."),
        positive_demand_qty_sum: __("Total kuantitas penjualan positif; retur tidak dihitung sebagai penjualan."),
        adi_threshold: __("Batas ADI 1,32 digunakan untuk membedakan permintaan yang relatif sering dan yang jarang terjadi."),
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
    // KPI
    // =====================================================

    function renderKpis(kpi) {
        const cards = [
            {
                label: __("Total Demand Profiles"),
                help: __("Jumlah kombinasi barang dan gudang yang dianalisis."),
                value: formatNumber(kpi.total_profiles)
            },
            {
                label: __("Unique SKUs"),
                help: __("Jumlah kode barang berbeda dalam hasil analisis."),
                value: formatNumber(kpi.unique_skus)
            },
            {
                label: __("Warehouses"),
                help: __("Jumlah gudang atau toko yang memiliki profil permintaan dalam hasil analisis."),
                value: formatNumber(kpi.unique_warehouses)
            },
            {
                label: __("Analysis Period"),
                help: __("Jumlah hari kalender dari tanggal awal sampai tanggal akhir analisis."),
                value: `${formatNumber(kpi.calendar_days)} ${__("Days")}`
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
                    ${__("Demand Pattern Distribution")}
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
                        <span>${__("Total Profiles")}</span>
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
                <th><input type="text" class="demandiq-column-filter" data-filter="item_code" placeholder="${__("Filter code")}" value="${escapeHtml(state.filters.item_code)}"></th>
                <th><input type="text" class="demandiq-column-filter" data-filter="item_name" placeholder="${__("Filter item name")}" value="${escapeHtml(state.filters.item_name)}"></th>
                <th><input type="text" class="demandiq-column-filter" data-filter="warehouse_filter" placeholder="${__("Filter warehouse")}" value="${escapeHtml(state.filters.warehouse_filter)}"></th>
                <th>
                    <select class="demandiq-column-filter" data-filter="demand_pattern">
                        ${patternOptions.map(pattern => `<option value="${escapeHtml(pattern)}" ${state.filters.demand_pattern === pattern ? "selected" : ""}>${pattern ? escapeHtml(getPatternLabel(pattern)) : escapeHtml(__("All Patterns"))}</option>`).join("")}
                    </select>
                </th>
                <th colspan="7"><div class="demandiq-filter-hint">${__("Use the text filters for Item Code, Item Name and Warehouse, or select a Demand Pattern. Click Apply Filters to apply them.")}</div></th>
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
                label: __("Warehouse"),
                key: "warehouse",
                help: TERM_HELP.warehouse
            },
            {
                label: __("Demand Pattern"),
                key: "demand_pattern",
                help: TERM_HELP.demand_pattern
            },
            {
                label: __("Gross Demand"),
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
                label: __("Net Demand"),
                key: "net_demand_qty",
                help: TERM_HELP.net_demand_qty,
                numeric: true,
                decimals: 2
            },
            {
                label: __("Avg / Day"),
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
                label: __("Sales Days"),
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
                        ${__("Demand Profiles")}
                    </h3>
                    <div class="demandiq-table-heading-actions">
                        <span class="demandiq-filter-hint">${__("Export includes all rows matching the applied filters.")}</span>
                        <button class="btn btn-default btn-sm demandiq-export" ${state.exporting ? "disabled" : ""}>
                            <i class="fa fa-file-excel-o"></i> ${__("Export to Excel")}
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
                                            ${__("No demand profiles found.")}
                                        </div>
                                    </td>
                                </tr>
                            `}
                        </tbody>

                    </table>

                </div>

                <div class="demandiq-table-footer">

                    <div>
                        ${__("Showing")} ${formatNumber(start)}
                        – ${formatNumber(end)}
                        ${__("of")} ${formatNumber(table.total_rows)}
                    </div>

                    <div class="demandiq-pagination">

                        <button
                            class="btn btn-default btn-sm demandiq-prev"
                            ${table.page <= 1 ? "disabled" : ""}
                        >
                            ${__("Previous")}
                        </button>

                        <span>
                            ${__("Page")} ${formatNumber(table.page)}
                            ${__("of")} ${formatNumber(table.total_pages)}
                        </span>

                        <button
                            class="btn btn-default btn-sm demandiq-next"
                            ${table.page >= table.total_pages ? "disabled" : ""}
                        >
                            ${__("Next")}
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
                text: __("All Store")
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

    function setLoading(loading) {
        state.loading = loading;
        root.find(".demandiq-apply").prop("disabled", loading);
        root.find(".demandiq-content").toggleClass("demandiq-loading-overlay", loading);
    }

    // =====================================================
    // LOAD DASHBOARD
    // =====================================================

    function loadDashboard() {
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
                    title: __("DemandIQ Error"),
                    indicator: "red",
                    message: __(
                        "Unable to load DemandIQ data. Please check your permissions and server logs."
                    )
                });
            }
        });
    }

    // =====================================================
    // APPLY GLOBAL FILTERS
    // =====================================================

    root.on("click", ".demandiq-apply", function () {
        const fromDate = root.find(".demandiq-from-date").val();
        const toDate = root.find(".demandiq-to-date").val();

        if (!fromDate || !toDate) {
            frappe.msgprint(
                __("Please select both dates.")
            );
            return;
        }

        if (fromDate > toDate) {
            frappe.msgprint(
                __("From Date cannot be later than To Date.")
            );
            return;
        }

        state.from_date = fromDate;
        state.to_date = toDate;

        state.warehouse =
            root.find(".demandiq-warehouse").val() || "";

        state.applied_filters = { ...state.filters };
        state.page = 1;

        loadDashboard();
    });


    // =====================================================
    // COLUMN FILTER INPUTS
    // =====================================================

    root.on("input", '.demandiq-column-filter:not(select)', function () {
        const field = $(this).data("filter");
        if (field) state.filters[field] = $(this).val() || "";
    });

    root.on("change", '.demandiq-column-filter[data-filter="demand_pattern"]', function () {
        state.filters.demand_pattern = $(this).val() || "";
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
            ["Demand Pattern", "demand_pattern"],
            ["Gross Demand", "gross_demand_qty"],
            ["Returns", "return_qty"],
            ["Net Demand", "net_demand_qty"],
            ["Average Daily Demand", "average_daily_demand"],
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
        if (!state.data || state.exporting || !state.applied_filters) return;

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
                frappe.msgprint(__("There are no rows to export."));
                return;
            }

            downloadCsv(allRows);
            frappe.show_alert({
                message: __("Exported {0} rows.").replace("{0}", formatNumber(allRows.length)),
                indicator: "green"
            });
        } catch (error) {
            console.error("DemandIQ export failed:", error);
            frappe.msgprint({
                title: __("Export Failed"),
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
            state.page > 1 &&
            !state.loading
        ) {
            state.page -= 1;
            loadDashboard();
        }
    });

    root.on("click", ".demandiq-next", function () {
        if (
            state.data &&
            state.page < state.data.table.total_pages &&
            !state.loading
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
                        message: __("Unable to load store options.")
                    });
                    return;
                }

                populateWarehouses(response.message.warehouses || []);
            },
            error: function () {
                frappe.msgprint({
                    title: __("DemandIQ"),
                    indicator: "red",
                    message: __("Unable to load store options. Please check your permissions and server logs.")
                });
            }
        });
    }

    // Load only warehouse options. Demand data loads after Apply Filters.
    loadWarehouseOptions();
};