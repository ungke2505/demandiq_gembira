import json
import frappe
from frappe.utils import add_days, getdate, today

from gembira_demandiq.repositories.warehouse import get_warehouse_map
from gembira_demandiq.repositories.stock_availability import (
    prepare_stock_availability_context,
    get_stock_availability_summary_sparse,
    get_stock_availability_page,
    get_stock_availability_ordered_pairs,
)
from gembira_demandiq.repositories.stockout_quality import (
    get_stockout_quality_profiles,
    get_stockout_quality_summary,
)
from gembira_demandiq.repositories.stockout_impact import (
    get_stockout_impact_profiles,
    get_stockout_impact_summary,
)


PAGE_LENGTH_DEFAULT = 50
PAGE_LENGTH_MAX = 100


def _validate_access():
    if not frappe.has_permission("Sales Invoice", "read"):
        frappe.throw(
            "Anda tidak memiliki izin untuk mengakses data DemandIQ.",
            frappe.PermissionError,
        )


def _normalize_dates(from_date=None, to_date=None):
    if not to_date:
        to_date = today()
    if not from_date:
        from_date = add_days(getdate(to_date), -89)

    from_date = getdate(from_date)
    to_date = getdate(to_date)

    if from_date > to_date:
        frappe.throw("Tanggal awal tidak boleh melebihi tanggal akhir.")

    return from_date, to_date


def _get_retail_warehouses(warehouse=None):
    warehouse_map = get_warehouse_map(include_disabled=False)
    allowed = [
        name for name, data in warehouse_map.items()
        if data.get("category") == "RETAIL"
    ]

    if warehouse:
        if warehouse not in allowed:
            frappe.throw("Gudang yang dipilih bukan gudang Retail yang valid.")
        return [warehouse]

    return allowed


def _get_item_names(rows):
    item_codes = list({
        row.get("item_code") for row in rows if row.get("item_code")
    })
    if not item_codes:
        return {}

    items = frappe.get_all(
        "Item",
        filters={"name": ["in", item_codes]},
        fields=["name", "item_name"],
        limit_page_length=0,
    )
    return {
        row.name: row.item_name or row.name
        for row in items
    }


def _filter_rows(rows, item_code=None, item_name=None, warehouse_filter=None):
    item_code = (item_code or "").strip().lower()
    item_name = (item_name or "").strip().lower()
    warehouse_filter = (warehouse_filter or "").strip().lower()

    item_names = _get_item_names(rows)

    filtered = []
    for row in rows:
        code = str(row.get("item_code") or "")
        warehouse = str(row.get("warehouse") or "")
        name = item_names.get(code, "")

        if item_code and item_code not in code.lower():
            continue
        if item_name and item_name not in name.lower():
            continue
        if warehouse_filter and warehouse_filter not in warehouse.lower():
            continue

        item = dict(row)
        item["item_name"] = name or code
        filtered.append(item)

    return filtered


def _filter_column_values(rows, column_filters=None):
    """Apply allow-listed, case-insensitive substring filters before pagination."""
    if isinstance(column_filters, str):
        try:
            column_filters = json.loads(column_filters)
        except (TypeError, ValueError):
            frappe.throw("Filter kolom tidak valid.")
    if not isinstance(column_filters, dict):
        return list(rows)

    allowed_fields = {
        "posting_date", "item_code", "item_name", "warehouse",
        "opening_balance", "incoming_qty", "outgoing_qty", "net_movement_qty",
        "minimum_balance", "closing_balance", "availability_status",
        "availability_source", "ledger_rows", "sales_days", "available_days",
        "stockout_days", "negative_stock_days", "unknown_days", "availability_rate",
        "stockout_rate", "availability_coverage_pct", "sales_days_stockout_pct",
        "demand_pattern", "demand_frequency_pct", "impact_score", "impact_level",
        "confidence_status", "estimated_lost_demand_qty", "estimated_lost_gross_profit",
        "financial_estimate_status",
    }
    filters = {
        key: str(value).strip().lower()
        for key, value in column_filters.items()
        if key in allowed_fields and value is not None and str(value).strip()
    }
    if not filters:
        return list(rows)

    filtered = []
    for row in rows:
        matches = True
        for field, needle in filters.items():
            value = row.get(field)
            if value is None or needle not in str(value).lower():
                matches = False
                break
        if matches:
            filtered.append(row)
    return filtered


def _filter_row_references(
    rows,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
):
    """Filter rows without copying their dictionaries.

    Item names are loaded for all rows only when item_name filtering requires
    them. Otherwise, names are loaded later for the paginated page only.
    """
    item_code = (item_code or "").strip().lower()
    item_name = (item_name or "").strip().lower()
    warehouse_filter = (warehouse_filter or "").strip().lower()

    item_names = _get_item_names(rows) if item_name else {}
    filtered = []

    for row in rows:
        code = str(row.get("item_code") or "")
        warehouse = str(row.get("warehouse") or "")
        name = item_names.get(code, "")

        if item_code and item_code not in code.lower():
            continue
        if item_name and item_name not in name.lower():
            continue
        if warehouse_filter and warehouse_filter not in warehouse.lower():
            continue

        filtered.append(row)

    return filtered, item_names


def _paginate(rows, page=1, page_length=PAGE_LENGTH_DEFAULT):
    try:
        page = max(int(page or 1), 1)
        page_length = int(page_length or PAGE_LENGTH_DEFAULT)
    except (TypeError, ValueError):
        frappe.throw("Parameter halaman tidak valid.")

    page_length = min(max(page_length, 1), PAGE_LENGTH_MAX)
    total_rows = len(rows)
    total_pages = (total_rows + page_length - 1) // page_length

    if total_pages:
        page = min(page, total_pages)
    else:
        page = 1

    start = (page - 1) * page_length
    return {
        "rows": rows[start:start + page_length],
        "page": page,
        "page_length": page_length,
        "total_rows": total_rows,
        "total_pages": total_pages,
    }


def _base_response(from_date, to_date, warehouse, table, kpi):
    return {
        "filters": {
            "from_date": str(from_date),
            "to_date": str(to_date),
            "warehouse": warehouse or "",
        },
        "kpi": kpi,
        "table": table,
    }


@frappe.whitelist()
def get_availability_data(
    from_date=None,
    to_date=None,
    warehouse=None,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    page=1,
    page_length=PAGE_LENGTH_DEFAULT,
):
    """Data Availability harian dengan sparse repository dan lazy pagination."""
    _validate_access()
    from_date, to_date = _normalize_dates(from_date, to_date)
    warehouses = _get_retail_warehouses(warehouse)

    # Prepare the complete KPI scope once. UI table filters are applied only
    # to candidate pairs below, so KPI values remain independent of table
    # filters exactly as in the legacy implementation.
    context = prepare_stock_availability_context(
        from_date=from_date,
        to_date=to_date,
        warehouses=warehouses,
    )
    summary = get_stock_availability_summary_sparse(context)

    try:
        page = max(int(page or 1), 1)
        page_length = int(page_length or PAGE_LENGTH_DEFAULT)
    except (TypeError, ValueError):
        frappe.throw("Parameter halaman tidak valid.")

    page_length = min(max(page_length, 1), PAGE_LENGTH_MAX)

    item_code_filter = (item_code or "").strip().lower()
    item_name_filter = (item_name or "").strip().lower()
    warehouse_text_filter = (warehouse_filter or "").strip().lower()

    # The sparse table grain is date x pair. Apply UI filters to the much
    # smaller pair list before calculating the requested page.
    filtered_pairs = get_stock_availability_ordered_pairs(context)

    # Apply filters that do not require Item lookup first.
    code_warehouse_filtered_pairs = []
    for pair_key in filtered_pairs:
        code, pair_warehouse = pair_key

        if (
            item_code_filter
            and item_code_filter not in str(code or "").lower()
        ):
            continue

        if (
            warehouse_text_filter
            and warehouse_text_filter not in str(pair_warehouse or "").lower()
        ):
            continue

        code_warehouse_filtered_pairs.append(pair_key)

    item_names = {}
    if item_name_filter and code_warehouse_filtered_pairs:
        item_codes = list({
            pair[0] for pair in code_warehouse_filtered_pairs
        })
        item_names = _get_item_names([
            {"item_code": code}
            for code in item_codes
        ])

    selected_pairs = [
        pair_key
        for pair_key in code_warehouse_filtered_pairs
        if (
            not item_name_filter
            or item_name_filter in str(
                item_names.get(pair_key[0]) or ""
            ).lower()
        )
    ]

    total_days = (to_date - from_date).days + 1
    total_rows = len(selected_pairs) * total_days
    total_pages = (
        (total_rows + page_length - 1) // page_length
        if total_rows
        else 0
    )

    if total_pages:
        page = min(page, total_pages)
    else:
        page = 1

    offset = (page - 1) * page_length
    rows = get_stock_availability_page(
        context=context,
        offset=offset,
        page_length=page_length,
        pairs=selected_pairs,
    )

    # Item names are loaded only for the current page unless the item-name
    # filter already required a lookup across candidate pairs.
    if not item_names:
        item_names = _get_item_names(rows)

    table = {
        "rows": [
            {
                **row,
                "item_name": (
                    item_names.get(row.get("item_code"))
                    or row.get("item_code")
                    or ""
                ),
            }
            for row in rows
        ],
        "page": page,
        "page_length": page_length,
        "total_rows": total_rows,
        "total_pages": total_pages,
    }

    return _base_response(
        from_date,
        to_date,
        warehouse,
        table,
        {
            "total_rows": summary.get("total_rows", 0),
            "unique_skus": summary.get("unique_skus", 0),
            "unique_warehouses": summary.get("unique_warehouses", 0),
            "calendar_days": summary.get("calendar_days", 0),
            "movement_rows": summary.get("movement_rows", 0),
            "carried_forward_rows": summary.get("carried_forward_rows", 0),
            "available_rows": summary.get("available_rows", 0),
            "stockout_rows": summary.get("stockout_rows", 0),
            "negative_stock_rows": summary.get("negative_stock_rows", 0),
            "unknown_rows": summary.get("unknown_rows", 0),
            "availability_status_counts": summary.get(
                "availability_status_counts", {}
            ),
            "availability_source_counts": summary.get(
                "availability_source_counts", {}
            ),
        },
    )


@frappe.whitelist()
def get_stockout_quality_data(
    from_date=None,
    to_date=None,
    warehouse=None,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    page=1,
    page_length=PAGE_LENGTH_DEFAULT,
):
    """Profil kualitas stockout pada tingkat SKU x Gudang."""
    _validate_access()
    from_date, to_date = _normalize_dates(from_date, to_date)

    profiles = get_stockout_quality_profiles(
        from_date=from_date,
        to_date=to_date,
        categories=("RETAIL",),
        warehouse=warehouse or None,
    )
    summary = get_stockout_quality_summary(profiles)

    filtered = _filter_rows(
        profiles,
        item_code=item_code,
        item_name=item_name,
        warehouse_filter=warehouse_filter,
    )
    filtered.sort(
        key=lambda row: (
            row.get("stockout_rate") is not None,
            row.get("stockout_rate") or -1,
        ),
        reverse=True,
    )
    table = _paginate(filtered, page, page_length)

    return _base_response(
        from_date,
        to_date,
        warehouse,
        table,
        {
            "total_profiles": summary.get("total_profiles", 0),
            "unique_skus": summary.get("unique_skus", 0),
            "unique_warehouses": summary.get("unique_warehouses", 0),
            "available_days": summary.get("available_days", 0),
            "stockout_days": summary.get("stockout_days", 0),
            "negative_stock_days": summary.get("negative_stock_days", 0),
            "stockout_exposure_days": summary.get("stockout_exposure_days", 0),
            "unknown_days": summary.get("unknown_days", 0),
            "known_availability_days": summary.get(
                "known_availability_days", 0
            ),
            "availability_rate": summary.get("availability_rate"),
            "stockout_rate": summary.get("stockout_rate"),
            "availability_coverage_pct": summary.get(
                "availability_coverage_pct"
            ),
            "availability_by_category": summary.get(
                "availability_by_category", {}
            ),
        },
    )


@frappe.whitelist()
def get_stockout_impact_data(
    from_date=None,
    to_date=None,
    warehouse=None,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    page=1,
    page_length=PAGE_LENGTH_DEFAULT,
):
    """Profil prioritas dampak stockout pada tingkat SKU x Gudang."""
    _validate_access()
    from_date, to_date = _normalize_dates(from_date, to_date)

    profiles = get_stockout_impact_profiles(
        from_date=from_date,
        to_date=to_date,
        categories=("RETAIL",),
        warehouse=warehouse or None,
    )
    summary = get_stockout_impact_summary(profiles)

    filtered = _filter_rows(
        profiles,
        item_code=item_code,
        item_name=item_name,
        warehouse_filter=warehouse_filter,
    )
    table = _paginate(filtered, page, page_length)

    return _base_response(
        from_date,
        to_date,
        warehouse,
        table,
        {
            "total_profiles": summary.get("total_profiles", 0),
            "unique_skus": summary.get("unique_skus", 0),
            "unique_warehouses": summary.get("unique_warehouses", 0),
            "impact_levels": summary.get("impact_levels", {}),
            "confidence_statuses": summary.get("confidence_statuses", {}),
            "profiles_with_stockout": summary.get("profiles_with_stockout", 0),
            "total_stockout_exposure_days": summary.get(
                "total_stockout_exposure_days", 0
            ),
            "total_available_days": summary.get("total_available_days", 0),
            "total_unknown_days": summary.get("total_unknown_days", 0),
            "total_known_availability_days": summary.get(
                "total_known_availability_days", 0
            ),
            "weighted_availability_rate": summary.get(
                "weighted_availability_rate"
            ),
            "weighted_stockout_rate": summary.get("weighted_stockout_rate"),
            "average_impact_score": summary.get("average_impact_score"),
        },
    )
