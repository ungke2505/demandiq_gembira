# Gembira DemandIQ

**Demand Forecasting and Inventory Intelligence Platform**

Gembira DemandIQ is an inventory intelligence application built on the Frappe Framework and ERPNext.

Its primary objective is to transform historical customer sales transactions into structured demand profiles that can support better inventory planning and replenishment decisions.

This repository currently represents **Phase 1: Demand Profiling**.

---

## 1. Project Overview

DemandIQ analyzes historical sales demand at the following grain:

- Item (SKU)
- Warehouse
- Date

Daily demand observations are aggregated into SKU × Warehouse profiles over a selected analysis period.

The resulting profiles classify demand behavior using two statistical measures:

- Average Demand Interval (ADI)
- Squared Coefficient of Variation (CV²)

The classification helps identify different demand patterns, including smooth, erratic, intermittent, and lumpy demand.

## 2. Phase 1 Features

Current Phase 1 capabilities include:

- Historical sales demand aggregation.
- SKU and warehouse demand profiling.
- Gross sales, returns, and net demand calculation.
- Demand pattern classification.
- Demand profile dashboard.
- Warehouse and item filtering.
- Prepared analysis report.
- Historical demand analysis across retail warehouses.

## 3. Data Sources

### Sales Invoice

The primary demand source is submitted ERPNext Sales Invoice Item data.

Eligible transactions:

- Sales Invoice with `docstatus = 1`.
- Sales Invoice Item quantities measured using `stock_qty`.
- Posting date determines the demand date.
- Item and warehouse determine the demand profile.

POS transactions and Sales Invoices with `update_stock = 0` are included when they meet the submitted invoice criteria.

### Demand Calculation

Demand is calculated as:

`Net Demand = Gross Demand - Returns`

Definitions:

- **Gross Demand:** Positive sales quantities.
- **Returns:** Returned quantities, tracked separately.
- **Net Demand:** Gross Demand minus Returns.

Sales returns are not treated as positive demand.

### Important Business Rules

- Sales Invoice transactions represent customer demand.
- Internal replenishment and stock transfers are not demand.
- Material Requests are not used as customer demand.
- Stock Ledger Entries (SLE) represent stock movements, not customer demand.
- Disabled stock items are excluded.
- Only stock items are considered.
- Quantities are analyzed in stock UOM.
- Missing sales days are treated as zero for average and frequency calculations.
- Zero sales during stockout periods are not automatically interpreted as true zero demand.
- Phase 1 does not estimate lost sales.

## 4. Demand Pattern Classification

Demand patterns are classified using ADI and CV².

### Average Demand Interval (ADI)

ADI measures the average number of calendar days between positive demand occurrences.

`ADI = Total Calendar Days / Number of Positive Demand Days`

### Squared Coefficient of Variation (CV²)

CV² measures the variability of positive daily demand quantities.

`CV² = Population Variance of Positive Daily Demand / Mean Positive Daily Demand²`

### Classification Thresholds

| Metric | Threshold |
|---|---:|
| ADI | 1.32 |
| CV² | 0.49 |
| Minimum positive demand days | 3 |

### Demand Pattern Labels

| Pattern | Description |
|---|---|
| SMOOTH | Frequent and relatively stable demand |
| ERRATIC | Frequent but highly variable demand |
| INTERMITTENT | Infrequent but relatively stable positive demand |
| LUMPY | Infrequent and highly variable positive demand |
| INSUFFICIENT_HISTORY | Not enough positive demand observations |
| RETURN_ONLY | Returns exist without positive sales |
| NO_POSITIVE_SALES | No positive sales during the selected period |

`NO_POSITIVE_SALES` does not automatically mean that an item has no demand.

`RETURN_ONLY` identifies items with return transactions but no positive sales during the selected period.

## 5. Application Architecture

The application follows a modular structure.

```text
gembira_demandiq/
├── api/
│   └── dashboard.py
├── repositories/
│   ├── demand.py
│   ├── demand_profile.py
│   ├── sales_invoice.py
│   ├── stock_availability.py
│   ├── stock_ledger.py
│   ├── stockout_impact.py
│   ├── stockout_quality.py
│   └── warehouse.py
├── gembira_demandiq/
│   ├── page/
│   │   └── demand_iq_dashboard/
│   │       ├── demand_iq_dashboard.js
│   │       └── demand_iq_dashboard.json
│   └── report/
│       └── demandiq_prepared_analysis/
│           ├── demandiq_prepared_analysis.js
│           ├── demandiq_prepared_analysis.json
│           └── demandiq_prepared_analysis.py
└── page/
```

### Main Components

- `api/dashboard.py`: Dashboard API and response preparation.
- `repositories/demand.py`: Demand data access.
- `repositories/demand_profile.py`: Demand profile aggregation and classification.
- `repositories/sales_invoice.py`: Sales Invoice data access.
- `repositories/stock_availability.py`: Stock availability analysis.
- `repositories/stock_ledger.py`: Stock ledger analysis.
- `repositories/stockout_impact.py`: Stockout impact analysis.
- `repositories/stockout_quality.py`: Stockout data quality analysis.
- `repositories/warehouse.py`: Warehouse data access.

## 6. Performance and Database Indexes

DemandIQ processes historical Sales Invoice Item data and uses database indexes to improve query performance.

The following indexes were added and tested in the development environment.

### Sales Invoice Item

| Index | Columns |
|---|---|
| `idx_sii_warehouse_parent` | `warehouse, parent` |

### Sales Invoice

| Index | Columns |
|---|---|
| `idx_sales_invoice_optimized` | `docstatus, posting_date, pos_profile, customer_group` |
| `idx_sales_invoice_sum` | `docstatus, posting_date, pos_profile, customer_group, base_grand_total` |
| `idx_sales_invoice_count` | `docstatus, posting_date, pos_profile` |

**Deployment warning:**

These indexes are development-environment optimizations, not automatic migrations.

Before applying them to production or another site:

1. Inspect existing indexes.
2. Compare index names and column definitions.
3. Check query execution plans.
4. Evaluate production database workload.
5. Apply only missing and justified indexes.

Do not blindly execute index creation statements on production.

## 7. Development Benchmark

An annual demand profiling benchmark was conducted in the development environment.

| Metric | Result |
|---|---:|
| Analysis period | 2025 |
| Retail warehouses selected | 16 |
| SKU × Warehouse profiles | 61,046 |
| Unique SKUs | 7,020 |
| Warehouses with profiles | 15 |
| Execution time | 74.504 seconds |

The benchmark was executed with the MariaDB session query cache disabled.

These results are environment-specific and should not be treated as production performance guarantees.

## 8. Installation

DemandIQ is designed to run as a Frappe application within an ERPNext bench.

### Get the application

```bash
bench get-app git@github.com:ungke2505/demandiq_gembira.git
```

### Install on a site

```bash
bench --site <site-name> install-app gembira_demandiq
```

### Run migrations

```bash
bench --site <site-name> migrate
```

### Build assets

```bash
bench build --app gembira_demandiq
```

Replace `<site-name>` with the target Frappe site.

Installation and deployment should first be validated in a development or staging environment before production deployment.

## 9. Phase 1 Limitations

Phase 1 focuses on historical demand profiling.

The following capabilities are outside the current Phase 1 scope:

- Demand forecasting.
- Safety stock calculation.
- Reorder point calculation.
- Automatic replenishment recommendations.
- Lost sales estimation.
- Profitability analysis.

Demand patterns describe historical behavior and should not be interpreted as future demand predictions.

## 10. Development Roadmap

Future development may include:

- Demand forecasting.
- Inventory policy recommendations.
- Stockout-aware demand analysis.
- Replenishment intelligence.
- Advanced inventory analytics.
- Performance and caching improvements.

These are future development directions, not confirmed Phase 1 capabilities.

## 11. Technology Stack

- Frappe Framework
- ERPNext
- Python
- JavaScript
- MariaDB

## 12. License

MIT License.
