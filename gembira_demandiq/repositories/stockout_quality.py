#/home/gembira/frappe-bench/apps/gembira_demandiq/gembira_demandiq/repositories/stockout_quality.py
import frappe
from datetime import timedelta
from frappe.utils import getdate

from gembira_demandiq.repositories.sales_invoice import (
    get_daily_demand,
)

from gembira_demandiq.repositories.stock_availability import (
    prepare_stock_availability_context,
    _get_sparse_pair_day_row,
)

from gembira_demandiq.repositories.demand_profile import (
    resolve_profile_warehouses,
)


# =========================================================
# CONFIGURATION
# =========================================================

AVAILABILITY_STATUSES = (
    "AVAILABLE",
    "STOCKOUT",
    "NEGATIVE_STOCK",
    "UNKNOWN",
)


# =========================================================
# DATE VALIDATION
# =========================================================

def _validate_date_range(from_date, to_date):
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

    return from_date, to_date


# =========================================================
# CALENDAR BUILDER
# =========================================================

def _build_calendar(from_date, to_date):
    calendar = []

    current_date = from_date

    while current_date <= to_date:
        calendar.append(current_date)
        current_date += timedelta(days=1)

    return calendar


# =========================================================
# DAILY DEMAND MAP
# =========================================================

def _build_daily_demand_map(
    from_date,
    to_date,
    selected_warehouses,
    item_codes=None,
):
    """
    Build a daily demand lookup.

    Grain:
        Posting Date x Item Code x Warehouse

    Source:
        Submitted Sales Invoice Item via get_daily_demand().

    Expected source fields:
        demand_date, gross_qty, return_qty, net_qty.

    Demand quantities are expressed in each item's stock UOM.

    Returns:
        demand_map:
            (item_code, warehouse, posting_date) -> demand data

        candidate_pairs:
            Set of (item_code, warehouse)
    """

    selected_warehouse_set = set(
        selected_warehouses
    )

    daily_rows = get_daily_demand(
        from_date=from_date,
        to_date=to_date,
        warehouses=selected_warehouses,
        item_codes=item_codes,
    )

    demand_map = {}
    candidate_pairs = set()

    for row in daily_rows:

        item_code = row.get("item_code")
        warehouse = row.get("warehouse")

        if not item_code or not warehouse:
            continue

        if warehouse not in selected_warehouse_set:
            continue

        posting_date = getdate(
            row.get("demand_date")
        )

        key = (
            item_code,
            warehouse,
            posting_date,
        )

        gross_qty = float(
            row.get("gross_qty") or 0
        )

        return_qty = float(
            row.get("return_qty") or 0
        )

        net_qty = float(
            row.get("net_qty") or 0
        )

        if key not in demand_map:
            demand_map[key] = {
                "gross_demand_qty": 0.0,
                "return_qty": 0.0,
                "net_demand_qty": 0.0,
                "invoice_item_lines": 0,
                "sales_invoice_count": 0,
                "return_invoice_count": 0,
            }

        daily = demand_map[key]

        daily["gross_demand_qty"] += gross_qty
        daily["return_qty"] += return_qty
        daily["net_demand_qty"] += net_qty

        daily["invoice_item_lines"] += int(
            row.get("invoice_item_lines") or 0
        )

        daily["sales_invoice_count"] += int(
            row.get("sales_invoice_count") or 0
        )

        daily["return_invoice_count"] += int(
            row.get("return_invoice_count") or 0
        )

        candidate_pairs.add(
            (item_code, warehouse)
        )

    return demand_map, candidate_pairs


# =========================================================
# SPARSE AVAILABILITY CONTEXT
# =========================================================

def _build_availability_context(
    from_date,
    to_date,
    selected_warehouses,
    item_codes=None,
):
    """Prepare sparse stock availability without materializing calendar rows."""
    return prepare_stock_availability_context(
        from_date=from_date,
        to_date=to_date,
        warehouses=selected_warehouses,
        item_codes=item_codes,
    )

def _normalize_item_codes(item_codes):
    """
    Normalize an optional item-code filter.

    None means all item codes. A string means one item code.
    An explicitly empty collection is rejected.
    """
    if item_codes is None:
        return None

    if isinstance(item_codes, str):
        item_codes = [item_codes]

    normalized = list(dict.fromkeys(item_codes))

    if not normalized:
        frappe.throw("Item code filter cannot be empty.")

    if any(not item_code for item_code in normalized):
        frappe.throw("Item code filter cannot contain empty values.")

    return normalized


# =========================================================
# STOCKOUT QUALITY PROFILE BUILDER
# =========================================================

def _analyze_stockout_quality(
    from_date,
    to_date,
    categories=None,
    warehouse=None,
    item_codes=None,
):
    """
    Build stockout and demand-quality profiles.

    Grain:
        SKU x Warehouse

    Daily availability states:
        AVAILABLE
        STOCKOUT
        NEGATIVE_STOCK
        UNKNOWN

    Important rules:

        1. Demand comes from Sales Invoice Item.

        2. Availability comes from Stock Ledger Entry
           reconstruction in stock_availability V2.

        3. UNKNOWN days are excluded from availability
           and stockout rate denominators.

        4. NEGATIVE_STOCK is counted separately but also
           included in total stockout exposure.

        5. Observed sales during stockout are recorded
           as observed sales only.

        6. No lost-sales quantity is estimated.

        7. Quantities remain separated by SKU and stock UOM.

    Optional item_codes:
        Restricts both demand and availability queries to the supplied
        item code or list of item codes. None keeps the full scope.
    """

    # -----------------------------------------------------
    # 1. Validate date range
    # -----------------------------------------------------

    from_date, to_date = _validate_date_range(
        from_date,
        to_date,
    )

    item_codes = _normalize_item_codes(item_codes)

    calendar = _build_calendar(
        from_date,
        to_date,
    )

    calendar_days = len(calendar)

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
        return {
            "profiles": [],
            "analysis_context": {
                "calendar": calendar,
                "demand_map": {},
                "availability_context": None,
            },
        }

    # -----------------------------------------------------
    # 3. Load daily demand
    # -----------------------------------------------------

    demand_map, demand_pairs = (
        _build_daily_demand_map(
            from_date=from_date,
            to_date=to_date,
            selected_warehouses=selected_warehouses,
            item_codes=item_codes,
        )
    )

    if not demand_pairs:
        return {
            "profiles": [],
            "analysis_context": {
                "calendar": calendar,
                "demand_map": demand_map,
                "availability_context": None,
            },
        }

    # -----------------------------------------------------
    # 4. Load stock availability
    # -----------------------------------------------------

    # Restrict sparse availability candidates to items that have demand.
    # Profiles are still generated exclusively from demand_pairs below.
    demand_item_codes = sorted({pair[0] for pair in demand_pairs})

    availability_context = _build_availability_context(
        from_date=from_date,
        to_date=to_date,
        selected_warehouses=selected_warehouses,
        item_codes=demand_item_codes,
    )

    # -----------------------------------------------------
    # 5. Build SKU-Warehouse profiles
    # -----------------------------------------------------

    result = []

    sorted_pairs = sorted(
        demand_pairs,
        key=lambda pair: (
            pair[1],
            pair[0],
        ),
    )

    for item_code, warehouse in sorted_pairs:

        warehouse_data = warehouse_map.get(
            warehouse
        )

        if not warehouse_data:
            continue

        # -------------------------------------------------
        # Initialize counters
        # -------------------------------------------------

        available_days = 0
        stockout_days = 0
        negative_stock_days = 0
        unknown_days = 0

        sales_days = 0
        return_days = 0

        sales_days_available = 0
        sales_days_stockout = 0
        sales_days_negative_stock = 0
        sales_days_unknown = 0

        gross_demand_qty = 0.0
        return_qty = 0.0
        net_demand_qty = 0.0

        observed_sales_available = 0.0
        observed_sales_stockout = 0.0
        observed_sales_negative_stock = 0.0
        observed_sales_unknown = 0.0

        # -------------------------------------------------
        # Daily analysis
        # -------------------------------------------------

        for posting_date in calendar:

            key = (
                item_code,
                warehouse,
                posting_date,
            )

            demand = demand_map.get(
                key,
                {},
            )

            availability = _get_sparse_pair_day_row(
                context=availability_context,
                pair_key=(item_code, warehouse),
                posting_date=posting_date,
            ) or {}

            status = (
                availability.get("availability_status")
                or "UNKNOWN"
            )

            if status not in AVAILABILITY_STATUSES:
                status = "UNKNOWN"

            daily_gross = float(
                demand.get("gross_demand_qty") or 0
            )

            daily_return = float(
                demand.get("return_qty") or 0
            )

            daily_net = float(
                demand.get("net_demand_qty") or 0
            )

            gross_demand_qty += daily_gross
            return_qty += daily_return
            net_demand_qty += daily_net

            has_sales = daily_gross > 0
            has_return = daily_return > 0

            if has_sales:
                sales_days += 1

            if has_return:
                return_days += 1

            # ---------------------------------------------
            # Availability classification
            # ---------------------------------------------

            if status == "AVAILABLE":

                available_days += 1

                observed_sales_available += daily_gross

                if has_sales:
                    sales_days_available += 1

            elif status == "STOCKOUT":

                stockout_days += 1

                observed_sales_stockout += daily_gross

                if has_sales:
                    sales_days_stockout += 1

            elif status == "NEGATIVE_STOCK":

                negative_stock_days += 1

                observed_sales_negative_stock += daily_gross

                if has_sales:
                    sales_days_negative_stock += 1

            else:

                unknown_days += 1

                observed_sales_unknown += daily_gross

                if has_sales:
                    sales_days_unknown += 1

        # -------------------------------------------------
        # 6. Availability metrics
        # -------------------------------------------------

        known_availability_days = (
            available_days
            + stockout_days
            + negative_stock_days
        )

        stockout_exposure_days = (
            stockout_days
            + negative_stock_days
        )

        if known_availability_days > 0:

            availability_rate = (
                available_days
                / known_availability_days
            ) * 100

            stockout_rate = (
                stockout_exposure_days
                / known_availability_days
            ) * 100

        else:

            availability_rate = None
            stockout_rate = None

        availability_coverage_pct = (
            known_availability_days
            / calendar_days
        ) * 100

        unknown_rate = (
            unknown_days
            / calendar_days
        ) * 100

        # -------------------------------------------------
        # 7. Demand exposure metrics
        # -------------------------------------------------

        if sales_days > 0:

            sales_days_stockout_pct = (
                (
                    sales_days_stockout
                    + sales_days_negative_stock
                )
                / sales_days
            ) * 100

        else:

            sales_days_stockout_pct = None

        # -------------------------------------------------
        # 8. Final profile
        # -------------------------------------------------

        result.append({

            "item_code": item_code,
            "warehouse": warehouse,

            "warehouse_category": (
                warehouse_data["category"]
            ),

            "from_date": from_date,
            "to_date": to_date,
            "calendar_days": calendar_days,

            # Demand metrics
            "gross_demand_qty": gross_demand_qty,
            "return_qty": return_qty,
            "net_demand_qty": net_demand_qty,

            "sales_days": sales_days,
            "return_days": return_days,

            # Availability day counts
            "available_days": available_days,
            "stockout_days": stockout_days,
            "negative_stock_days": negative_stock_days,
            "stockout_exposure_days": stockout_exposure_days,
            "unknown_days": unknown_days,

            "known_availability_days": (
                known_availability_days
            ),

            # Availability rates
            "availability_rate": availability_rate,
            "stockout_rate": stockout_rate,

            "availability_coverage_pct": (
                availability_coverage_pct
            ),

            "unknown_rate": unknown_rate,

            # Sales occurrence by availability state
            "sales_days_available": (
                sales_days_available
            ),

            "sales_days_stockout": (
                sales_days_stockout
            ),

            "sales_days_negative_stock": (
                sales_days_negative_stock
            ),

            "sales_days_unknown": (
                sales_days_unknown
            ),

            "sales_days_stockout_pct": (
                sales_days_stockout_pct
            ),

            # Observed sales by availability state
            "observed_sales_available": (
                observed_sales_available
            ),

            "observed_sales_stockout": (
                observed_sales_stockout
            ),

            "observed_sales_negative_stock": (
                observed_sales_negative_stock
            ),

            "observed_sales_unknown": (
                observed_sales_unknown
            ),

            # Warehouse metadata
            "is_forecast_candidate": (
                warehouse_data["is_forecast_candidate"]
            ),

            "is_supply_source": (
                warehouse_data["is_supply_source"]
            ),
        })

    return {
        "profiles": result,
        "analysis_context": {
            "calendar": calendar,
            "demand_map": demand_map,
            "availability_context": availability_context,
        },
    }


def get_stockout_quality_profiles(
    from_date,
    to_date,
    categories=None,
    warehouse=None,
    item_codes=None,
):
    """Backward-compatible public API returning quality profiles only."""
    analysis = _analyze_stockout_quality(
        from_date=from_date,
        to_date=to_date,
        categories=categories,
        warehouse=warehouse,
        item_codes=item_codes,
    )
    return analysis["profiles"]


# =========================================================
# STOCKOUT QUALITY SUMMARY
# =========================================================

def get_stockout_quality_summary(profiles):
    """
    Summarize stockout quality profiles.

    Important:
        Quantity fields are not summed across different SKUs
        because stock UOMs may differ.

    Aggregate rates use SKU-Warehouse calendar-day
    observations as the denominator.
    """

    summary = {
        "total_profiles": len(profiles),

        "unique_skus": 0,
        "unique_warehouses": 0,

        "total_calendar_days": 0,

        "available_days": 0,
        "stockout_days": 0,
        "negative_stock_days": 0,
        "stockout_exposure_days": 0,
        "unknown_days": 0,

        "known_availability_days": 0,

        "availability_rate": None,
        "stockout_rate": None,
        "availability_coverage_pct": None,

        "availability_by_category": {},
    }

    sku_set = set()
    warehouse_set = set()

    for profile in profiles:

        item_code = profile.get("item_code")
        warehouse = profile.get("warehouse")

        if item_code:
            sku_set.add(item_code)

        if warehouse:
            warehouse_set.add(warehouse)

        summary["total_calendar_days"] += int(
            profile.get("calendar_days") or 0
        )

        summary["available_days"] += int(
            profile.get("available_days") or 0
        )

        summary["stockout_days"] += int(
            profile.get("stockout_days") or 0
        )

        summary["negative_stock_days"] += int(
            profile.get("negative_stock_days") or 0
        )

        summary["stockout_exposure_days"] += int(
            profile.get("stockout_exposure_days") or 0
        )

        summary["unknown_days"] += int(
            profile.get("unknown_days") or 0
        )

        summary["known_availability_days"] += int(
            profile.get("known_availability_days") or 0
        )

        category = (
            profile.get("warehouse_category")
            or "UNCLASSIFIED"
        )

        if category not in summary["availability_by_category"]:

            summary["availability_by_category"][category] = {
                "profiles": 0,
                "available_days": 0,
                "stockout_days": 0,
                "negative_stock_days": 0,
                "unknown_days": 0,
                "known_availability_days": 0,
            }

        category_summary = (
            summary["availability_by_category"][category]
        )

        category_summary["profiles"] += 1

        category_summary["available_days"] += int(
            profile.get("available_days") or 0
        )

        category_summary["stockout_days"] += int(
            profile.get("stockout_days") or 0
        )

        category_summary["negative_stock_days"] += int(
            profile.get("negative_stock_days") or 0
        )

        category_summary["unknown_days"] += int(
            profile.get("unknown_days") or 0
        )

        category_summary["known_availability_days"] += int(
            profile.get("known_availability_days") or 0
        )

    summary["unique_skus"] = len(sku_set)
    summary["unique_warehouses"] = len(warehouse_set)

    known_days = summary["known_availability_days"]

    if known_days > 0:

        summary["availability_rate"] = (
            summary["available_days"]
            / known_days
        ) * 100

        summary["stockout_rate"] = (
            summary["stockout_exposure_days"]
            / known_days
        ) * 100

    if summary["total_calendar_days"] > 0:

        summary["availability_coverage_pct"] = (
            known_days
            / summary["total_calendar_days"]
        ) * 100

    # -----------------------------------------------------
    # Category-level rates
    # -----------------------------------------------------

    for category_summary in (
        summary["availability_by_category"].values()
    ):

        category_known_days = (
            category_summary["known_availability_days"]
        )

        if category_known_days > 0:

            category_summary["availability_rate"] = (
                category_summary["available_days"]
                / category_known_days
            ) * 100

            category_summary["stockout_rate"] = (
                (
                    category_summary["stockout_days"]
                    + category_summary["negative_stock_days"]
                )
                / category_known_days
            ) * 100

        else:

            category_summary["availability_rate"] = None
            category_summary["stockout_rate"] = None

    return summary
