#/home/gembira/frappe-bench/apps/gembira_demandiq/gembira_demandiq/repositories/demand_profile.py
import math

import frappe
from frappe.utils import getdate

from gembira_demandiq.repositories.demand import (
    DEMAND_CATEGORIES,
    DEFAULT_CATEGORIES,
)

from gembira_demandiq.repositories.warehouse import (
    get_warehouse_map,
)


# =========================================================
# DEMAND CLASSIFICATION CONFIGURATION
# =========================================================

ADI_THRESHOLD = 1.32
CV_SQUARED_THRESHOLD = 0.49
MIN_DEMAND_OCCURRENCES = 3


# =========================================================
# DEMAND PATTERN CLASSIFICATION
# =========================================================

def classify_demand_pattern(
    adi,
    cv_squared,
    sales_days,
    return_qty=0,
):
    """
    Classify demand using ADI and CV².

    CV² uses positive daily demand quantities only.
    """

    if sales_days == 0:
        if return_qty > 0:
            return "RETURN_ONLY"

        return "NO_POSITIVE_SALES"

    if sales_days < MIN_DEMAND_OCCURRENCES:
        return "INSUFFICIENT_HISTORY"

    if adi is None or cv_squared is None:
        return "INSUFFICIENT_HISTORY"

    intermittent = adi >= ADI_THRESHOLD
    variable = cv_squared >= CV_SQUARED_THRESHOLD

    if not intermittent and not variable:
        return "SMOOTH"

    if not intermittent and variable:
        return "ERRATIC"

    if intermittent and not variable:
        return "INTERMITTENT"

    return "LUMPY"


# =========================================================
# WAREHOUSE SCOPE RESOLVER
# =========================================================

def resolve_profile_warehouses(
    categories=None,
    warehouse=None,
):
    """
    Resolve active leaf warehouses for profile analysis.

    Default:
        All active RETAIL warehouses.

    Individual:
        One explicitly selected active warehouse.

    Returns:
        Warehouse classification map.
        Selected warehouse names.
    """

    if categories is None:
        categories = DEFAULT_CATEGORIES

    if isinstance(categories, str):
        categories = (categories,)

    categories = tuple(
        category.upper().strip()
        for category in categories
    )

    if not categories:
        frappe.throw(
            "At least one demand category is required."
        )

    invalid_categories = [
        category
        for category in categories
        if category not in DEMAND_CATEGORIES
    ]

    if invalid_categories:
        frappe.throw(
            "Invalid demand categories: "
            + ", ".join(invalid_categories)
        )

    warehouse_map = get_warehouse_map(
        include_disabled=False
    )

    if warehouse:

        if warehouse not in warehouse_map:
            frappe.throw(
                "Warehouse not found, inactive, or not a leaf warehouse: "
                + warehouse
            )

        warehouse_data = warehouse_map[warehouse]

        if warehouse_data["category"] not in categories:
            frappe.throw(
                "Warehouse category "
                + warehouse_data["category"]
                + " is not included in the selected categories."
            )

        selected_warehouses = [warehouse]

    else:

        selected_warehouses = [
            name
            for name, data in warehouse_map.items()
            if data["category"] in categories
        ]

    return warehouse_map, selected_warehouses


# =========================================================
# SQL PROFILE AGGREGATION
# =========================================================

def get_profile_aggregates(
    from_date,
    to_date,
    warehouses,
):
    """
    Aggregate demand statistics directly in MariaDB, one warehouse
    per query.

    Stage 1:
        Aggregate Sales Invoice Item by:
        Date x SKU x Warehouse.

    Stage 2:
        Aggregate daily demand into:
        SKU x Warehouse.

    Warehouses are processed sequentially to avoid one large multi-
    warehouse query and its potentially expensive join/materialization
    plan. Only final SKU-Warehouse aggregates are returned to Python.
    """

    if not warehouses:
        return []

    # Preserve the caller's order while avoiding duplicate work.
    selected_warehouses = list(dict.fromkeys(warehouses))

    query = """
        SELECT
            daily.item_code,
            daily.stock_uom,
            daily.warehouse,

            SUM(daily.gross_qty) AS gross_demand_qty,
            SUM(daily.return_qty) AS return_qty,
            SUM(daily.net_qty) AS net_demand_qty,

            COUNT(*) AS transaction_days,

            SUM(
                CASE
                    WHEN daily.gross_qty > 0 THEN 1
                    ELSE 0
                END
            ) AS sales_days,

            SUM(
                CASE
                    WHEN daily.gross_qty > 0
                    THEN daily.gross_qty
                    ELSE 0
                END
            ) AS positive_demand_qty_sum,

            SUM(
                CASE
                    WHEN daily.gross_qty > 0
                    THEN POW(daily.gross_qty, 2)
                    ELSE 0
                END
            ) AS positive_demand_qty_squared_sum

        FROM (
            SELECT
                si.posting_date AS demand_date,
                sii.item_code,
                item.stock_uom AS stock_uom,
                sii.warehouse,

                SUM(
                    CASE
                        WHEN COALESCE(si.is_return, 0) = 0
                        THEN COALESCE(sii.stock_qty, 0)
                        ELSE 0
                    END
                ) AS gross_qty,

                SUM(
                    CASE
                        WHEN COALESCE(si.is_return, 0) = 1
                        THEN ABS(COALESCE(sii.stock_qty, 0))
                        ELSE 0
                    END
                ) AS return_qty,

                SUM(
                    CASE
                        WHEN COALESCE(si.is_return, 0) = 0
                        THEN COALESCE(sii.stock_qty, 0)
                        ELSE 0
                    END
                )
                -
                SUM(
                    CASE
                        WHEN COALESCE(si.is_return, 0) = 1
                        THEN ABS(COALESCE(sii.stock_qty, 0))
                        ELSE 0
                    END
                ) AS net_qty

            FROM `tabSales Invoice` si
            STRAIGHT_JOIN `tabSales Invoice Item` sii
                FORCE INDEX (idx_sii_warehouse_parent)
                ON sii.parent = si.name
            INNER JOIN `tabItem` item
                ON item.name = sii.item_code

            WHERE
                si.docstatus = 1
                AND si.posting_date BETWEEN %s AND %s
                AND item.disabled = 0
                AND item.is_stock_item = 1
                AND sii.warehouse = %s

            GROUP BY
                si.posting_date,
                sii.item_code,
                item.stock_uom,
                sii.warehouse

        ) daily

        GROUP BY
            daily.item_code,
            daily.stock_uom,
            daily.warehouse

        ORDER BY
            daily.warehouse,
            daily.item_code
    """

    aggregates = []

    for warehouse_name in selected_warehouses:
        warehouse_rows = frappe.db.sql(
            query,
            (from_date, to_date, warehouse_name),
            as_dict=True,
        )

        aggregates.extend(warehouse_rows)

    return aggregates


# =========================================================
# DEMAND PROFILE BUILDER
# =========================================================

def get_demand_profiles(
    from_date,
    to_date,
    categories=None,
    warehouse=None,
):
    """
    Build demand profiles for:

        SKU x Warehouse

    Supported scopes:

        Network-wide:
            warehouse=None

        Individual:
            warehouse="STOCK GGS - PTGGS"

    Quantities:
        Gross demand = submitted non-return sales.
        Returns = submitted return quantities.
        Net demand = gross demand - returns.

    ADI:
        Calendar days / positive sales days.

    CV²:
        Population variance / mean squared,
        calculated from positive daily gross quantities.

    Missing sales days are treated as zero for
    average daily demand and frequency.

    This remains observed sales, not stockout-adjusted demand.
    """

    # -----------------------------------------------------
    # 1. Validate date range
    # -----------------------------------------------------

    if not from_date or not to_date:
        frappe.throw(
            "Both from_date and to_date are required."
        )

    from_date = getdate(from_date)
    to_date = getdate(to_date)

    if from_date > to_date:
        frappe.throw(
            "from_date cannot be later than to_date."
        )

    calendar_days = (
        to_date - from_date
    ).days + 1

    # -----------------------------------------------------
    # 2. Resolve warehouse scope
    # -----------------------------------------------------

    warehouse_map, selected_warehouses = (
        resolve_profile_warehouses(
            categories=categories,
            warehouse=warehouse,
        )
    )

    if not selected_warehouses:
        return []

    # -----------------------------------------------------
    # 3. Aggregate directly in SQL
    # -----------------------------------------------------

    aggregates = get_profile_aggregates(
        from_date,
        to_date,
        selected_warehouses,
    )

    if not aggregates:
        return []

    # -----------------------------------------------------
    # 4. Build final profiles
    # -----------------------------------------------------

    result = []

    for row in aggregates:

        gross_total = float(
            row.gross_demand_qty or 0
        )

        return_total = float(
            row.return_qty or 0
        )

        net_total = float(
            row.net_demand_qty or 0
        )

        transaction_days = int(
            row.transaction_days or 0
        )

        sales_days = int(
            row.sales_days or 0
        )

        positive_qty_sum = float(
            row.positive_demand_qty_sum or 0
        )

        positive_qty_squared_sum = float(
            row.positive_demand_qty_squared_sum or 0
        )

        zero_sales_days = (
            calendar_days - sales_days
        )

        # -------------------------------------------------
        # Average daily demand
        # -------------------------------------------------

        average_daily_demand = (
            gross_total / calendar_days
        )

        if sales_days > 0:

            average_demand_on_sales_days = (
                positive_qty_sum / sales_days
            )

            adi = (
                calendar_days / sales_days
            )

        else:

            average_demand_on_sales_days = 0.0
            adi = None

        # -------------------------------------------------
        # CV² from positive daily quantities
        # -------------------------------------------------

        if sales_days >= 2:

            mean_positive_demand = (
                positive_qty_sum / sales_days
            )

            mean_positive_demand_squared = (
                positive_qty_squared_sum / sales_days
            )

            variance = max(
                0.0,
                mean_positive_demand_squared
                - mean_positive_demand ** 2,
            )

            nonzero_demand_stddev = math.sqrt(
                variance
            )

            if mean_positive_demand > 0:

                nonzero_demand_cv = (
                    nonzero_demand_stddev
                    / mean_positive_demand
                )

                nonzero_demand_cv_squared = (
                    nonzero_demand_cv ** 2
                )

            else:

                nonzero_demand_cv = None
                nonzero_demand_cv_squared = None

        else:

            nonzero_demand_stddev = None
            nonzero_demand_cv = None
            nonzero_demand_cv_squared = None

        # -------------------------------------------------
        # Demand frequency
        # -------------------------------------------------

        demand_frequency_pct = (
            sales_days / calendar_days
        ) * 100

        # -------------------------------------------------
        # Warehouse metadata
        # -------------------------------------------------

        warehouse_data = warehouse_map[
            row.warehouse
        ]

        # -------------------------------------------------
        # Demand classification
        # -------------------------------------------------

        demand_pattern = classify_demand_pattern(
            adi=adi,
            cv_squared=nonzero_demand_cv_squared,
            sales_days=sales_days,
            return_qty=return_total,
        )

        # -------------------------------------------------
        # Final profile
        # -------------------------------------------------

        result.append({
            "item_code": row.item_code,
            "stock_uom": row.stock_uom,
            "warehouse": row.warehouse,

            "warehouse_category": warehouse_data[
                "category"
            ],

            "from_date": from_date,
            "to_date": to_date,
            "calendar_days": calendar_days,

            "transaction_days": transaction_days,
            "sales_days": sales_days,
            "zero_sales_days": zero_sales_days,

            "gross_demand_qty": gross_total,
            "return_qty": return_total,
            "net_demand_qty": net_total,

            "average_daily_demand": (
                average_daily_demand
            ),

            "average_demand_on_sales_days": (
                average_demand_on_sales_days
            ),

            "nonzero_demand_stddev": (
                nonzero_demand_stddev
            ),

            "nonzero_demand_cv": (
                nonzero_demand_cv
            ),

            "nonzero_demand_cv_squared": (
                nonzero_demand_cv_squared
            ),

            "adi": adi,

            "demand_frequency_pct": (
                demand_frequency_pct
            ),

            "demand_pattern": demand_pattern,

            "is_forecast_candidate": warehouse_data[
                "is_forecast_candidate"
            ],

            "is_supply_source": warehouse_data[
                "is_supply_source"
            ],
        })

    return result


# =========================================================
# DEMAND PROFILE SUMMARY
# =========================================================

def get_demand_profile_summary(profiles):
    """
    Summarize profiles by demand pattern.

    Quantities are intentionally not summed across
    different stock UOMs.
    """

    summary = {
        "total_profiles": len(profiles),
        "unique_skus": 0,
        "unique_warehouses": 0,
        "patterns": {},
    }

    sku_set = set()
    warehouse_set = set()

    for profile in profiles:

        sku_set.add(profile["item_code"])
        warehouse_set.add(profile["warehouse"])

        pattern = profile["demand_pattern"]

        if pattern not in summary["patterns"]:
            summary["patterns"][pattern] = {
                "profile_count": 0,
                "unique_skus": set(),
                "unique_warehouses": set(),
            }

        pattern_data = summary["patterns"][pattern]

        pattern_data["profile_count"] += 1

        pattern_data["unique_skus"].add(
            profile["item_code"]
        )

        pattern_data["unique_warehouses"].add(
            profile["warehouse"]
        )

    summary["unique_skus"] = len(sku_set)
    summary["unique_warehouses"] = len(warehouse_set)

    for pattern_data in summary["patterns"].values():

        pattern_data["unique_skus"] = len(
            pattern_data["unique_skus"]
        )

        pattern_data["unique_warehouses"] = len(
            pattern_data["unique_warehouses"]
        )

    return summary
