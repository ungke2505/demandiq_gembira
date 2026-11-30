
import frappe
from frappe import _
from frappe.utils import getdate

from gembira_demandiq.repositories.demand_profile import (
    get_demand_profiles,
)


def execute(filters=None):
    filters = frappe._dict(filters or {})

    validate_access()

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    warehouse = filters.get("warehouse") or None

    if not from_date or not to_date:
        frappe.throw(_("From Date and To Date are required."))

    from_date = getdate(from_date)
    to_date = getdate(to_date)

    if from_date > to_date:
        frappe.throw(_("From Date cannot be later than To Date."))

    profiles = get_demand_profiles(
        from_date=from_date,
        to_date=to_date,
        categories=("RETAIL",),
        warehouse=warehouse,
    )

    add_item_names(profiles)

    columns = get_columns()
    data = profiles

    return columns, data


def validate_access():
    if not frappe.has_permission("Sales Invoice", "read"):
        frappe.throw(
            _("You do not have permission to access DemandIQ data."),
            frappe.PermissionError,
        )


def add_item_names(profiles):
    """
    Fetch item names in one batch.
    Avoid N+1 database queries.
    """
    item_codes = list({
        row["item_code"]
        for row in profiles
        if row.get("item_code")
    })

    if not item_codes:
        return

    items = frappe.get_all(
        "Item",
        filters={"name": ["in", item_codes]},
        fields=["name", "item_name"],
    )

    item_name_map = {
        item.name: item.item_name
        for item in items
    }

    for row in profiles:
        row["item_name"] = item_name_map.get(
            row["item_code"],
            row["item_code"],
        )


def get_columns():
    return [
        {
            "label": _("Item Code"),
            "fieldname": "item_code",
            "fieldtype": "Link",
            "options": "Item",
            "width": 150,
        },
        {
            "label": _("Item Name"),
            "fieldname": "item_name",
            "fieldtype": "Data",
            "width": 200,
        },
        {
            "label": _("Stock UOM"),
            "fieldname": "stock_uom",
            "fieldtype": "Link",
            "options": "UOM",
            "width": 90,
        },
        {
            "label": _("Warehouse"),
            "fieldname": "warehouse",
            "fieldtype": "Link",
            "options": "Warehouse",
            "width": 180,
        },
        {
            "label": _("Category"),
            "fieldname": "warehouse_category",
            "fieldtype": "Data",
            "width": 100,
        },
        {
            "label": _("Gross Demand"),
            "fieldname": "gross_demand_qty",
            "fieldtype": "Float",
            "width": 120,
        },
        {
            "label": _("Return Qty"),
            "fieldname": "return_qty",
            "fieldtype": "Float",
            "width": 110,
        },
        {
            "label": _("Net Demand"),
            "fieldname": "net_demand_qty",
            "fieldtype": "Float",
            "width": 120,
        },
        {
            "label": _("Average Daily Demand"),
            "fieldname": "average_daily_demand",
            "fieldtype": "Float",
            "width": 140,
        },
        {
            "label": _("Average Demand on Sales Days"),
            "fieldname": "average_demand_on_sales_days",
            "fieldtype": "Float",
            "width": 160,
        },
        {
            "label": _("ADI"),
            "fieldname": "adi",
            "fieldtype": "Float",
            "width": 90,
        },
        {
            "label": _("CV Squared"),
            "fieldname": "nonzero_demand_cv_squared",
            "fieldtype": "Float",
            "width": 100,
        },
        {
            "label": _("Demand Frequency (%)"),
            "fieldname": "demand_frequency_pct",
            "fieldtype": "Percent",
            "width": 130,
        },
        {
            "label": _("Sales Days"),
            "fieldname": "sales_days",
            "fieldtype": "Int",
            "width": 90,
        },
        {
            "label": _("Calendar Days"),
            "fieldname": "calendar_days",
            "fieldtype": "Int",
            "width": 100,
        },
        {
            "label": _("Demand Pattern"),
            "fieldname": "demand_pattern",
            "fieldtype": "Data",
            "width": 150,
        },
        {
            "label": _("Forecast Candidate"),
            "fieldname": "is_forecast_candidate",
            "fieldtype": "Check",
            "width": 120,
        },
        {
            "label": _("Supply Source"),
            "fieldname": "is_supply_source",
            "fieldtype": "Check",
            "width": 110,
        },
    ]
