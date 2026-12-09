import frappe
from frappe.utils import getdate

from gembira_demandiq.repositories.demand_profile import (
    get_demand_profiles,
)

from gembira_demandiq.repositories.stockout_quality import (
    _analyze_stockout_quality,
)

from gembira_demandiq.repositories.stockout_financial_impact import (
    calculate_stockout_financial_impact,
    prefetch_wholesale_prices,
)


# =========================================================
# IMPACT ANALYSIS CONFIGURATION
# =========================================================

# Minimum data quality requirements.
MIN_AVAILABILITY_COVERAGE_PCT = 80.0
MIN_DEMAND_SALES_DAYS = 3

# Initial screening thresholds.
# These are configurable business rules, not statistical laws.
STOCKOUT_INVESTIGATION_THRESHOLD = 20.0

IMPACT_LEVEL_THRESHOLDS = {
    "CRITICAL": 70.0,
    "HIGH": 50.0,
    "MEDIUM": 30.0,
}

# Impact score weights.
#
# Stockout exposure:
#     How frequently stock is unavailable.
#
# Demand frequency:
#     How frequently customers actually purchased the SKU.
#
# Sales-stockout overlap:
#     How frequently recorded sales occurred on stockout days.
#
# Important:
#     This score does not estimate lost sales.

IMPACT_WEIGHTS = {
    "stockout_exposure": 0.40,
    "demand_frequency": 0.35,
    "sales_stockout_overlap": 0.25,
}


# =========================================================
# VALIDATION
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
# SAFE VALUE HELPERS
# =========================================================

def _to_float(value, default=0.0):

    if value is None:
        return default

    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value, default=0):

    if value is None:
        return default

    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _clamp_pct(value):

    value = _to_float(value)

    return max(
        0.0,
        min(100.0, value),
    )


def _safe_percentage(numerator, denominator):

    if denominator <= 0:
        return None

    return (
        float(numerator)
        / float(denominator)
    ) * 100.0


# =========================================================
# PROFILE INDEX
# =========================================================

def _build_profile_map(profiles):

    result = {}

    for profile in profiles:

        key = (
            profile["item_code"],
            profile["warehouse"],
        )

        if key in result:
            frappe.throw(
                "Duplicate SKU-Warehouse profile found: "
                "{} / {}".format(
                    key[0],
                    key[1],
                )
            )

        result[key] = profile

    return result


# =========================================================
# DATA CONFIDENCE
# =========================================================

def _classify_data_confidence(
    availability_coverage_pct,
    sales_days,
    demand_pattern,
):
    """
    Evaluate whether the profile has sufficient evidence
    for impact classification.

    Availability coverage must be sufficiently complete.

    Demand history must contain enough positive sales days.

    RETURN_ONLY and NO_POSITIVE_SALES are not treated as
    reliable positive demand evidence.
    """

    if (
        availability_coverage_pct is None
        or availability_coverage_pct
        < MIN_AVAILABILITY_COVERAGE_PCT
    ):
        return "INSUFFICIENT_AVAILABILITY_COVERAGE"

    if sales_days < MIN_DEMAND_SALES_DAYS:
        return "INSUFFICIENT_DEMAND_HISTORY"

    if demand_pattern in (
        "RETURN_ONLY",
        "NO_POSITIVE_SALES",
        "INSUFFICIENT_HISTORY",
    ):
        return "INSUFFICIENT_DEMAND_HISTORY"

    return "SUFFICIENT"


# =========================================================
# IMPACT SCORE
# =========================================================

def _calculate_impact_score(
    stockout_rate,
    demand_frequency_pct,
    sales_days_stockout_pct,
):
    """
    Calculate a transparent screening score from 0 to 100.

    Formula:

        Stockout Exposure       x 40%
        Demand Frequency        x 35%
        Sales-Stockout Overlap  x 25%

    All inputs are percentages.

    The result is a prioritization indicator, not a
    lost-sales estimate or automatic reorder quantity.
    """

    stockout_component = (
        _clamp_pct(stockout_rate)
        * IMPACT_WEIGHTS["stockout_exposure"]
    )

    demand_component = (
        _clamp_pct(demand_frequency_pct)
        * IMPACT_WEIGHTS["demand_frequency"]
    )

    overlap_component = (
        _clamp_pct(sales_days_stockout_pct)
        * IMPACT_WEIGHTS["sales_stockout_overlap"]
    )

    score = (
        stockout_component
        + demand_component
        + overlap_component
    )

    return {
        "impact_score": round(score, 2),

        "stockout_exposure_component": round(
            stockout_component,
            2,
        ),

        "demand_frequency_component": round(
            demand_component,
            2,
        ),

        "sales_stockout_overlap_component": round(
            overlap_component,
            2,
        ),
    }


# =========================================================
# IMPACT LEVEL CLASSIFICATION
# =========================================================

def _classify_impact_level(
    impact_score,
    confidence_status,
    stockout_rate,
):
    """
    Classify impact level.

    Insufficient data is never silently classified as LOW.

    A profile with significant stockout exposure but
    insufficient demand evidence is marked INVESTIGATE.
    """

    if confidence_status != "SUFFICIENT":

        if (
            stockout_rate
            >= STOCKOUT_INVESTIGATION_THRESHOLD
        ):
            return "INVESTIGATE"

        return "INSUFFICIENT_DATA"

    if impact_score >= IMPACT_LEVEL_THRESHOLDS["CRITICAL"]:
        return "CRITICAL"

    if impact_score >= IMPACT_LEVEL_THRESHOLDS["HIGH"]:
        return "HIGH"

    if impact_score >= IMPACT_LEVEL_THRESHOLDS["MEDIUM"]:
        return "MEDIUM"

    return "LOW"


# =========================================================
# STOCKOUT IMPACT PROFILE BUILDER
# =========================================================

def get_stockout_impact_profiles(
    from_date,
    to_date,
    categories=None,
    warehouse=None,
):
    """
    Build stockout impact profiles.

    Grain:
        SKU x Warehouse

    Sources:
        demand_profile.py
        stockout_quality.py

    Analysis dimensions:
        - Demand pattern
        - Demand frequency
        - ADI
        - CV squared
        - Stockout exposure
        - Availability coverage
        - Sales-stockout overlap
        - Impact score
        - Impact level
        - Data confidence

    Important limitations:
        - Operational impact score does not estimate lost sales.
        - ELGP is a separate screening estimate, not actual accounting loss.
        - Does not compare quantities across different
          stock UOMs.
        - Does not generate reorder quantities.

    The score is an initial screening mechanism and
    should be calibrated against business experience.
    """

    # -----------------------------------------------------
    # 1. Validate dates
    # -----------------------------------------------------

    from_date, to_date = _validate_date_range(
        from_date,
        to_date,
    )

    # -----------------------------------------------------
    # 2. Build demand profiles
    # -----------------------------------------------------

    demand_profiles = get_demand_profiles(
        from_date=from_date,
        to_date=to_date,
        categories=categories,
        warehouse=warehouse,
    )

    if not demand_profiles:
        return []

    # -----------------------------------------------------
    # 3. Build stockout quality profiles
    # -----------------------------------------------------

    quality_analysis = _analyze_stockout_quality(
        from_date=from_date,
        to_date=to_date,
        categories=categories,
        warehouse=warehouse,
    )

    quality_profiles = quality_analysis["profiles"]
    analysis_context = quality_analysis["analysis_context"]

    quality_map = _build_profile_map(
        quality_profiles
    )

    # -----------------------------------------------------
    # 4. Build demand lookup
    # -----------------------------------------------------

    demand_map = _build_profile_map(
        demand_profiles
    )

    # -----------------------------------------------------
    # 5. Merge profiles
    # -----------------------------------------------------

    result = []
    financial_price_cache = {}
    financial_hpp_cache = {}
    financial_currency_cache = {}

    # Prefetch area-specific Item Price rows in bounded batches.
    # This replaces repeated Sales Invoice Item aggregation per SKU-period.
    financial_profile_keys = [
        key for key in demand_map
        if key in quality_map
    ]
    prefetch_wholesale_prices(
        profile_keys=financial_profile_keys,
        analysis_context=analysis_context,
        cache=financial_price_cache,
    )

    for key, demand in demand_map.items():

        quality = quality_map.get(key)

        if quality is None:
            availability_found = False
            quality = {}
        else:
            availability_found = True

        # -------------------------------------------------
        # Demand metrics
        # -------------------------------------------------

        gross_demand_qty = _to_float(
            demand.get("gross_demand_qty")
        )

        return_qty = _to_float(
            demand.get("return_qty")
        )

        net_demand_qty = _to_float(
            demand.get("net_demand_qty")
        )

        sales_days = _to_int(
            demand.get("sales_days")
        )

        demand_frequency_pct = _to_float(
            demand.get("demand_frequency_pct")
        )

        average_daily_demand = _to_float(
            demand.get("average_daily_demand")
        )

        adi = demand.get("adi")

        cv_squared = demand.get(
            "nonzero_demand_cv_squared"
        )

        demand_pattern = (
            demand.get("demand_pattern")
            or "UNKNOWN"
        )

        # -------------------------------------------------
        # Availability metrics
        # -------------------------------------------------

        availability_rate = quality.get(
            "availability_rate"
        )

        stockout_rate = quality.get(
            "stockout_rate"
        )

        availability_coverage_pct = quality.get(
            "availability_coverage_pct"
        )

        stockout_days = _to_int(
            quality.get("stockout_days")
        )

        negative_stock_days = _to_int(
            quality.get("negative_stock_days")
        )

        stockout_exposure_days = _to_int(
            quality.get("stockout_exposure_days")
        )

        available_days = _to_int(
            quality.get("available_days")
        )

        unknown_days = _to_int(
            quality.get("unknown_days")
        )

        known_availability_days = _to_int(
            quality.get("known_availability_days")
        )

        sales_days_stockout = _to_int(
            quality.get("sales_days_stockout")
        )

        sales_days_negative_stock = _to_int(
            quality.get("sales_days_negative_stock")
        )

        sales_days_stockout_pct = quality.get(
            "sales_days_stockout_pct"
        )

        # -------------------------------------------------
        # Handle missing availability profile
        # -------------------------------------------------

        if not availability_found:

            availability_rate = None
            stockout_rate = None
            availability_coverage_pct = None

            stockout_days = 0
            negative_stock_days = 0
            stockout_exposure_days = 0

            available_days = 0
            unknown_days = _to_int(
                demand.get("calendar_days")
            )

            known_availability_days = 0

            sales_days_stockout = 0
            sales_days_negative_stock = 0

            sales_days_stockout_pct = None

        # -------------------------------------------------
        # Normalize percentage fields
        # -------------------------------------------------

        if availability_rate is not None:
            availability_rate = _to_float(
                availability_rate
            )

        if stockout_rate is not None:
            stockout_rate = _to_float(
                stockout_rate
            )

        if availability_coverage_pct is not None:
            availability_coverage_pct = _to_float(
                availability_coverage_pct
            )

        if sales_days_stockout_pct is not None:
            sales_days_stockout_pct = _to_float(
                sales_days_stockout_pct
            )

        # -------------------------------------------------
        # Data confidence
        # -------------------------------------------------

        confidence_status = _classify_data_confidence(
            availability_coverage_pct=(
                availability_coverage_pct
            ),
            sales_days=sales_days,
            demand_pattern=demand_pattern,
        )

        # -------------------------------------------------
        # Impact score
        # -------------------------------------------------

        score_data = None
        impact_score = None

        if (
            availability_found
            and confidence_status == "SUFFICIENT"
        ):

            score_data = _calculate_impact_score(
                stockout_rate=stockout_rate,
                demand_frequency_pct=demand_frequency_pct,
                sales_days_stockout_pct=(
                    sales_days_stockout_pct
                ),
            )

            impact_score = score_data["impact_score"]

        # -------------------------------------------------
        # Impact level
        # -------------------------------------------------

        impact_level = _classify_impact_level(
            impact_score=impact_score or 0,
            confidence_status=confidence_status,
            stockout_rate=stockout_rate or 0,
        )

        # -------------------------------------------------
        # Build final profile
        # -------------------------------------------------

        profile = {
            # Identity
            "item_code": demand["item_code"],
            "stock_uom": demand.get("stock_uom"),
            "warehouse": demand["warehouse"],
            "warehouse_category": demand.get(
                "warehouse_category"
            ),

            # Period
            "from_date": from_date,
            "to_date": to_date,
            "calendar_days": demand.get(
                "calendar_days"
            ),

            # Demand metrics
            "gross_demand_qty": gross_demand_qty,
            "return_qty": return_qty,
            "net_demand_qty": net_demand_qty,

            "sales_days": sales_days,
            "demand_frequency_pct": (
                demand_frequency_pct
            ),

            "average_daily_demand": (
                average_daily_demand
            ),

            "adi": adi,
            "nonzero_demand_cv_squared": cv_squared,
            "demand_pattern": demand_pattern,

            # Availability metrics
            "availability_found": availability_found,

            "available_days": available_days,
            "stockout_days": stockout_days,
            "negative_stock_days": negative_stock_days,

            "stockout_exposure_days": (
                stockout_exposure_days
            ),

            "unknown_days": unknown_days,
            "known_availability_days": (
                known_availability_days
            ),

            "availability_rate": availability_rate,
            "stockout_rate": stockout_rate,

            "availability_coverage_pct": (
                availability_coverage_pct
            ),

            # Sales and stockout overlap
            "sales_days_stockout": (
                sales_days_stockout
            ),

            "sales_days_negative_stock": (
                sales_days_negative_stock
            ),

            "sales_days_stockout_pct": (
                sales_days_stockout_pct
            ),

            # Impact classification
            "impact_score": impact_score,
            "impact_level": impact_level,

            "confidence_status": confidence_status,

            # Individual score components
            "stockout_exposure_component": (
                score_data["stockout_exposure_component"]
                if score_data else None
            ),

            "demand_frequency_component": (
                score_data["demand_frequency_component"]
                if score_data else None
            ),

            "sales_stockout_overlap_component": (
                score_data[
                    "sales_stockout_overlap_component"
                ]
                if score_data else None
            ),

            # Warehouse metadata
            "is_forecast_candidate": demand.get(
                "is_forecast_candidate"
            ),

            "is_supply_source": demand.get(
                "is_supply_source"
            ),
        }

        # Financial screening estimate is appended independently.
        # It does not participate in confidence, score, level, or sorting.
        if availability_found:
            financial_data = calculate_stockout_financial_impact(
                item_code=key[0],
                warehouse=key[1],
                analysis_context=analysis_context,
                price_cache=financial_price_cache,
                hpp_cache=financial_hpp_cache,
                currency_cache=financial_currency_cache,
            )
        else:
            financial_data = {
                "estimated_lost_demand_qty": None,
                "estimated_lost_gross_profit": None,
                "financial_estimate_currency": None,
                "financial_estimate_method": "METHOD_B_AVAILABLE_DAY_AVERAGE_WITH_PRECEDING_AVAILABLE_PERIOD_PRICE",
                "financial_estimate_status": "NO_AVAILABILITY_PROFILE",
                "financial_estimate_available_days": 0,
                "financial_estimate_available_gross_sales_qty": None,
                "financial_estimate_avg_available_daily_sales": None,
                "financial_estimate_stockout_periods": [],
            }

        profile.update(financial_data)
        result.append(profile)

    # -----------------------------------------------------
    # 6. Sort by investigation priority
    # -----------------------------------------------------

    impact_order = {
        "CRITICAL": 1,
        "HIGH": 2,
        "MEDIUM": 3,
        "INVESTIGATE": 4,
        "LOW": 5,
        "INSUFFICIENT_DATA": 6,
    }

    result.sort(
        key=lambda row: (
            impact_order.get(
                row["impact_level"],
                99,
            ),
            -(
                row["impact_score"]
                if row["impact_score"] is not None
                else -1
            ),
            -(row["stockout_rate"] or 0),
        )
    )

    return result


# =========================================================
# SUMMARY HELPERS
# =========================================================

def _new_summary_bucket():

    return {
        "profiles": 0,
        "critical": 0,
        "high": 0,
        "medium": 0,
        "investigate": 0,
        "low": 0,
        "insufficient_data": 0,
        "sufficient_data": 0,
    }


def _update_summary_bucket(bucket, profile):

    bucket["profiles"] += 1

    level = profile.get("impact_level")

    if level == "CRITICAL":
        bucket["critical"] += 1

    elif level == "HIGH":
        bucket["high"] += 1

    elif level == "MEDIUM":
        bucket["medium"] += 1

    elif level == "INVESTIGATE":
        bucket["investigate"] += 1

    elif level == "LOW":
        bucket["low"] += 1

    else:
        bucket["insufficient_data"] += 1

    if profile.get("confidence_status") == "SUFFICIENT":
        bucket["sufficient_data"] += 1


# =========================================================
# STOCKOUT IMPACT SUMMARY
# =========================================================

def get_stockout_impact_summary(profiles):
    """
    Summarize stockout impact analysis.

    Quantity fields are deliberately not aggregated across
    SKUs because stock UOMs may differ.
    """

    summary = {
        "total_profiles": len(profiles),

        "unique_skus": 0,
        "unique_warehouses": 0,

        "impact_levels": {
            "CRITICAL": 0,
            "HIGH": 0,
            "MEDIUM": 0,
            "INVESTIGATE": 0,
            "LOW": 0,
            "INSUFFICIENT_DATA": 0,
        },

        "confidence_statuses": {},

        "profiles_with_stockout": 0,

        "total_stockout_exposure_days": 0,
        "total_available_days": 0,
        "total_unknown_days": 0,
        "total_known_availability_days": 0,

        "weighted_availability_rate": None,
        "weighted_stockout_rate": None,

        "average_impact_score": None,

        "by_category": {},
    }

    sku_set = set()
    warehouse_set = set()

    total_score = 0.0
    scored_profiles = 0

    for profile in profiles:

        item_code = profile.get("item_code")
        warehouse = profile.get("warehouse")

        if item_code:
            sku_set.add(item_code)

        if warehouse:
            warehouse_set.add(warehouse)

        # -------------------------------------------------
        # Impact level
        # -------------------------------------------------

        level = (
            profile.get("impact_level")
            or "INSUFFICIENT_DATA"
        )

        summary["impact_levels"][level] = (
            summary["impact_levels"].get(level, 0) + 1
        )

        # -------------------------------------------------
        # Confidence status
        # -------------------------------------------------

        confidence = (
            profile.get("confidence_status")
            or "UNKNOWN"
        )

        summary["confidence_statuses"][confidence] = (
            summary["confidence_statuses"].get(
                confidence,
                0,
            ) + 1
        )

        # -------------------------------------------------
        # Stockout exposure
        # -------------------------------------------------

        stockout_days = _to_int(
            profile.get("stockout_exposure_days")
        )

        available_days = _to_int(
            profile.get("available_days")
        )

        unknown_days = _to_int(
            profile.get("unknown_days")
        )

        known_days = _to_int(
            profile.get("known_availability_days")
        )

        summary["total_stockout_exposure_days"] += (
            stockout_days
        )

        summary["total_available_days"] += (
            available_days
        )

        summary["total_unknown_days"] += (
            unknown_days
        )

        summary["total_known_availability_days"] += (
            known_days
        )

        if stockout_days > 0:
            summary["profiles_with_stockout"] += 1

        # -------------------------------------------------
        # Impact score
        # -------------------------------------------------

        score = profile.get("impact_score")

        if score is not None:

            total_score += _to_float(score)
            scored_profiles += 1

        # -------------------------------------------------
        # Category summary
        # -------------------------------------------------

        category = (
            profile.get("warehouse_category")
            or "UNCLASSIFIED"
        )

        if category not in summary["by_category"]:

            summary["by_category"][category] = (
                _new_summary_bucket()
            )

        _update_summary_bucket(
            summary["by_category"][category],
            profile,
        )

    # -----------------------------------------------------
    # Final calculations
    # -----------------------------------------------------

    summary["unique_skus"] = len(sku_set)
    summary["unique_warehouses"] = len(warehouse_set)

    summary["weighted_availability_rate"] = (
        _safe_percentage(
            summary["total_available_days"],
            summary["total_known_availability_days"],
        )
    )

    summary["weighted_stockout_rate"] = (
        _safe_percentage(
            summary["total_stockout_exposure_days"],
            summary["total_known_availability_days"],
        )
    )

    if scored_profiles > 0:

        summary["average_impact_score"] = round(
            total_score / scored_profiles,
            2,
        )

    return summary
