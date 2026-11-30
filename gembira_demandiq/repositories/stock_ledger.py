
import frappe
from frappe.utils import getdate


# =========================================================
# STOCK LEDGER CONFIGURATION
# =========================================================

DOCTYPENAME = "Stock Ledger Entry"

BALANCE_TOLERANCE = 0.000001

REQUIRED_FIELDS = (
    "posting_date",
    "item_code",
    "warehouse",
    "actual_qty",
)

RECONSTRUCTION_FIELDS = (
    "posting_date",
    "posting_time",
    "item_code",
    "warehouse",
    "actual_qty",
    "qty_after_transaction",
    "voucher_type",
    "voucher_no",
    "voucher_detail_no",
    "creation",
    "name",
)


# =========================================================
# SCHEMA INSPECTION
# =========================================================

def get_stock_ledger_schema():
    """
    Inspect actual Stock Ledger Entry database columns.

    This function does not assume optional fields exist.
    """

    meta = frappe.get_meta(DOCTYPENAME)

    columns = set(
        frappe.db.get_table_columns(DOCTYPENAME)
    )

    field_metadata = {}

    for field in meta.fields:
        field_metadata[field.fieldname] = {
            "fieldtype": field.fieldtype,
            "label": field.label,
            "options": field.options,
        }

    available_fields = {}

    for fieldname in RECONSTRUCTION_FIELDS:
        available_fields[fieldname] = {
            "exists": fieldname in columns,
            "metadata": field_metadata.get(fieldname),
        }

    missing_required = [
        fieldname
        for fieldname in REQUIRED_FIELDS
        if fieldname not in columns
    ]

    return {
        "doctype": DOCTYPENAME,
        "total_columns": len(columns),
        "available_fields": available_fields,
        "missing_required_fields": missing_required,
        "has_qty_after_transaction": (
            "qty_after_transaction" in columns
        ),
        "has_docstatus": "docstatus" in columns,
        "has_is_cancelled": "is_cancelled" in columns,
    }


# =========================================================
# VALIDATION HELPERS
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


def _validate_ledger_fields():

    columns = set(
        frappe.db.get_table_columns(DOCTYPENAME)
    )

    missing = [
        field
        for field in REQUIRED_FIELDS
        if field not in columns
    ]

    if missing:
        frappe.throw(
            "Stock Ledger Entry is missing required fields: "
            + ", ".join(missing)
        )

    return columns


def _validate_balance_fields(columns):

    required = (
        "posting_date",
        "posting_time",
        "item_code",
        "warehouse",
        "actual_qty",
        "qty_after_transaction",
        "voucher_type",
        "creation",
        "name",
        "docstatus",
        "is_cancelled",
    )

    missing = [
        field
        for field in required
        if field not in columns
    ]

    if missing:
        frappe.throw(
            "Stock Ledger Entry is missing fields required "
            "for balance reconstruction: "
            + ", ".join(missing)
        )


def _normalize_warehouses(warehouses):

    if warehouses is None:
        return None

    if isinstance(warehouses, str):
        warehouses = [warehouses]

    warehouses = list(
        dict.fromkeys(warehouses)
    )

    if not warehouses:
        frappe.throw(
            "Warehouse filter cannot be empty."
        )

    return warehouses


def _normalize_item_codes(item_codes):

    if item_codes is None:
        return None

    if isinstance(item_codes, str):
        item_codes = [item_codes]

    item_codes = list(
        dict.fromkeys(item_codes)
    )

    if not item_codes:
        frappe.throw(
            "Item code filter cannot be empty."
        )

    return item_codes


def _build_active_conditions(columns):
    """
    Conditions for valid Stock Ledger Entry records.

    The database audit confirmed that active SLE records have
    is_cancelled = 0 (no NULL values in the audited dataset).
    Keeping the column bare allows MariaDB to use the relevant
    composite indexes instead of wrapping it in COALESCE().
    """

    conditions = []

    if "docstatus" in columns:
        conditions.append("docstatus = 1")

    if "is_cancelled" in columns:
        conditions.append("is_cancelled = 0")

    return conditions


def _build_dimension_filters(
    warehouses=None,
    item_codes=None,
):
    """
    Build parameterized warehouse and item filters.
    """

    conditions = []
    params = []

    if warehouses:
        placeholders = ", ".join(
            ["%s"] * len(warehouses)
        )

        conditions.append(
            "warehouse IN ({})".format(placeholders)
        )

        params.extend(warehouses)

    if item_codes:
        placeholders = ", ".join(
            ["%s"] * len(item_codes)
        )

        conditions.append(
            "item_code IN ({})".format(placeholders)
        )

        params.extend(item_codes)

    return conditions, params


# =========================================================
# STOCK LEDGER AUDIT
# =========================================================

def get_stock_ledger_audit(
    from_date,
    to_date,
    warehouses=None,
    sample_limit=20,
):
    """
    Read-only Stock Ledger Entry audit.

    Main statistics include active SLE records only.

    Status summary intentionally includes cancelled records
    so they remain visible for auditing.
    """

    from_date, to_date = _validate_date_range(
        from_date,
        to_date,
    )

    columns = _validate_ledger_fields()

    warehouses = _normalize_warehouses(
        warehouses
    )

    sample_limit = int(sample_limit)

    if sample_limit < 1 or sample_limit > 100:
        frappe.throw(
            "sample_limit must be between 1 and 100."
        )

    dimension_conditions, dimension_params = (
        _build_dimension_filters(
            warehouses=warehouses,
        )
    )

    base_conditions = [
        "posting_date BETWEEN %s AND %s"
    ]

    base_params = [
        from_date,
        to_date,
    ]

    base_conditions.extend(dimension_conditions)
    base_params.extend(dimension_params)

    base_where_clause = " AND ".join(
        base_conditions
    )

    active_conditions = _build_active_conditions(
        columns
    )

    active_where_clause = " AND ".join(
        base_conditions + active_conditions
    )

    # -----------------------------------------------------
    # 1. Status summary - includes cancelled records
    # -----------------------------------------------------

    status_summary = []

    if (
        "docstatus" in columns
        and "is_cancelled" in columns
    ):
        status_query = """
            SELECT
                docstatus,
                is_cancelled,
                COUNT(*) AS total_rows,
                MIN(posting_date) AS first_date,
                MAX(posting_date) AS last_date

            FROM `tabStock Ledger Entry`

            WHERE {where_clause}

            GROUP BY
                docstatus,
                is_cancelled

            ORDER BY
                docstatus,
                is_cancelled
        """.format(
            where_clause=base_where_clause
        )

        status_summary = frappe.db.sql(
            status_query,
            tuple(base_params),
            as_dict=True,
        )

    # -----------------------------------------------------
    # 2. Active warehouse-level statistics
    # -----------------------------------------------------

    warehouse_query = """
        SELECT
            warehouse,

            COUNT(*) AS ledger_rows,

            COUNT(DISTINCT item_code) AS unique_skus,

            SUM(
                CASE
                    WHEN actual_qty > 0 THEN 1
                    ELSE 0
                END
            ) AS incoming_rows,

            SUM(
                CASE
                    WHEN actual_qty < 0 THEN 1
                    ELSE 0
                END
            ) AS outgoing_rows,

            SUM(
                CASE
                    WHEN actual_qty = 0 THEN 1
                    ELSE 0
                END
            ) AS zero_movement_rows,

            SUM(
                CASE
                    WHEN item_code IS NULL
                    OR item_code = ''
                    THEN 1
                    ELSE 0
                END
            ) AS missing_item_rows,

            MIN(posting_date) AS first_posting_date,

            MAX(posting_date) AS last_posting_date

        FROM `tabStock Ledger Entry`

        WHERE {where_clause}

        GROUP BY warehouse

        ORDER BY warehouse
    """.format(
        where_clause=active_where_clause
    )

    warehouse_summary = frappe.db.sql(
        warehouse_query,
        tuple(base_params),
        as_dict=True,
    )

    # -----------------------------------------------------
    # 3. Active balance statistics
    # -----------------------------------------------------

    balance_summary = None

    if "qty_after_transaction" in columns:

        balance_query = """
            SELECT
                COUNT(*) AS total_rows,

                SUM(
                    CASE
                        WHEN qty_after_transaction IS NULL
                        THEN 1
                        ELSE 0
                    END
                ) AS missing_balance_rows,

                SUM(
                    CASE
                        WHEN qty_after_transaction < 0
                        THEN 1
                        ELSE 0
                    END
                ) AS negative_balance_rows

            FROM `tabStock Ledger Entry`

            WHERE {where_clause}
        """.format(
            where_clause=active_where_clause
        )

        balance_summary = frappe.db.sql(
            balance_query,
            tuple(base_params),
            as_dict=True,
        )[0]

    # -----------------------------------------------------
    # 4. Active sample records
    # -----------------------------------------------------

    sample_fields = [
        "name",
        "posting_date",
        "item_code",
        "warehouse",
        "actual_qty",
    ]

    optional_sample_fields = [
        "posting_time",
        "qty_after_transaction",
        "voucher_type",
        "voucher_no",
        "voucher_detail_no",
        "creation",
        "docstatus",
        "is_cancelled",
    ]

    for fieldname in optional_sample_fields:
        if fieldname in columns:
            sample_fields.append(fieldname)

    order_fields = [
        "posting_date",
    ]

    for fieldname in (
        "posting_time",
        "creation",
        "name",
    ):
        if fieldname in columns:
            order_fields.append(fieldname)

    sample_query = """
        SELECT
            {fields}

        FROM `tabStock Ledger Entry`

        WHERE {where_clause}

        ORDER BY {order_fields}

        LIMIT {limit}
    """.format(
        fields=", ".join(
            "`{}`".format(field)
            for field in sample_fields
        ),
        where_clause=active_where_clause,
        order_fields=", ".join(
            "`{}`".format(field)
            for field in order_fields
        ),
        limit=sample_limit,
    )

    samples = frappe.db.sql(
        sample_query,
        tuple(base_params),
        as_dict=True,
    )

    return {
        "from_date": from_date,
        "to_date": to_date,
        "warehouse_filter": warehouses,
        "warehouse_summary": warehouse_summary,
        "status_summary": status_summary,
        "balance_summary": balance_summary,
        "sample_records": samples,
        "sample_count": len(samples),
    }


# =========================================================
# DAILY STOCK BALANCE
# =========================================================

def _get_period_sle_rows(
    from_date,
    to_date,
    dimension_conditions,
    dimension_params,
):
    """Fetch active SLE rows inside the requested period only."""

    conditions = [
        "posting_date BETWEEN %s AND %s",
        "docstatus = 1",
        "is_cancelled = 0",
    ]
    conditions.extend(dimension_conditions)

    query = """
        SELECT
            name,
            posting_date,
            posting_time,
            creation,
            item_code,
            warehouse,
            actual_qty,
            qty_after_transaction,
            voucher_type,
            voucher_no
        FROM `tabStock Ledger Entry`
        WHERE {where_clause}
        ORDER BY
            warehouse,
            item_code,
            posting_date,
            posting_time,
            creation,
            name
    """.format(
        where_clause=" AND ".join(conditions)
    )

    params = [from_date, to_date]
    params.extend(dimension_params)

    return frappe.db.sql(
        query,
        tuple(params),
        as_dict=True,
    )


def _get_prior_sle_rows_batched(
    pairs,
    from_date,
    batch_size=200,
):
    """
    Fetch the latest active pre-period SLE for each item/warehouse pair.

    Pair lookups are grouped into batches to avoid one large correlated
    CTE over the complete set of period pairs.
    """

    prior_rows = {}

    if not pairs:
        return prior_rows

    for offset in range(0, len(pairs), batch_size):
        batch = pairs[offset:offset + batch_size]

        pair_selects = []
        params = []

        for index, pair in enumerate(batch):
            if index == 0:
                pair_selects.append(
                    "SELECT %s AS item_code, %s AS warehouse"
                )
            else:
                pair_selects.append(
                    "SELECT %s, %s"
                )

            params.append(pair[0])
            params.append(pair[1])

        query = """
            SELECT
                pair_rows.item_code,
                pair_rows.warehouse,
                prior_entry.name,
                prior_entry.posting_date,
                prior_entry.posting_time,
                prior_entry.creation,
                prior_entry.actual_qty,
                prior_entry.qty_after_transaction,
                prior_entry.voucher_type,
                prior_entry.voucher_no

            FROM (
                {pair_selects}
            ) AS pair_rows

            INNER JOIN `tabStock Ledger Entry` prior_entry
                ON prior_entry.name = (
                    SELECT candidate.name
                    FROM `tabStock Ledger Entry` candidate
                    WHERE
                        candidate.item_code = pair_rows.item_code
                        AND candidate.warehouse = pair_rows.warehouse
                        AND candidate.docstatus = 1
                        AND candidate.is_cancelled = 0
                        AND candidate.posting_date < %s
                    ORDER BY
                        candidate.posting_date DESC,
                        candidate.posting_time DESC,
                        candidate.creation DESC,
                        candidate.name DESC
                    LIMIT 1
                )
        """.format(
            pair_selects="\nUNION ALL\n".join(pair_selects)
        )

        params.append(from_date)

        rows = frappe.db.sql(
            query,
            tuple(params),
            as_dict=True,
        )

        for row in rows:
            prior_rows[(row.item_code, row.warehouse)] = row

    return prior_rows


def _new_daily_accumulator(
    posting_date,
    item_code,
    warehouse,
    opening_balance,
    opening_balance_source,
):
    return {
        "posting_date": posting_date,
        "item_code": item_code,
        "warehouse": warehouse,
        "opening_balance": opening_balance,
        "opening_balance_source": opening_balance_source,
        "incoming_qty": 0,
        "outgoing_qty": 0,
        "net_movement_qty": 0,
        "reconciliation_adjustment_qty": 0,
        "unexplained_adjustment_qty": 0,
        "closing_balance": None,
        "minimum_transaction_balance": None,
        "ledger_rows": 0,
        "zero_movement_rows": 0,
        "reconciliation_adjustment_rows": 0,
        "unexplained_adjustment_rows": 0,
        "unresolved_initial_reconciliation_rows": 0,
    }


def _finalize_daily_accumulator(accumulator):
    opening_balance = accumulator["opening_balance"]
    closing_balance = accumulator["closing_balance"]
    minimum_transaction_balance = accumulator[
        "minimum_transaction_balance"
    ]

    if opening_balance is None or closing_balance is None:
        minimum_balance = None
    elif minimum_transaction_balance is None:
        minimum_balance = opening_balance
    else:
        minimum_balance = min(
            opening_balance,
            minimum_transaction_balance,
        )

    if opening_balance is None or closing_balance is None:
        balance_difference = None
        is_reconciled = None
    else:
        balance_difference = closing_balance - (
            opening_balance
            + accumulator["net_movement_qty"]
            + accumulator["reconciliation_adjustment_qty"]
            + accumulator["unexplained_adjustment_qty"]
        )

        is_reconciled = (
            1
            if abs(balance_difference) < BALANCE_TOLERANCE
            else 0
        )

    if minimum_balance is None:
        stockout_flag = None
        negative_stock_flag = None
        stockout_status = "UNKNOWN"
    else:
        stockout_flag = (
            1 if minimum_balance <= BALANCE_TOLERANCE else 0
        )
        negative_stock_flag = (
            1 if minimum_balance < -BALANCE_TOLERANCE else 0
        )

        if minimum_balance < -BALANCE_TOLERANCE:
            stockout_status = "NEGATIVE_STOCK"
        elif minimum_balance <= BALANCE_TOLERANCE:
            stockout_status = "STOCKOUT"
        else:
            stockout_status = "AVAILABLE"

    return frappe._dict({
        "posting_date": accumulator["posting_date"],
        "item_code": accumulator["item_code"],
        "warehouse": accumulator["warehouse"],
        "opening_balance": opening_balance,
        "incoming_qty": accumulator["incoming_qty"],
        "outgoing_qty": accumulator["outgoing_qty"],
        "net_movement_qty": accumulator["net_movement_qty"],
        "reconciliation_adjustment_qty": accumulator[
            "reconciliation_adjustment_qty"
        ],
        "unexplained_adjustment_qty": accumulator[
            "unexplained_adjustment_qty"
        ],
        "closing_balance": closing_balance,
        "minimum_balance": minimum_balance,
        "stockout_flag": stockout_flag,
        "negative_stock_flag": negative_stock_flag,
        "stockout_status": stockout_status,
        "ledger_rows": accumulator["ledger_rows"],
        "zero_movement_rows": accumulator["zero_movement_rows"],
        "reconciliation_adjustment_rows": accumulator[
            "reconciliation_adjustment_rows"
        ],
        "unexplained_adjustment_rows": accumulator[
            "unexplained_adjustment_rows"
        ],
        "unresolved_initial_reconciliation_rows": accumulator[
            "unresolved_initial_reconciliation_rows"
        ],
        "opening_balance_source": accumulator[
            "opening_balance_source"
        ],
        "balance_difference": balance_difference,
        "is_reconciled": is_reconciled,
    })


def _build_daily_rows_for_pair(
    item_code,
    warehouse,
    period_rows,
    prior_row,
    from_date,
):
    """Reconstruct daily balances for one item/warehouse pair."""

    output = []

    has_prior_row = prior_row is not None
    previous_balance = (
        prior_row.qty_after_transaction
        if has_prior_row
        else None
    )
    previous_posting_date = (
        prior_row.posting_date
        if has_prior_row
        else None
    )

    current_day = None
    accumulator = None

    for row_index, row in enumerate(period_rows):
        is_first_ledger_row = (
            not has_prior_row and row_index == 0
        )

        transaction_previous_balance = previous_balance
        transaction_previous_posting_date = previous_posting_date

        if row.posting_date != current_day:
            if accumulator is not None:
                output.append(
                    _finalize_daily_accumulator(accumulator)
                )

            current_day = row.posting_date

            if transaction_previous_balance is not None:
                opening_balance = transaction_previous_balance
                opening_balance_source = (
                    "PRE_PERIOD_LEDGER"
                    if transaction_previous_posting_date < from_date
                    else "PREVIOUS_MOVEMENT_DAY"
                )
            elif (
                is_first_ledger_row
                and (row.voucher_type or "")
                    != "Stock Reconciliation"
            ):
                if (
                    row.qty_after_transaction is not None
                    and row.actual_qty is not None
                ):
                    opening_balance = (
                        row.qty_after_transaction - row.actual_qty
                    )
                else:
                    opening_balance = None
                opening_balance_source = "FIRST_LEDGER_DERIVED"
            else:
                opening_balance = None
                opening_balance_source = "MISSING"

            accumulator = _new_daily_accumulator(
                posting_date=current_day,
                item_code=item_code,
                warehouse=warehouse,
                opening_balance=opening_balance,
                opening_balance_source=opening_balance_source,
            )

        actual_qty = row.actual_qty
        qty_after_transaction = row.qty_after_transaction
        voucher_type = row.voucher_type or ""

        if actual_qty is not None:
            if actual_qty > 0:
                accumulator["incoming_qty"] += actual_qty
            elif actual_qty < 0:
                accumulator["outgoing_qty"] += abs(actual_qty)

            accumulator["net_movement_qty"] += actual_qty

            if actual_qty == 0:
                accumulator["zero_movement_rows"] += 1

        transaction_adjustment = None
        if (
            transaction_previous_balance is not None
            and qty_after_transaction is not None
            and actual_qty is not None
        ):
            transaction_adjustment = (
                qty_after_transaction
                - transaction_previous_balance
                - actual_qty
            )

        if voucher_type == "Stock Reconciliation":
            if transaction_previous_balance is not None:
                if transaction_adjustment is not None:
                    accumulator[
                        "reconciliation_adjustment_qty"
                    ] += transaction_adjustment

                    if abs(transaction_adjustment) > BALANCE_TOLERANCE:
                        accumulator[
                            "reconciliation_adjustment_rows"
                        ] += 1
            else:
                accumulator[
                    "unresolved_initial_reconciliation_rows"
                ] += 1
        else:
            if (
                transaction_previous_balance is not None
                and transaction_adjustment is not None
            ):
                accumulator[
                    "unexplained_adjustment_qty"
                ] += transaction_adjustment

                if abs(transaction_adjustment) > BALANCE_TOLERANCE:
                    accumulator[
                        "unexplained_adjustment_rows"
                    ] += 1

        accumulator["ledger_rows"] += 1

        if qty_after_transaction is not None:
            current_minimum = accumulator[
                "minimum_transaction_balance"
            ]
            if (
                current_minimum is None
                or qty_after_transaction < current_minimum
            ):
                accumulator[
                    "minimum_transaction_balance"
                ] = qty_after_transaction

        accumulator["closing_balance"] = qty_after_transaction

        previous_balance = qty_after_transaction
        previous_posting_date = row.posting_date

    if accumulator is not None:
        output.append(
            _finalize_daily_accumulator(accumulator)
        )

    return output


def get_daily_stock_balance(
    from_date,
    to_date,
    warehouses=None,
    item_codes=None,
):
    """
    Reconstruct daily stock balance and intraday availability
    from active Stock Ledger Entry records.

    Grain:
        Posting Date x Item Code x Warehouse

    Output includes:
        opening_balance
        incoming_qty
        outgoing_qty
        net_movement_qty
        reconciliation_adjustment_qty
        unexplained_adjustment_qty
        closing_balance
        minimum_balance
        stockout_flag
        negative_stock_flag
        stockout_status

    Performance strategy:
        - Fetch only active SLE movements inside the requested period.
        - Fetch one latest pre-period SLE per pair in batches of 200.
        - Reconstruct intraday and daily balances in Python in ledger order.
        - Do not process the complete historical SLE table with window functions.

    Balance semantics remain compatible with the previous SQL implementation:
        - Prior snapshot is the opening balance when available.
        - First-ever non-reconciliation SLE can derive its opening balance.
        - First-ever Stock Reconciliation without a prior snapshot is UNKNOWN.
        - Minimum balance includes opening and all intraday snapshots.
        - Reconciliation and unexplained adjustments remain separate.

    Only active SLE records are included. Source ERPNext records are
    never modified. Dates without SLE movements are not generated.
    """

    from_date, to_date = _validate_date_range(
        from_date,
        to_date,
    )

    columns = _validate_ledger_fields()
    _validate_balance_fields(columns)

    warehouses = _normalize_warehouses(warehouses)
    item_codes = _normalize_item_codes(item_codes)

    dimension_conditions, dimension_params = (
        _build_dimension_filters(
            warehouses=warehouses,
            item_codes=item_codes,
        )
    )

    period_rows = _get_period_sle_rows(
        from_date=from_date,
        to_date=to_date,
        dimension_conditions=dimension_conditions,
        dimension_params=dimension_params,
    )

    if not period_rows:
        return []

    rows_by_pair = {}
    pairs = []

    for row in period_rows:
        pair = (row.item_code, row.warehouse)

        if pair not in rows_by_pair:
            rows_by_pair[pair] = []
            pairs.append(pair)

        rows_by_pair[pair].append(row)

    prior_rows = _get_prior_sle_rows_batched(
        pairs=pairs,
        from_date=from_date,
        batch_size=200,
    )

    result = []

    for pair in pairs:
        pair_rows = _build_daily_rows_for_pair(
            item_code=pair[0],
            warehouse=pair[1],
            period_rows=rows_by_pair[pair],
            prior_row=prior_rows.get(pair),
            from_date=from_date,
        )
        result.extend(pair_rows)

    result.sort(
        key=lambda row: (
            row.warehouse or "",
            row.item_code or "",
            row.posting_date,
        )
    )

    return result


# =========================================================
# DAILY STOCK BALANCE SUMMARY
# =========================================================

def get_daily_stock_balance_summary(dataset):
    """
    Summarize daily balance reconstruction quality.

    Quantities are intentionally not summed across SKUs
    because stock UOMs may differ.
    """

    summary = {
        "total_rows": 0,
        "unique_skus": 0,
        "unique_warehouses": 0,

        "reconciled_rows": 0,
        "mismatched_rows": 0,

        "missing_opening_rows": 0,
        "missing_closing_rows": 0,

        "derived_opening_rows": 0,
        "previous_ledger_opening_rows": 0,

        "reconciliation_adjustment_rows": 0,
        "unexplained_adjustment_rows": 0,
        "unresolved_initial_reconciliation_rows": 0,

        "available_rows": 0,
        "stockout_rows": 0,
        "negative_stock_rows": 0,
        "unknown_availability_rows": 0,

        "stockout_status_counts": {},

        "opening_balance_sources": {},
    }

    sku_set = set()
    warehouse_set = set()

    for row in dataset:

        summary["total_rows"] += 1

        if row.get("item_code"):
            sku_set.add(row["item_code"])

        if row.get("warehouse"):
            warehouse_set.add(row["warehouse"])

        if row.get("is_reconciled") == 1:
            summary["reconciled_rows"] += 1

        elif row.get("is_reconciled") == 0:
            summary["mismatched_rows"] += 1

        if row.get("opening_balance") is None:
            summary["missing_opening_rows"] += 1

        if row.get("closing_balance") is None:
            summary["missing_closing_rows"] += 1

        source = row.get(
            "opening_balance_source",
            "UNKNOWN",
        )

        summary["opening_balance_sources"][source] = (
            summary["opening_balance_sources"].get(
                source,
                0,
            ) + 1
        )

        if source == "FIRST_LEDGER_DERIVED":
            summary["derived_opening_rows"] += 1

        elif source in (
            "PRE_PERIOD_LEDGER",
            "PREVIOUS_MOVEMENT_DAY",
        ):
            summary["previous_ledger_opening_rows"] += 1

        summary["reconciliation_adjustment_rows"] += (
            row.get("reconciliation_adjustment_rows") or 0
        )

        summary["unexplained_adjustment_rows"] += (
            row.get("unexplained_adjustment_rows") or 0
        )

        summary["unresolved_initial_reconciliation_rows"] += (
            row.get("unresolved_initial_reconciliation_rows") or 0
        )

        status = row.get("stockout_status") or "UNKNOWN"

        summary["stockout_status_counts"][status] = (
            summary["stockout_status_counts"].get(status, 0) + 1
        )

        if status == "AVAILABLE":
            summary["available_rows"] += 1
        elif status == "STOCKOUT":
            summary["stockout_rows"] += 1
        elif status == "NEGATIVE_STOCK":
            summary["stockout_rows"] += 1
            summary["negative_stock_rows"] += 1
        else:
            summary["unknown_availability_rows"] += 1

    summary["unique_skus"] = len(sku_set)
    summary["unique_warehouses"] = len(warehouse_set)

    return summary
