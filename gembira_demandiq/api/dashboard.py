
import frappe

from frappe.utils import add_days, getdate, today

from gembira_demandiq.repositories.demand_profile import (
    get_demand_profiles,
    get_demand_profile_summary,
)

from gembira_demandiq.repositories.warehouse import (
    get_warehouse_map,
)


DEMAND_PATTERNS = (
    "SMOOTH",
    "ERRATIC",
    "INTERMITTENT",
    "LUMPY",
    "INSUFFICIENT_HISTORY",
    "RETURN_ONLY",
    "NO_POSITIVE_SALES",
)


# =====================================================
# ACCESS VALIDATION
# =====================================================

def _validate_access():
    if not frappe.has_permission("Sales Invoice", "read"):
        frappe.throw(
            "You do not have permission to access DemandIQ data.",
            frappe.PermissionError,
        )


# =====================================================
# DATE NORMALIZATION
# =====================================================

def _normalize_dates(from_date=None, to_date=None):
    if not to_date:
        to_date = today()

    if not from_date:
        from_date = add_days(getdate(to_date), -89)

    from_date = getdate(from_date)
    to_date = getdate(to_date)

    if from_date > to_date:
        frappe.throw("From Date cannot be later than To Date.")

    return from_date, to_date


# =====================================================
# FILTER NORMALIZATION
# =====================================================

def _normalize_text_filter(value, field_label):
    value = (value or "").strip()

    if len(value) > 140:
        frappe.throw(
            "{0} filter cannot exceed 140 characters.".format(
                field_label
            )
        )

    return value


def _normalize_pattern_filter(value):
    value = (value or "").strip().upper()

    if value and value not in DEMAND_PATTERNS:
        frappe.throw("Invalid Demand Pattern filter.")

    return value


# =====================================================
# RETAIL WAREHOUSE OPTIONS
# =====================================================

def _get_retail_warehouses():
    warehouse_map = get_warehouse_map(
        include_disabled=False
    )

    warehouses = []

    for warehouse_name, data in warehouse_map.items():
        if data.get("category") != "RETAIL":
            continue

        warehouses.append({
            "value": warehouse_name,
            "label": data.get("warehouse_name") or warehouse_name,
        })

    warehouses.sort(
        key=lambda row: row["label"].lower()
    )

    return warehouses


# =====================================================
# DEMAND PATTERN SUMMARY
# =====================================================

def _build_pattern_summary(summary):
    source_patterns = summary.get("patterns") or {}

    result = []

    for pattern in DEMAND_PATTERNS:
        pattern_data = source_patterns.get(pattern) or {}

        result.append({
            "pattern": pattern,
            "profile_count": int(
                pattern_data.get("profile_count") or 0
            ),
            "unique_skus": int(
                pattern_data.get("unique_skus") or 0
            ),
            "unique_warehouses": int(
                pattern_data.get("unique_warehouses") or 0
            ),
        })

    return result


# =====================================================
# ITEM NAME LOOKUP
# =====================================================

def _get_item_names(profiles):
    """
    Retrieve Item Names for supplied profiles.
    Uses one query for all distinct Item Codes.
    """

    item_codes = list({
        profile.get("item_code")
        for profile in profiles
        if profile.get("item_code")
    })

    if not item_codes:
        return {}

    items = frappe.get_all(
        "Item",
        filters={
            "name": ["in", item_codes]
        },
        fields=[
            "name",
            "item_name",
        ],
    )

    return {
        item.name: item.item_name
        for item in items
    }


# =====================================================
# PROFILE FILTERING
# =====================================================

def _filter_profiles(
    profiles,
    item_code="",
    item_name="",
    warehouse_filter="",
    demand_pattern="",
):
    """
    Apply dashboard filters BEFORE summary and pagination.

    Item Code, Item Name and Warehouse:
        Case-insensitive partial matching.

    Demand Pattern:
        Exact matching.
    """

    item_code = item_code.casefold()
    item_name = item_name.casefold()
    warehouse_filter = warehouse_filter.casefold()
    demand_pattern = demand_pattern.upper()

    # Only retrieve all Item Names when that filter is used.
    item_names = (
        _get_item_names(profiles)
        if item_name
        else {}
    )

    filtered = []

    for profile in profiles:
        code = str(profile.get("item_code") or "")
        warehouse = str(profile.get("warehouse") or "")
        pattern = str(
            profile.get("demand_pattern") or ""
        ).upper()

        if item_code and item_code not in code.casefold():
            continue

        if warehouse_filter and warehouse_filter not in warehouse.casefold():
            continue

        if demand_pattern and pattern != demand_pattern:
            continue

        if item_name:
            name = str(
                item_names.get(code, "") or ""
            )

            if item_name not in name.casefold():
                continue

        filtered.append(profile)

    return filtered


# =====================================================
# PROFILE SERIALIZATION
# =====================================================

def _serialize_profile(profile, item_names=None):
    item_names = item_names or {}

    item_code = profile.get("item_code")

    return {
        "item_code": item_code,
        "item_name": item_names.get(item_code, ""),
        "stock_uom": profile.get("stock_uom"),
        "warehouse": profile.get("warehouse"),
        "warehouse_category": profile.get("warehouse_category"),
        "gross_demand_qty": profile.get("gross_demand_qty"),
        "return_qty": profile.get("return_qty"),
        "net_demand_qty": profile.get("net_demand_qty"),
        "average_daily_demand": profile.get("average_daily_demand"),
        "average_demand_on_sales_days": profile.get(
            "average_demand_on_sales_days"
        ),
        "adi": profile.get("adi"),
        "nonzero_demand_cv_squared": profile.get(
            "nonzero_demand_cv_squared"
        ),
        "demand_frequency_pct": profile.get(
            "demand_frequency_pct"
        ),
        "sales_days": profile.get("sales_days"),
        "calendar_days": profile.get("calendar_days"),
        "demand_pattern": profile.get("demand_pattern"),
        "is_forecast_candidate": profile.get(
            "is_forecast_candidate"
        ),
    }


# =====================================================
# DASHBOARD DATA API
# =====================================================

@frappe.whitelist()
def get_dashboard_data(
    from_date=None,
    to_date=None,
    warehouse=None,
    page=1,
    page_length=50,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    demand_pattern=None,
):
    """
    DemandIQ Dashboard data endpoint.

    Grain:
        SKU x Warehouse.

    Filters:
        Item Code, Item Name, Warehouse, Demand Pattern.

    Filtering occurs before summary and pagination.
    """

    _validate_access()

    from_date, to_date = _normalize_dates(
        from_date,
        to_date,
    )

    # -------------------------------------------------
    # PAGINATION VALIDATION
    # -------------------------------------------------

    try:
        page = max(int(page), 1)
        page_length = int(page_length)
    except (TypeError, ValueError):
        frappe.throw("Invalid pagination parameters.")

    if page_length < 1:
        page_length = 50

    if page_length > 100:
        page_length = 100

    # -------------------------------------------------
    # NORMALIZE TABLE FILTERS
    # -------------------------------------------------

    item_code = _normalize_text_filter(
        item_code,
        "Item Code",
    )

    item_name = _normalize_text_filter(
        item_name,
        "Item Name",
    )

    warehouse_filter = _normalize_text_filter(
        warehouse_filter,
        "Warehouse",
    )

    demand_pattern = _normalize_pattern_filter(
        demand_pattern,
    )

    # -------------------------------------------------
    # GET DEMAND PROFILES
    # -------------------------------------------------

    profiles = get_demand_profiles(
        from_date=from_date,
        to_date=to_date,
        categories=("RETAIL",),
        warehouse=warehouse or None,
    )

    # -------------------------------------------------
    # APPLY TABLE FILTERS
    # -------------------------------------------------

    filtered_profiles = _filter_profiles(
        profiles,
        item_code=item_code,
        item_name=item_name,
        warehouse_filter=warehouse_filter,
        demand_pattern=demand_pattern,
    )

    # Summary describes filtered profiles only.
    summary = get_demand_profile_summary(
        filtered_profiles
    )

    # -------------------------------------------------
    # PAGINATION
    # -------------------------------------------------

    total_rows = len(filtered_profiles)

    total_pages = (
        (total_rows + page_length - 1) // page_length
    )

    if total_pages:
        page = min(page, total_pages)
    else:
        page = 1

    start = (page - 1) * page_length
    end = start + page_length

    paginated_profiles = filtered_profiles[start:end]

    # -------------------------------------------------
    # ITEM NAME LOOKUP FOR CURRENT PAGE
    # -------------------------------------------------

    item_names = _get_item_names(
        paginated_profiles
    )

    # -------------------------------------------------
    # SERIALIZE PROFILES
    # -------------------------------------------------

    serialized_profiles = [
        _serialize_profile(profile, item_names)
        for profile in paginated_profiles
    ]

    # -------------------------------------------------
    # RESPONSE
    # -------------------------------------------------

    return {
        "filters": {
            "from_date": str(from_date),
            "to_date": str(to_date),
            "warehouse": warehouse or "",
            "item_code": item_code,
            "item_name": item_name,
            "warehouse_filter": warehouse_filter,
            "demand_pattern": demand_pattern,
        },

        "kpi": {
            "total_profiles": summary.get("total_profiles", 0),
            "unique_skus": summary.get("unique_skus", 0),
            "unique_warehouses": summary.get(
                "unique_warehouses", 0
            ),
            "calendar_days": (to_date - from_date).days + 1,
        },

        "patterns": _build_pattern_summary(summary),

        "warehouses": _get_retail_warehouses(),

        "table": {
            "rows": serialized_profiles,
            "page": page,
            "page_length": page_length,
            "total_rows": total_rows,
            "total_pages": total_pages,
        },
    }


# =====================================================
# FILTER OPTIONS API
# =====================================================

@frappe.whitelist()
def get_filter_options():
    _validate_access()

    return {
        "warehouses": _get_retail_warehouses(),
    }


# =====================================================
# DASHBOARD METHODOLOGY CONFIGURATION
# =====================================================

@frappe.whitelist()
def get_methodology_config():
    """
    Return the actual calculation configuration used by DemandIQ.

    Configuration values are imported directly from repository
    constants to prevent dashboard documentation from drifting
    away from the calculation engine.

    This endpoint is read-only.
    """

    _validate_access()

    from gembira_demandiq.repositories.demand_profile import (
        ADI_THRESHOLD,
        CV_SQUARED_THRESHOLD,
        MIN_DEMAND_OCCURRENCES,
    )

    from gembira_demandiq.repositories.stock_availability import (
        BALANCE_TOLERANCE,
    )

    from gembira_demandiq.repositories.stockout_impact import (
        MIN_AVAILABILITY_COVERAGE_PCT,
        MIN_DEMAND_SALES_DAYS,
        STOCKOUT_INVESTIGATION_THRESHOLD,
        IMPACT_LEVEL_THRESHOLDS,
        IMPACT_WEIGHTS,
    )

    return {
        "demand_profile": {
            "title": "Demand Classification",
            "description": (
                "Demand patterns are classified using "
                "Average Demand Interval (ADI) and "
                "Squared Coefficient of Variation (CV²)."
            ),
            "parameters": [
                {
                    "key": "adi_threshold",
                    "label": "ADI Threshold",
                    "value": ADI_THRESHOLD,
                    "unit": "ratio",
                    "description": (
                        "Boundary used to distinguish relatively "
                        "frequent demand from intermittent demand. "
                        "ADI values greater than or equal to this "
                        "threshold are considered intermittent."
                    ),
                },
                {
                    "key": "cv_squared_threshold",
                    "label": "CV² Threshold",
                    "value": CV_SQUARED_THRESHOLD,
                    "unit": "ratio",
                    "description": (
                        "Boundary used to distinguish relatively "
                        "stable demand quantities from highly "
                        "variable demand quantities. CV² values "
                        "greater than or equal to this threshold "
                        "are considered variable."
                    ),
                },
                {
                    "key": "min_demand_occurrences",
                    "label": "Minimum Demand Occurrences",
                    "value": MIN_DEMAND_OCCURRENCES,
                    "unit": "sales days",
                    "description": (
                        "Minimum number of days with positive "
                        "sales required before a demand pattern "
                        "can be classified."
                    ),
                },
            ],
            "formulas": [
                {
                    "label": "ADI",
                    "formula": (
                        "Calendar Days / Positive Sales Days"
                    ),
                    "description": (
                        "Average interval between days with "
                        "positive sales."
                    ),
                },
                {
                    "label": "CV²",
                    "formula": (
                        "Population Variance / Mean Positive "
                        "Daily Demand²"
                    ),
                    "description": (
                        "Measures variation in positive daily "
                        "demand quantities. Zero-sales days are "
                        "not included in this CV² calculation."
                    ),
                },
                {
                    "label": "Demand Frequency",
                    "formula": (
                        "Positive Sales Days / Calendar Days × 100%"
                    ),
                    "description": (
                        "Percentage of calendar days with "
                        "positive sales."
                    ),
                },
            ],
            "classification": [
                {
                    "pattern": "SMOOTH",
                    "condition": (
                        "ADI < threshold and CV² < threshold"
                    ),
                    "description": (
                        "Demand occurs relatively frequently "
                        "with relatively stable quantities."
                    ),
                },
                {
                    "pattern": "ERRATIC",
                    "condition": (
                        "ADI < threshold and CV² >= threshold"
                    ),
                    "description": (
                        "Demand occurs relatively frequently "
                        "but quantities vary significantly."
                    ),
                },
                {
                    "pattern": "INTERMITTENT",
                    "condition": (
                        "ADI >= threshold and CV² < threshold"
                    ),
                    "description": (
                        "Demand occurs infrequently with "
                        "relatively stable positive quantities."
                    ),
                },
                {
                    "pattern": "LUMPY",
                    "condition": (
                        "ADI >= threshold and CV² >= threshold"
                    ),
                    "description": (
                        "Demand occurs infrequently and "
                        "positive quantities vary significantly."
                    ),
                },
            ],
            "limitations": [
                (
                    "Profiles with fewer than the minimum "
                    "positive sales days are classified as "
                    "INSUFFICIENT_HISTORY."
                ),
                (
                    "RETURN_ONLY and NO_POSITIVE_SALES are "
                    "special statuses, not demand patterns."
                ),
                (
                    "Demand is based on observed submitted "
                    "Sales Invoice transactions. It is not "
                    "adjusted for stockout-related lost demand."
                ),
            ],
        },

        "stock_availability": {
            "title": "Stock Availability Methodology",
            "description": (
                "Daily availability is reconstructed from "
                "Stock Ledger Entry balances."
            ),
            "parameters": [
                {
                    "key": "balance_tolerance",
                    "label": "Balance Tolerance",
                    "value": BALANCE_TOLERANCE,
                    "unit": "stock quantity",
                    "description": (
                        "Small numerical tolerance used when "
                        "classifying zero and negative stock "
                        "balances."
                    ),
                },
            ],
            "statuses": [
                {
                    "status": "AVAILABLE",
                    "description": (
                        "Minimum observed daily balance is "
                        "greater than the balance tolerance."
                    ),
                },
                {
                    "status": "STOCKOUT",
                    "description": (
                        "Minimum observed daily balance is "
                        "within the zero-balance tolerance."
                    ),
                },
                {
                    "status": "NEGATIVE_STOCK",
                    "description": (
                        "Minimum observed daily balance is "
                        "below the negative balance tolerance."
                    ),
                },
                {
                    "status": "UNKNOWN",
                    "description": (
                        "Opening or minimum balance cannot "
                        "be established reliably from the "
                        "available ledger evidence."
                    ),
                },
            ],
            "limitations": [
                (
                    "Candidate pairs include SKU-Warehouse "
                    "combinations with submitted Sales Invoice "
                    "demand or active Stock Ledger Entry "
                    "movement during the selected period."
                ),
                (
                    "A first Stock Reconciliation entry does "
                    "not independently establish its opening "
                    "balance."
                ),
                (
                    "UNKNOWN is not treated as AVAILABLE or "
                    "STOCKOUT."
                ),
            ],
        },

        "stockout_quality": {
            "title": "Stockout Quality Methodology",
            "description": (
                "Availability and stockout rates are calculated "
                "from known SKU-Warehouse daily observations."
            ),
            "formulas": [
                {
                    "label": "Availability Rate",
                    "formula": (
                        "Available Days / Known Availability "
                        "Days × 100%"
                    ),
                },
                {
                    "label": "Stockout Rate",
                    "formula": (
                        "Stockout Exposure Days / Known "
                        "Availability Days × 100%"
                    ),
                },
                {
                    "label": "Availability Coverage",
                    "formula": (
                        "Known Availability Days / Calendar "
                        "Days × 100%"
                    ),
                },
                {
                    "label": "Unknown Rate",
                    "formula": (
                        "Unknown Days / Calendar Days × 100%"
                    ),
                },
            ],
            "limitations": [
                (
                    "UNKNOWN days are excluded from availability "
                    "and stockout rate denominators."
                ),
                (
                    "NEGATIVE_STOCK is counted separately and "
                    "also included in stockout exposure."
                ),
                (
                    "Observed sales during stockout are recorded "
                    "as observed sales only. Lost sales are not "
                    "estimated."
                ),
                (
                    "Quality profiles include demand-relevant "
                    "SKU-Warehouse combinations only."
                ),
                (
                    "Quantities are not aggregated across SKUs "
                    "with different stock UOMs."
                ),
            ],
        },

        "stockout_impact": {
            "title": "Stockout Impact Analysis",
            "description": (
                "A weighted screening score used to prioritize "
                "SKU-Warehouse profiles for investigation."
            ),
            "parameters": [
                {
                    "key": "min_availability_coverage_pct",
                    "label": "Minimum Availability Coverage",
                    "value": MIN_AVAILABILITY_COVERAGE_PCT,
                    "unit": "%",
                    "description": (
                        "Minimum known availability coverage "
                        "required for sufficient data confidence."
                    ),
                },
                {
                    "key": "min_demand_sales_days",
                    "label": "Minimum Demand Sales Days",
                    "value": MIN_DEMAND_SALES_DAYS,
                    "unit": "sales days",
                    "description": (
                        "Minimum number of positive sales days "
                        "required for sufficient demand history."
                    ),
                },
                {
                    "key": "stockout_investigation_threshold",
                    "label": "Stockout Investigation Threshold",
                    "value": STOCKOUT_INVESTIGATION_THRESHOLD,
                    "unit": "%",
                    "description": (
                        "Stockout rate at or above this threshold "
                        "causes profiles with insufficient data "
                        "confidence to be marked INVESTIGATE."
                    ),
                },
            ],
            "impact_levels": [
                {
                    "level": "CRITICAL",
                    "minimum_score": (
                        IMPACT_LEVEL_THRESHOLDS["CRITICAL"]
                    ),
                    "description": (
                        "Highest impact-priority classification."
                    ),
                },
                {
                    "level": "HIGH",
                    "minimum_score": (
                        IMPACT_LEVEL_THRESHOLDS["HIGH"]
                    ),
                    "description": (
                        "High impact-priority classification."
                    ),
                },
                {
                    "level": "MEDIUM",
                    "minimum_score": (
                        IMPACT_LEVEL_THRESHOLDS["MEDIUM"]
                    ),
                    "description": (
                        "Medium impact-priority classification."
                    ),
                },
                {
                    "level": "LOW",
                    "minimum_score": (
                        IMPACT_LEVEL_THRESHOLDS["MEDIUM"]
                    ),
                    "description": (
                        "Score below the MEDIUM threshold."
                    ),
                },
            ],
            "weights": [
                {
                    "key": "stockout_exposure",
                    "label": "Stockout Exposure",
                    "value": IMPACT_WEIGHTS["stockout_exposure"],
                    "percentage": (
                        IMPACT_WEIGHTS["stockout_exposure"] * 100
                    ),
                    "description": (
                        "Contribution from stockout exposure rate."
                    ),
                },
                {
                    "key": "demand_frequency",
                    "label": "Demand Frequency",
                    "value": IMPACT_WEIGHTS["demand_frequency"],
                    "percentage": (
                        IMPACT_WEIGHTS["demand_frequency"] * 100
                    ),
                    "description": (
                        "Contribution from positive sales-day "
                        "frequency."
                    ),
                },
                {
                    "key": "sales_stockout_overlap",
                    "label": "Sales-Stockout Overlap",
                    "value": IMPACT_WEIGHTS[
                        "sales_stockout_overlap"
                    ],
                    "percentage": (
                        IMPACT_WEIGHTS[
                            "sales_stockout_overlap"
                        ] * 100
                    ),
                    "description": (
                        "Contribution from the percentage of "
                        "positive sales days that overlap with "
                        "stockout or negative-stock conditions."
                    ),
                },
            ],
            "formula": (
                "(Stockout Rate × Stockout Exposure Weight) + "
                "(Demand Frequency × Demand Frequency Weight) + "
                "(Sales-Stockout Overlap × Overlap Weight)"
            ),
            "limitations": [
                (
                    "Impact Score is a prioritization indicator, "
                    "not a lost-sales estimate."
                ),
                (
                    "Impact Score is not an automatic reorder "
                    "quantity or replenishment recommendation."
                ),
                (
                    "Profiles without sufficient data confidence "
                    "are not classified using the normal impact "
                    "score thresholds."
                ),
                (
                    "A profile with insufficient confidence and "
                    "stockout rate at or above the investigation "
                    "threshold is classified as INVESTIGATE."
                ),
                (
                    "A profile with insufficient confidence and "
                    "stockout rate below the investigation "
                    "threshold is classified as INSUFFICIENT_DATA."
                ),
            ],
        },

        "scope": {
            "warehouse_categories": ["RETAIL"],
            "demand_source": "Submitted Sales Invoice",
            "availability_source": "Active Stock Ledger Entry",
            "grain": "SKU x Warehouse",
        },
    }