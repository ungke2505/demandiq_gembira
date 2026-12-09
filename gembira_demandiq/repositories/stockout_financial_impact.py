"""Financial screening estimate for stockout-related lost gross profit.

Wholesale price is sourced from the area-specific ERPNext Item Price list.
This module deliberately does not alter operational stockout classification.
The output is an estimate, not an accounting loss or a posted transaction.
"""

import re

import frappe
from frappe.utils import getdate

from gembira_demandiq.repositories.stock_availability import (
    _get_sparse_pair_day_row,
)


FINANCIAL_ESTIMATE_METHOD = (
    "METHOD_B_AVAILABLE_DAY_AVERAGE_WITH_AREA_WHOLESALE_PRICE"
)

# Warehouse codes are matched as complete tokens in the warehouse name.
# Example: "STOCK GHI - PTGGS" -> GHI -> GROSIR GORONTALO.
WAREHOUSE_PRICE_LIST_MAP = {
    "GGS": "GROSIR GORONTALO",
    "GRA": "GROSIR GORONTALO",
    "GHL": "GROSIR GORONTALO",
    "GHI": "GROSIR GORONTALO",
    "GHDS": "GROSIR GORONTALO",
    "GHTM": "GROSIR GORONTALO",
    "GHW": "GROSIR GORONTALO",
    "GHTI": "GROSIR TILAMUTA",
    "GHM": "GROSIR MARISA",
    "GHKR": "GROSIR MANADO",
    "GHPD": "GROSIR MANADO",
    "GHTU": "GROSIR MANADO",
    "GHSR": "GROSIR MANADO",
    "GHGI": "GROSIR BITUNG",
    "GHAN": "GROSIR MAKASSAR",
    "GHPE": "GROSIR MAKASSAR",
}

PRICE_BATCH_SIZE = 200


HPP_SQL = """
    SELECT
        sle.valuation_rate,
        sle.posting_date,
        sle.posting_time,
        sle.creation,
        sle.name
    FROM `tabStock Ledger Entry` sle
    INNER JOIN `tabItem` item
        ON item.name = sle.item_code
    WHERE sle.item_code = %s
      AND sle.warehouse = %s
      AND sle.posting_date < %s
      AND sle.docstatus = 1
      AND sle.is_cancelled = 0
      AND sle.valuation_rate > 0
      AND item.disabled = 0
      AND item.is_stock_item = 1
    ORDER BY
        sle.posting_date DESC,
        sle.posting_time DESC,
        sle.creation DESC,
        sle.name DESC
    LIMIT 1
"""


def get_price_list_for_warehouse(warehouse):
    """Resolve an ERPNext warehouse name to its configured area price list."""
    if not warehouse:
        return None

    # Match complete code tokens, not arbitrary substrings.
    tokens = set(re.findall(r"[A-Z0-9]+", str(warehouse).upper()))
    for code, price_list in WAREHOUSE_PRICE_LIST_MAP.items():
        if code in tokens:
            return price_list

    return None


def _get_daily_state(analysis_context, pair_key, posting_date):
    availability_context = analysis_context.get("availability_context")
    if not availability_context:
        return "UNKNOWN"

    row = _get_sparse_pair_day_row(
        context=availability_context,
        pair_key=pair_key,
        posting_date=posting_date,
    ) or {}

    status = row.get("availability_status") or "UNKNOWN"
    if status not in ("AVAILABLE", "STOCKOUT", "NEGATIVE_STOCK", "UNKNOWN"):
        return "UNKNOWN"
    return status


def _build_daily_states(analysis_context, pair_key):
    calendar = analysis_context.get("calendar") or []
    demand_map = analysis_context.get("demand_map") or {}

    states = []
    available_gross_sales = 0.0
    available_days = 0

    for posting_date in calendar:
        status = _get_daily_state(
            analysis_context,
            pair_key,
            posting_date,
        )
        demand = demand_map.get(
            (pair_key[0], pair_key[1], posting_date),
            {},
        )
        gross_qty = float(demand.get("gross_demand_qty") or 0)

        states.append({
            "date": posting_date,
            "status": status,
            "gross_sales_qty": gross_qty,
        })

        # Method B denominator deliberately includes AVAILABLE days only.
        if status == "AVAILABLE":
            available_days += 1
            available_gross_sales += gross_qty

    average_available_daily_sales = (
        available_gross_sales / available_days
        if available_days > 0
        else None
    )

    return (
        states,
        available_days,
        available_gross_sales,
        average_available_daily_sales,
    )


def _build_stockout_periods(states, average_available_daily_sales):
    periods = []
    current = None

    for index, day in enumerate(states):
        if day["status"] == "STOCKOUT":
            if current is None:
                current = {
                    "start_index": index,
                    "end_index": index,
                    "start_date": day["date"],
                    "end_date": day["date"],
                    "days": 1,
                    "actual_gross_sales_qty": day["gross_sales_qty"],
                }
            else:
                current["end_index"] = index
                current["end_date"] = day["date"]
                current["days"] += 1
                current["actual_gross_sales_qty"] += day["gross_sales_qty"]
        elif current is not None:
            periods.append(current)
            current = None

    if current is not None:
        periods.append(current)

    for period in periods:
        period_days = period["days"]
        period["estimated_total_demand_qty"] = (
            average_available_daily_sales * period_days
            if average_available_daily_sales is not None
            else None
        )
        period["estimated_lost_demand_qty"] = (
            max(
                0.0,
                period["estimated_total_demand_qty"]
                - period["actual_gross_sales_qty"],
            )
            if period["estimated_total_demand_qty"] is not None
            else None
        )

        # Retain the preceding AVAILABLE run as demand-context metadata.
        # It is no longer used as the selling-price source.
        reference_end_index = period["start_index"] - 1
        reference_start_index = reference_end_index
        if (
            reference_end_index >= 0
            and states[reference_end_index]["status"] == "AVAILABLE"
        ):
            while (
                reference_start_index > 0
                and states[reference_start_index - 1]["status"] == "AVAILABLE"
            ):
                reference_start_index -= 1
            period["price_reference_from_date"] = states[reference_start_index]["date"]
            period["price_reference_to_date"] = states[reference_end_index]["date"]
        else:
            period["price_reference_from_date"] = None
            period["price_reference_to_date"] = None

    return periods


def _price_request_key(item_code, price_list, effective_date):
    return (item_code, price_list, str(getdate(effective_date)))


def _build_price_batch_query(request_count):
    selects = []
    for index in range(request_count):
        if index == 0:
            selects.append(
                "SELECT %s AS request_id, %s AS item_code, "
                "%s AS price_list, %s AS effective_date"
            )
        else:
            selects.append(
                "UNION ALL SELECT %s, %s, %s, %s"
            )

    request_sql = "\n".join(selects)
    return """
        SELECT
            ranked.request_id,
            ranked.item_code,
            ranked.price_list,
            ranked.effective_date,
            ranked.price_list_rate,
            ranked.price_currency,
            ranked.price_uom,
            ranked.stock_uom,
            ranked.conversion_factor,
            ranked.valid_from,
            ranked.valid_upto
        FROM (
            SELECT
                req.request_id,
                req.item_code,
                req.price_list,
                req.effective_date,
                ip.price_list_rate,
                ip.currency AS price_currency,
                ip.uom AS price_uom,
                item.stock_uom,
                CASE
                    WHEN COALESCE(ip.uom, '') = ''
                      OR ip.uom = item.stock_uom
                    THEN 1
                    ELSE ucd.conversion_factor
                END AS conversion_factor,
                ip.valid_from,
                ip.valid_upto,
                ROW_NUMBER() OVER (
                    PARTITION BY req.request_id
                    ORDER BY
                        COALESCE(ip.valid_from, '1900-01-01') DESC,
                        ip.modified DESC,
                        ip.name DESC
                ) AS row_num
            FROM (
                {request_sql}
            ) req
            INNER JOIN `tabItem` item
                ON item.name = req.item_code
               AND item.disabled = 0
               AND item.is_stock_item = 1
            LEFT JOIN `tabItem Price` ip
                ON ip.item_code = req.item_code
               AND ip.price_list = req.price_list
               AND ip.selling = 1
               AND COALESCE(ip.customer, '') = ''
               AND (
                    ip.valid_from IS NULL
                    OR ip.valid_from <= req.effective_date
               )
               AND (
                    ip.valid_upto IS NULL
                    OR ip.valid_upto >= req.effective_date
               )
            LEFT JOIN `tabUOM Conversion Detail` ucd
                ON ucd.parent = ip.item_code
               AND ucd.parenttype = 'Item'
               AND ucd.uom = ip.uom
        ) ranked
        WHERE ranked.row_num = 1
    """.format(request_sql=request_sql)


def prefetch_wholesale_prices(profile_keys, analysis_context, cache=None):
    """Fetch all required area wholesale prices in bounded SQL batches.

    A request is unique by item, area price list, and stockout start date.
    The effective price is the latest Item Price valid on that date.
    """
    cache = cache if cache is not None else {}
    requests = {}

    for item_code, warehouse in profile_keys:
        price_list = get_price_list_for_warehouse(warehouse)
        if not price_list:
            continue

        pair_key = (item_code, warehouse)
        (
            states,
            _available_days,
            _available_sales,
            average_daily_sales,
        ) = _build_daily_states(analysis_context, pair_key)

        periods = _build_stockout_periods(states, average_daily_sales)
        for period in periods:
            if (period.get("estimated_lost_demand_qty") or 0) <= 0:
                continue

            effective_date = period["start_date"]
            key = _price_request_key(item_code, price_list, effective_date)
            requests[key] = {
                "item_code": item_code,
                "price_list": price_list,
                "effective_date": effective_date,
            }

    pending = [
        (key, request)
        for key, request in requests.items()
        if key not in cache
    ]

    for offset in range(0, len(pending), PRICE_BATCH_SIZE):
        chunk = pending[offset:offset + PRICE_BATCH_SIZE]
        query = _build_price_batch_query(len(chunk))
        values = []
        for request_id, (_key, request) in enumerate(chunk):
            values.extend([
                request_id,
                request["item_code"],
                request["price_list"],
                request["effective_date"],
            ])

        rows = frappe.db.sql(query, tuple(values), as_dict=True)
        rows_by_id = {
            int(row.get("request_id")): row
            for row in rows
        }

        for request_id, (key, request) in enumerate(chunk):
            row = rows_by_id.get(request_id) or {}
            rate = row.get("price_list_rate")
            conversion_factor = row.get("conversion_factor")

            normalized_rate = None
            if (
                rate is not None
                and float(rate) > 0
                and conversion_factor is not None
                and float(conversion_factor) > 0
            ):
                normalized_rate = float(rate) / float(conversion_factor)

            cache[key] = {
                "rate": normalized_rate,
                "price_list": request["price_list"],
                "price_currency": row.get("price_currency"),
                "price_uom": row.get("price_uom") or row.get("stock_uom"),
                "stock_uom": row.get("stock_uom"),
                "conversion_factor": (
                    float(conversion_factor)
                    if conversion_factor is not None
                    else None
                ),
                "valid_from": row.get("valid_from"),
                "valid_upto": row.get("valid_upto"),
            }

    return cache


def _get_wholesale_price(item_code, warehouse, effective_date, cache):
    price_list = get_price_list_for_warehouse(warehouse)
    if not price_list or not effective_date:
        return {
            "rate": None,
            "price_list": price_list,
            "price_currency": None,
            "price_uom": None,
            "stock_uom": None,
            "conversion_factor": None,
            "valid_from": None,
            "valid_upto": None,
        }

    key = _price_request_key(item_code, price_list, effective_date)
    return cache.get(key) or {
        "rate": None,
        "price_list": price_list,
        "price_currency": None,
        "price_uom": None,
        "stock_uom": None,
        "conversion_factor": None,
        "valid_from": None,
        "valid_upto": None,
    }


def _get_hpp(item_code, warehouse, stockout_start_date, cache):
    key = (item_code, warehouse, stockout_start_date)
    if key not in cache:
        rows = frappe.db.sql(
            HPP_SQL,
            (item_code, warehouse, stockout_start_date),
            as_dict=True,
        )
        row = rows[0] if rows else {}
        valuation_rate = row.get("valuation_rate")
        cache[key] = {
            "rate": (
                float(valuation_rate)
                if valuation_rate is not None and float(valuation_rate) > 0
                else None
            ),
            "posting_date": row.get("posting_date"),
            "posting_time": row.get("posting_time"),
            "sle_name": row.get("name"),
        }
    return cache[key]


def _get_company_currency(warehouse, cache):
    if warehouse not in cache:
        rows = frappe.db.sql(
            """
            SELECT company.default_currency
            FROM `tabWarehouse` warehouse
            INNER JOIN `tabCompany` company
                ON company.name = warehouse.company
            WHERE warehouse.name = %s
            LIMIT 1
            """,
            (warehouse,),
            as_dict=True,
        )
        cache[warehouse] = (
            rows[0].get("default_currency") if rows else None
        )
    return cache[warehouse]


def calculate_stockout_financial_impact(
    item_code,
    warehouse,
    analysis_context,
    price_cache=None,
    hpp_cache=None,
    currency_cache=None,
):
    """Calculate ELGP for one SKU-warehouse profile."""
    price_cache = price_cache if price_cache is not None else {}
    hpp_cache = hpp_cache if hpp_cache is not None else {}
    currency_cache = currency_cache if currency_cache is not None else {}
    pair_key = (item_code, warehouse)

    (
        states,
        available_days,
        available_gross_sales,
        avg_daily_sales,
    ) = _build_daily_states(analysis_context, pair_key)

    periods = _build_stockout_periods(states, avg_daily_sales)
    price_list = get_price_list_for_warehouse(warehouse)
    company_currency = _get_company_currency(warehouse, currency_cache)

    base = {
        "estimated_lost_demand_qty": None,
        "estimated_lost_gross_profit": None,
        "financial_estimate_currency": company_currency,
        "financial_estimate_method": FINANCIAL_ESTIMATE_METHOD,
        "financial_estimate_price_source": "ERPNext Item Price",
        "financial_estimate_price_list": price_list,
        "financial_estimate_status": None,
        "financial_estimate_available_days": available_days,
        "financial_estimate_available_gross_sales_qty": round(available_gross_sales, 6),
        "financial_estimate_avg_available_daily_sales": (
            round(avg_daily_sales, 6) if avg_daily_sales is not None else None
        ),
        "financial_estimate_stockout_periods": [],
    }

    if not periods:
        base.update({
            "estimated_lost_demand_qty": 0.0,
            "estimated_lost_gross_profit": 0.0,
            "financial_estimate_status": "NO_STOCKOUT",
        })
        return base

    if avg_daily_sales is None:
        base["financial_estimate_status"] = "NO_AVAILABLE_DAYS"
        base["financial_estimate_stockout_periods"] = [
            {
                "from_date": p["start_date"],
                "to_date": p["end_date"],
                "days": p["days"],
                "actual_gross_sales_qty": round(p["actual_gross_sales_qty"], 6),
                "estimated_total_demand_qty": None,
                "estimated_lost_demand_qty": None,
                "status": "NO_AVAILABLE_DAYS",
            }
            for p in periods
        ]
        return base

    total_lost_qty = sum(
        p["estimated_lost_demand_qty"] or 0.0
        for p in periods
    )
    base["estimated_lost_demand_qty"] = round(total_lost_qty, 6)

    if total_lost_qty <= 0:
        base["estimated_lost_gross_profit"] = 0.0
        base["financial_estimate_status"] = "NO_ESTIMATED_LOST_DEMAND"
        base["financial_estimate_stockout_periods"] = [
            {
                "from_date": p["start_date"],
                "to_date": p["end_date"],
                "days": p["days"],
                "actual_gross_sales_qty": round(p["actual_gross_sales_qty"], 6),
                "estimated_total_demand_qty": round(p["estimated_total_demand_qty"], 6),
                "estimated_lost_demand_qty": round(p["estimated_lost_demand_qty"], 6),
                "status": "NO_ESTIMATED_LOST_DEMAND",
            }
            for p in periods
        ]
        return base

    detail_rows = []
    estimated_gp_total = 0.0
    missing_price = False
    missing_hpp = False
    non_positive_gp = False
    unmapped_warehouse = not price_list
    currency_mismatch = False

    for period in periods:
        lost_qty = period["estimated_lost_demand_qty"] or 0.0
        price = {
            "rate": None,
            "price_list": price_list,
            "price_currency": None,
            "price_uom": None,
            "stock_uom": None,
            "conversion_factor": None,
            "valid_from": None,
            "valid_upto": None,
        }
        hpp = {"rate": None}
        period_status = "NO_ESTIMATED_LOST_DEMAND"
        gross_profit_per_unit = None
        estimated_gp = None

        if lost_qty > 0:
            if price_list:
                price = _get_wholesale_price(
                    item_code=item_code,
                    warehouse=warehouse,
                    effective_date=period["start_date"],
                    cache=price_cache,
                )

            hpp = _get_hpp(
                item_code=item_code,
                warehouse=warehouse,
                stockout_start_date=period["start_date"],
                cache=hpp_cache,
            )

            if not price_list:
                unmapped_warehouse = True
                period_status = "UNMAPPED_WAREHOUSE_AREA"
            elif price.get("rate") is None:
                missing_price = True
                period_status = "MISSING_WHOLESALE_PRICE"
            elif (
                company_currency
                and price.get("price_currency") != company_currency
            ):
                currency_mismatch = True
                period_status = "WHOLESALE_PRICE_CURRENCY_MISMATCH"
            elif hpp.get("rate") is None:
                missing_hpp = True
                period_status = "MISSING_HPP"
            else:
                gross_profit_per_unit = price["rate"] - hpp["rate"]
                if gross_profit_per_unit <= 0:
                    non_positive_gp = True
                    period_status = "NON_POSITIVE_GROSS_PROFIT"
                else:
                    estimated_gp = lost_qty * gross_profit_per_unit
                    estimated_gp_total += estimated_gp
                    period_status = "ESTIMATED"

        detail_rows.append({
            "from_date": period["start_date"],
            "to_date": period["end_date"],
            "days": period["days"],
            "actual_gross_sales_qty": round(period["actual_gross_sales_qty"], 6),
            "estimated_total_demand_qty": round(period["estimated_total_demand_qty"], 6),
            "estimated_lost_demand_qty": round(lost_qty, 6),
            "price_reference_from_date": period.get("price_reference_from_date"),
            "price_reference_to_date": period.get("price_reference_to_date"),
            "wholesale_price_list": price.get("price_list"),
            "wholesale_price": (
                round(price["rate"], 6) if price.get("rate") is not None else None
            ),
            "wholesale_price_currency": price.get("price_currency"),
            "wholesale_price_uom": price.get("price_uom"),
            "wholesale_price_stock_uom": price.get("stock_uom"),
            "wholesale_price_conversion_factor": price.get("conversion_factor"),
            "wholesale_price_valid_from": price.get("valid_from"),
            "wholesale_price_valid_upto": price.get("valid_upto"),
            # Kept as a compatibility alias for the existing dashboard renderer.
            "historical_weighted_net_selling_price": (
                round(price["rate"], 6) if price.get("rate") is not None else None
            ),
            "price_invoice_lines": None,
            "price_reference_stock_qty": None,
            "hpp": round(hpp["rate"], 6) if hpp.get("rate") is not None else None,
            "hpp_posting_date": hpp.get("posting_date"),
            "hpp_sle_name": hpp.get("sle_name"),
            "gross_profit_per_unit": (
                round(gross_profit_per_unit, 6)
                if gross_profit_per_unit is not None
                else None
            ),
            "estimated_lost_gross_profit": (
                round(estimated_gp, 2) if estimated_gp is not None else None
            ),
            "status": period_status,
        })

    base["financial_estimate_stockout_periods"] = detail_rows

    # Do not publish partial totals if any positive-lost-demand period is invalid.
    if unmapped_warehouse:
        base["financial_estimate_status"] = "UNMAPPED_WAREHOUSE_AREA"
    elif currency_mismatch:
        base["financial_estimate_status"] = "WHOLESALE_PRICE_CURRENCY_MISMATCH"
    elif missing_price:
        base["financial_estimate_status"] = "MISSING_WHOLESALE_PRICE"
    elif missing_hpp:
        base["financial_estimate_status"] = "INCOMPLETE_HPP_DATA"
    elif non_positive_gp:
        base["financial_estimate_status"] = "NON_POSITIVE_GROSS_PROFIT"
    else:
        base["estimated_lost_gross_profit"] = round(estimated_gp_total, 2)
        base["financial_estimate_status"] = "ESTIMATED"

    return base
