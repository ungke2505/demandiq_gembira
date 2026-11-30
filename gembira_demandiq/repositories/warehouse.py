
import frappe


# =========================================================
# EXACT WAREHOUSE CLASSIFICATION OVERRIDES
# =========================================================

WAREHOUSE_OVERRIDES = {
    # Insurance claim stock
    "GUDANG BENCANA GRA": "DISASTER_HOLD",

    # Marketplace fulfillment
    "GUDANG SHOPEE SBY": "MARKETPLACE",

    # Supplier storage / Surabaya distribution warehouses
    "SURABAYA GUDANG 1": "DISTRIBUTION_CENTER",
    "SURABAYA GUDANG GORONTALO": "DISTRIBUTION_CENTER",
    "SURABAYA GUDANG MAKASSAR": "DISTRIBUTION_CENTER",
    "SURABAYA GUDANG MANADO": "DISTRIBUTION_CENTER",

    # Incomplete goods must not be treated as normal DC stock
    "DC IPILO - INCOMPLETE GOODS": "INCOMPLETE",
}


# =========================================================
# PREFIX-BASED CLASSIFICATION
# =========================================================

WAREHOUSE_PREFIXES = (
    ("DC PROMO", "MARKETING_PROJECT"),
    ("STOCK", "RETAIL"),
    ("TRANSIT", "IN_TRANSIT"),
    ("TITIPAN", "CUSTODY"),
    ("SERVICE", "SERVICE"),
    ("RETUR", "RETURN_HANDLING"),
    ("BS", "DAMAGED"),
    ("DC", "DISTRIBUTION_CENTER"),
)


# =========================================================
# CLASSIFICATION ENGINE
# =========================================================

def classify_warehouse_name(warehouse_name):
    """
    Classify warehouse using exact overrides first,
    followed by prefix-based classification.

    Unknown warehouses remain UNCLASSIFIED.
    """

    if not warehouse_name:
        return "UNCLASSIFIED"

    normalized = warehouse_name.strip().upper()

    # Exact-name overrides have highest priority
    if normalized in WAREHOUSE_OVERRIDES:
        return WAREHOUSE_OVERRIDES[normalized]

    # Prefix classification
    for prefix, category in WAREHOUSE_PREFIXES:
        if (
            normalized == prefix
            or normalized.startswith(prefix + " ")
        ):
            return category

    return "UNCLASSIFIED"


# =========================================================
# WAREHOUSE REPOSITORY
# =========================================================

def get_warehouse_map(include_disabled=True):
    """
    Return warehouse classification from ERPNext Warehouse master.

    Only leaf warehouses are included.
    ERPNext source records are never modified.
    """

    filters = {
        "is_group": 0,
    }

    if not include_disabled:
        filters["disabled"] = 0

    warehouses = frappe.get_all(
        "Warehouse",
        filters=filters,
        fields=[
            "name",
            "warehouse_name",
            "parent_warehouse",
            "is_group",
            "disabled",
        ],
        order_by="name asc",
    )

    result = {}

    for warehouse in warehouses:
        category = classify_warehouse_name(
            warehouse.warehouse_name
        )

        result[warehouse.name] = {
            "warehouse": warehouse.name,
            "warehouse_name": warehouse.warehouse_name,
            "parent_warehouse": warehouse.parent_warehouse,
            "category": category,
            "disabled": warehouse.disabled,

            "is_retail": category == "RETAIL",

            "is_supply_source": (
                category == "DISTRIBUTION_CENTER"
            ),

            "is_forecast_candidate": (
                category == "RETAIL"
                and not warehouse.disabled
            ),

            "is_separate_channel": (
                category in (
                    "MARKETPLACE",
                    "MARKETING_PROJECT",
                )
            ),

            "is_normal_stock": (
                category in (
                    "RETAIL",
                    "DISTRIBUTION_CENTER",
                )
            ),
        }

    return result


# =========================================================
# CLASSIFICATION SUMMARY
# =========================================================

def get_warehouse_classification_summary():
    """
    Return classification counts for active leaf warehouses.
    """

    warehouse_map = get_warehouse_map(
        include_disabled=False
    )

    summary = {}

    for data in warehouse_map.values():
        category = data["category"]

        if category not in summary:
            summary[category] = {
                "warehouse_count": 0,
                "warehouses": [],
            }

        summary[category]["warehouse_count"] += 1

        summary[category]["warehouses"].append(
            data["warehouse"]
        )

    return summary


# =========================================================
# UNCLASSIFIED WAREHOUSE CHECK
# =========================================================

def get_unclassified_warehouses():
    """
    Return active leaf warehouses without classification.
    """

    warehouse_map = get_warehouse_map(
        include_disabled=False
    )

    return [
        data
        for data in warehouse_map.values()
        if data["category"] == "UNCLASSIFIED"
    ]
