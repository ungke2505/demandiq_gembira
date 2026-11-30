
import frappe

from gembira_demandiq.repositories.sales_invoice import (
    get_daily_demand,
)

from gembira_demandiq.repositories.warehouse import (
    get_warehouse_map,
)


# =========================================================
# SUPPORTED DEMAND CHANNELS
# =========================================================

DEMAND_CATEGORIES = (
    "RETAIL",
    "MARKETPLACE",
    "MARKETING_PROJECT",
    "DISTRIBUTION_CENTER",
    "IN_TRANSIT",
    "DAMAGED",
    "DISASTER_HOLD",
    "INCOMPLETE",
    "CUSTODY",
    "RETURN_HANDLING",
    "SERVICE",
    "UNCLASSIFIED",
)


DEFAULT_CATEGORIES = ("RETAIL",)


# =========================================================
# DEMAND DATASET BUILDER
# =========================================================

def get_demand_dataset(
    from_date,
    to_date,
    categories=None,
    include_disabled_warehouses=False,
):
    """
    Build a classified demand dataset.

    Grain:
        Date x Item x Warehouse

    Default:
        RETAIL only.

    Available channels:
        RETAIL
        MARKETPLACE
        MARKETING_PROJECT
        DISTRIBUTION_CENTER
        IN_TRANSIT
        DAMAGED
        DISASTER_HOLD
        INCOMPLETE
        CUSTODY
        RETURN_HANDLING
        SERVICE
        UNCLASSIFIED

    Disabled warehouses are excluded by default.

    Disabled items and non-stock items are already excluded
    by the Sales Invoice repository.

    Source ERPNext documents are never modified.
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
        frappe.throw("At least one demand category is required.")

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

    # -----------------------------------------------------
    # 1. Read sales aggregation
    # -----------------------------------------------------

    sales_rows = get_daily_demand(
        from_date,
        to_date,
    )

    if not sales_rows:
        return []

    # -----------------------------------------------------
    # 2. Read warehouse classification
    # -----------------------------------------------------

    warehouse_map = get_warehouse_map(
        include_disabled=True
    )

    # -----------------------------------------------------
    # 3. Build classified dataset
    # -----------------------------------------------------

    dataset = []

    for row in sales_rows:

        warehouse_name = row.warehouse

        warehouse_data = warehouse_map.get(
            warehouse_name
        )

        if warehouse_data:
            category = warehouse_data["category"]
            warehouse_disabled = bool(
                warehouse_data["disabled"]
            )

            is_forecast_candidate = warehouse_data[
                "is_forecast_candidate"
            ]

            is_supply_source = warehouse_data[
                "is_supply_source"
            ]

        else:
            category = "UNCLASSIFIED"
            warehouse_disabled = False
            is_forecast_candidate = False
            is_supply_source = False

        # -------------------------------------------------
        # Category filter
        # -------------------------------------------------

        if category not in categories:
            continue

        # -------------------------------------------------
        # Disabled warehouse filter
        # -------------------------------------------------

        if (
            warehouse_disabled
            and not include_disabled_warehouses
        ):
            continue

        dataset.append({
            "demand_date": row.demand_date,
            "item_code": row.item_code,
            "stock_uom": row.stock_uom,
            "warehouse": warehouse_name,
            "warehouse_category": category,

            "gross_qty": row.gross_qty,
            "return_qty": row.return_qty,
            "net_qty": row.net_qty,

            "invoice_item_lines": row.invoice_item_lines,
            "sales_invoice_count": row.sales_invoice_count,
            "return_invoice_count": row.return_invoice_count,

            "warehouse_disabled": warehouse_disabled,
            "is_forecast_candidate": is_forecast_candidate,
            "is_supply_source": is_supply_source,
        })

    return dataset


# =========================================================
# DEMAND DATASET SUMMARY
# =========================================================

def get_demand_dataset_summary(dataset):
    """
    Return row counts and SKU/warehouse coverage.

    Quantities are intentionally not summed across different
    SKUs because their stock UOMs may differ.
    """

    summary = {
        "total_rows": 0,
        "unique_skus": 0,
        "unique_warehouses": 0,
        "categories": {},
    }

    sku_set = set()
    warehouse_set = set()

    for row in dataset:

        summary["total_rows"] += 1

        if row["item_code"]:
            sku_set.add(row["item_code"])

        if row["warehouse"]:
            warehouse_set.add(row["warehouse"])

        category = row["warehouse_category"]

        if category not in summary["categories"]:
            summary["categories"][category] = {
                "rows": 0,
                "unique_skus": set(),
                "unique_warehouses": set(),
            }

        category_data = summary["categories"][category]

        category_data["rows"] += 1
        category_data["unique_skus"].add(row["item_code"])

        if row["warehouse"]:
            category_data["unique_warehouses"].add(
                row["warehouse"]
            )

    summary["unique_skus"] = len(sku_set)
    summary["unique_warehouses"] = len(warehouse_set)

    for category_data in summary["categories"].values():
        category_data["unique_skus"] = len(
            category_data["unique_skus"]
        )

        category_data["unique_warehouses"] = len(
            category_data["unique_warehouses"]
        )

    return summary
