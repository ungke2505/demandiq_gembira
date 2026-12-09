#/home/gembira/frappe-bench/apps/gembira_demandiq/gembira_demandiq/repositories/sales_invoice.py
import frappe
from frappe.utils import getdate


def _normalize_filter(values, label):
    """
    Normalize optional SQL IN filters.

    None means no filter. A string is treated as one value.
    An explicitly empty collection is rejected to avoid accidentally
    interpreting an empty selection as an unrestricted query.
    """
    if values is None:
        return None

    if isinstance(values, str):
        values = [values]

    normalized = list(dict.fromkeys(values))

    if not normalized:
        frappe.throw("{} filter cannot be empty.".format(label))

    if any(not value for value in normalized):
        frappe.throw("{} filter cannot contain empty values.".format(label))

    return normalized


def get_daily_demand(
    from_date,
    to_date,
    warehouses=None,
    item_codes=None,
):
    """
    Read-only aggregation of submitted Sales Invoice Item records.

    Grain:
        Posting Date x Item Code x Warehouse

    Quantity:
        Gross Sales = submitted non-return invoice stock_qty
        Returns     = absolute stock_qty from submitted return invoices
        Net Demand  = Gross Sales - Returns

    Only active stock items are included.
    POS and update_stock are intentionally not filtered.

    Optional filters:
        warehouses: one warehouse or a list of warehouses.
        item_codes: one item code or a list of item codes.

    None means unrestricted for that dimension. Empty filters are rejected.
    """

    if not from_date or not to_date:
        frappe.throw("Both from_date and to_date are required.")

    from_date = getdate(from_date)
    to_date = getdate(to_date)

    if from_date > to_date:
        frappe.throw("from_date cannot be later than to_date.")

    warehouses = _normalize_filter(warehouses, "Warehouse")
    item_codes = _normalize_filter(item_codes, "Item code")

    conditions = [
        "si.docstatus = 1",
        "si.posting_date BETWEEN %s AND %s",
        "item.disabled = 0",
        "item.is_stock_item = 1",
        "sii.item_code IS NOT NULL",
        "sii.item_code <> ''",
        "sii.warehouse IS NOT NULL",
        "sii.warehouse <> ''",
    ]

    params = [from_date, to_date]

    if warehouses:
        placeholders = ", ".join(["%s"] * len(warehouses))
        conditions.append(
            "sii.warehouse IN ({})".format(placeholders)
        )
        params.extend(warehouses)

    if item_codes:
        placeholders = ", ".join(["%s"] * len(item_codes))
        conditions.append(
            "sii.item_code IN ({})".format(placeholders)
        )
        params.extend(item_codes)

    query = """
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
            ) AS net_qty,

            COUNT(sii.name) AS invoice_item_lines,

            COUNT(
                DISTINCT CASE
                    WHEN COALESCE(si.is_return, 0) = 0
                    THEN si.name
                END
            ) AS sales_invoice_count,

            COUNT(
                DISTINCT CASE
                    WHEN COALESCE(si.is_return, 0) = 1
                    THEN si.name
                END
            ) AS return_invoice_count

        FROM `tabSales Invoice Item` sii

        INNER JOIN `tabSales Invoice` si
            ON si.name = sii.parent

        INNER JOIN `tabItem` item
            ON item.name = sii.item_code

        WHERE
            {where_clause}

        GROUP BY
            si.posting_date,
            sii.item_code,
            item.stock_uom,
            sii.warehouse

        ORDER BY
            si.posting_date,
            sii.warehouse,
            sii.item_code
    """.format(where_clause=" AND ".join(conditions))

    return frappe.db.sql(
        query,
        tuple(params),
        as_dict=True,
    )
