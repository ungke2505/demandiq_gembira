#/home/gembira/frappe-bench/apps/gembira_demandiq/gembira_demandiq/repositories/stock_availability.py
import frappe
from datetime import timedelta
from bisect import bisect_right
from frappe.utils import getdate


DOCTYPENAME = "Stock Ledger Entry"
ITEM_DOCTYPE = "Item"
SALES_INVOICE_DOCTYPE = "Sales Invoice"
SALES_INVOICE_ITEM_DOCTYPE = "Sales Invoice Item"

BALANCE_TOLERANCE = 0.000001
OPENING_LOOKUP_BATCH_SIZE = 200


def _validate_date_range(from_date, to_date):
    if not from_date or not to_date:
        frappe.throw("Both from_date and to_date are required.")

    from_date = getdate(from_date)
    to_date = getdate(to_date)

    if from_date > to_date:
        frappe.throw("from_date cannot be later than to_date.")

    return from_date, to_date


def _normalize_filter(values, label):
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


def _build_dimension_filters(alias, warehouses=None, item_codes=None):
    conditions = []
    params = []

    if warehouses:
        placeholders = ", ".join(["%s"] * len(warehouses))
        conditions.append(
            "{}.warehouse IN ({})".format(alias, placeholders)
        )
        params.extend(warehouses)

    if item_codes:
        placeholders = ", ".join(["%s"] * len(item_codes))
        conditions.append(
            "{}.item_code IN ({})".format(alias, placeholders)
        )
        params.extend(item_codes)

    return conditions, params


def _get_demand_pairs(from_date, to_date, warehouses=None, item_codes=None):
    """
    Return enabled stock-item/warehouse pairs with submitted Sales Invoice
    demand during the requested period.

    Sales Invoice Item is used as the demand source, including POS invoices
    and invoices with update_stock disabled. Returns remain candidate demand
    events but are not used to calculate stock movement.
    """
    dimension_conditions, dimension_params = _build_dimension_filters(
        alias="sii",
        warehouses=warehouses,
        item_codes=item_codes,
    )

    conditions = [
        "si.docstatus = 1",
        "si.posting_date BETWEEN %s AND %s",
        "sii.item_code IS NOT NULL",
        "sii.item_code <> ''",
        "sii.warehouse IS NOT NULL",
        "sii.warehouse <> ''",
        "item.disabled = 0",
        "item.is_stock_item = 1",
    ]
    conditions.extend(dimension_conditions)

    query = """
        SELECT DISTINCT
            sii.item_code,
            sii.warehouse
        FROM `tabSales Invoice Item` sii
        INNER JOIN `tabSales Invoice` si
            ON si.name = sii.parent
        INNER JOIN `tabItem` item
            ON item.name = sii.item_code
        WHERE {where_clause}
    """.format(where_clause=" AND ".join(conditions))

    params = [from_date, to_date]
    params.extend(dimension_params)

    return frappe.db.sql(query, tuple(params), as_dict=True)


def _get_period_ledger_rows(
    from_date,
    to_date,
    warehouses=None,
    item_codes=None,
):
    """
    Fetch only active SLE transactions inside the requested date range.

    This intentionally avoids running window functions over all historical
    SLE rows. Opening balances are retrieved separately for candidate pairs.
    """
    dimension_conditions, dimension_params = _build_dimension_filters(
        alias="sle",
        warehouses=warehouses,
        item_codes=item_codes,
    )

    conditions = [
        "sle.posting_date BETWEEN %s AND %s",
        "sle.docstatus = 1",
        "sle.is_cancelled = 0",
        "sle.item_code IS NOT NULL",
        "sle.item_code <> ''",
        "sle.warehouse IS NOT NULL",
        "sle.warehouse <> ''",
        "item.disabled = 0",
        "item.is_stock_item = 1",
    ]
    conditions.extend(dimension_conditions)

    query = """
        SELECT
            sle.posting_date,
            sle.item_code,
            sle.warehouse,
            sle.actual_qty,
            sle.qty_after_transaction,
            sle.voucher_type
        FROM `tabStock Ledger Entry` sle
        FORCE INDEX (`sle_item_warehouse_postdate_filter`)
        STRAIGHT_JOIN `tabItem` item
            ON item.name = sle.item_code
        WHERE {where_clause}
        ORDER BY
            sle.item_code,
            sle.warehouse,
            sle.posting_date,
            sle.posting_time,
            sle.creation,
            sle.name
    """.format(where_clause=" AND ".join(conditions))

    params = [from_date, to_date]
    params.extend(dimension_params)

    return frappe.db.sql(
        query,
        tuple(params),
        as_dict=True,
        as_iterator=True,
    )


def _build_candidate_pairs(demand_pairs, period_ledger_rows):
    pairs = set()

    for row in demand_pairs:
        item_code = row.get("item_code")
        warehouse = row.get("warehouse")

        if item_code and warehouse:
            pairs.add((item_code, warehouse))

    for row in period_ledger_rows:
        item_code = row.get("item_code")
        warehouse = row.get("warehouse")

        if item_code and warehouse:
            pairs.add((item_code, warehouse))

    return sorted(pairs, key=lambda pair: (pair[1], pair[0]))


def _get_prior_balances(pairs, from_date):
    """
    Fetch the latest active pre-period SLE snapshot for candidate pairs.

    Lookups are batched to avoid one database round-trip per pair. The
    item_warehouse index can serve the equality lookup on each pair; the
    latest row is then selected by the established ledger ordering.
    """
    if not pairs:
        return {}

    prior_map = {}

    for offset in range(0, len(pairs), OPENING_LOOKUP_BATCH_SIZE):
        batch = pairs[offset:offset + OPENING_LOOKUP_BATCH_SIZE]

        pair_selects = []
        params = []

        for index, (item_code, warehouse) in enumerate(batch):
            if index == 0:
                pair_selects.append(
                    "SELECT %s AS item_code, %s AS warehouse"
                )
            else:
                pair_selects.append("SELECT %s, %s")

            params.extend([item_code, warehouse])

        pairs_sql = "\nUNION ALL\n".join(pair_selects)

        query = """
            SELECT
                pairs.item_code,
                pairs.warehouse,
                prior.name AS prior_ledger_name,
                prior.posting_date AS prior_posting_date,
                prior.qty_after_transaction AS prior_closing_balance
            FROM (
                {pairs_sql}
            ) pairs
            LEFT JOIN `tabStock Ledger Entry` prior
                ON prior.name = (
                    SELECT candidate.name
                    FROM `tabStock Ledger Entry` candidate
                    WHERE candidate.item_code = pairs.item_code
                      AND candidate.warehouse = pairs.warehouse
                      AND candidate.posting_date < %s
                      AND candidate.docstatus = 1
                      AND candidate.is_cancelled = 0
                    ORDER BY
                        candidate.posting_date DESC,
                        candidate.posting_time DESC,
                        candidate.creation DESC,
                        candidate.name DESC
                    LIMIT 1
                )
        """.format(pairs_sql=pairs_sql)

        params.append(from_date)

        rows = frappe.db.sql(query, tuple(params), as_dict=True)

        for row in rows:
            key = (row["item_code"], row["warehouse"])
            prior_map[key] = row

    return prior_map


def _classify_availability(minimum_balance):
    if minimum_balance is None:
        return {
            "stockout_flag": None,
            "negative_stock_flag": None,
            "availability_status": "UNKNOWN",
        }

    if minimum_balance < -BALANCE_TOLERANCE:
        return {
            "stockout_flag": 1,
            "negative_stock_flag": 1,
            "availability_status": "NEGATIVE_STOCK",
        }

    if minimum_balance <= BALANCE_TOLERANCE:
        return {
            "stockout_flag": 1,
            "negative_stock_flag": 0,
            "availability_status": "STOCKOUT",
        }

    return {
        "stockout_flag": 0,
        "negative_stock_flag": 0,
        "availability_status": "AVAILABLE",
    }


def _new_daily_accumulator(
    posting_date,
    opening_balance,
    opening_balance_source,
):
    return {
        "posting_date": posting_date,
        "opening_balance": opening_balance,
        "opening_balance_source": opening_balance_source,
        "incoming_qty": 0,
        "outgoing_qty": 0,
        "net_movement_qty": 0,
        "reconciliation_adjustment_qty": 0,
        "unexplained_adjustment_qty": 0,
        "ledger_rows": 0,
        "zero_movement_rows": 0,
        "reconciliation_adjustment_rows": 0,
        "unexplained_adjustment_rows": 0,
        "unresolved_initial_reconciliation_rows": 0,
        "transaction_balances": [],
        "closing_balance": None,
    }


def _finalize_daily_accumulator(accumulator):
    opening_balance = accumulator["opening_balance"]
    closing_balance = accumulator["closing_balance"]
    transaction_balances = accumulator["transaction_balances"]

    if opening_balance is None or closing_balance is None:
        minimum_balance = None
    else:
        minimum_balance = opening_balance

        for balance in transaction_balances:
            if balance is not None and balance < minimum_balance:
                minimum_balance = balance

    if opening_balance is None or closing_balance is None:
        balance_difference = None
        is_reconciled = None
    else:
        expected_closing = (
            opening_balance
            + accumulator["net_movement_qty"]
            + accumulator["reconciliation_adjustment_qty"]
            + accumulator["unexplained_adjustment_qty"]
        )
        balance_difference = closing_balance - expected_closing
        is_reconciled = (
            1
            if abs(balance_difference) < BALANCE_TOLERANCE
            else 0
        )

    result = {
        "posting_date": accumulator["posting_date"],
        "opening_balance": opening_balance,
        "incoming_qty": accumulator["incoming_qty"],
        "outgoing_qty": accumulator["outgoing_qty"],
        "net_movement_qty": accumulator["net_movement_qty"],
        "reconciliation_adjustment_qty": (
            accumulator["reconciliation_adjustment_qty"]
        ),
        "unexplained_adjustment_qty": (
            accumulator["unexplained_adjustment_qty"]
        ),
        "closing_balance": closing_balance,
        "minimum_balance": minimum_balance,
        "ledger_rows": accumulator["ledger_rows"],
        "zero_movement_rows": accumulator["zero_movement_rows"],
        "reconciliation_adjustment_rows": (
            accumulator["reconciliation_adjustment_rows"]
        ),
        "unexplained_adjustment_rows": (
            accumulator["unexplained_adjustment_rows"]
        ),
        "unresolved_initial_reconciliation_rows": (
            accumulator["unresolved_initial_reconciliation_rows"]
        ),
        "opening_balance_source": (
            accumulator["opening_balance_source"]
        ),
        "balance_difference": balance_difference,
        "is_reconciled": is_reconciled,
    }

    availability = _classify_availability(minimum_balance)
    result.update({
        "stockout_flag": availability["stockout_flag"],
        "negative_stock_flag": availability["negative_stock_flag"],
        "stockout_status": availability["availability_status"],
    })

    return result


def _build_daily_movements(period_ledger_rows, prior_map, from_date):
    """
    Reconstruct daily balances from period transactions plus one prior
    snapshot per candidate pair.

    This mirrors get_daily_stock_balance() reconstruction rules without
    loading all historical SLE rows into window functions.
    """
    movements_by_pair = {}

    current_pair = None
    current_day = None
    accumulator = None

    previous_balance = None
    previous_posting_date = None
    has_previous_record = False

    def flush_current_day():
        if current_pair is None or accumulator is None:
            return

        finalized = _finalize_daily_accumulator(accumulator)
        movements_by_pair.setdefault(current_pair, []).append(finalized)

    for row in period_ledger_rows:
        pair_key = (row["item_code"], row["warehouse"])
        posting_date = getdate(row["posting_date"])

        if pair_key != current_pair:
            flush_current_day()

            current_pair = pair_key
            current_day = None
            accumulator = None

            prior = prior_map.get(pair_key) or {}
            has_previous_record = bool(prior.get("prior_ledger_name"))

            previous_balance = (
                prior.get("prior_closing_balance")
                if has_previous_record
                else None
            )
            previous_posting_date = (
                getdate(prior["prior_posting_date"])
                if has_previous_record and prior.get("prior_posting_date")
                else None
            )

        if posting_date != current_day:
            flush_current_day()
            current_day = posting_date

            if previous_balance is not None:
                opening_balance = previous_balance

                if (
                    previous_posting_date is not None
                    and previous_posting_date < from_date
                ):
                    opening_source = "PRE_PERIOD_LEDGER"
                else:
                    opening_source = "PREVIOUS_MOVEMENT_DAY"

            elif not has_previous_record:
                if (
                    row.get("voucher_type") != "Stock Reconciliation"
                    and row.get("qty_after_transaction") is not None
                    and row.get("actual_qty") is not None
                ):
                    opening_balance = (
                        row["qty_after_transaction"] - row["actual_qty"]
                    )
                    opening_source = "FIRST_LEDGER_DERIVED"
                else:
                    opening_balance = None
                    opening_source = "MISSING"
            else:
                opening_balance = None
                opening_source = "MISSING"

            accumulator = _new_daily_accumulator(
                posting_date=posting_date,
                opening_balance=opening_balance,
                opening_balance_source=opening_source,
            )

        actual_qty = row.get("actual_qty") or 0
        transaction_balance = row.get("qty_after_transaction")
        voucher_type = row.get("voucher_type") or ""

        accumulator["ledger_rows"] += 1
        accumulator["net_movement_qty"] += actual_qty

        if actual_qty > 0:
            accumulator["incoming_qty"] += actual_qty
        elif actual_qty < 0:
            accumulator["outgoing_qty"] += abs(actual_qty)
        else:
            accumulator["zero_movement_rows"] += 1

        transaction_adjustment = None

        if (
            previous_balance is not None
            and transaction_balance is not None
        ):
            transaction_adjustment = (
                transaction_balance
                - previous_balance
                - actual_qty
            )

        if voucher_type == "Stock Reconciliation":
            if previous_balance is None:
                accumulator[
                    "unresolved_initial_reconciliation_rows"
                ] += 1
            elif transaction_adjustment is not None:
                accumulator["reconciliation_adjustment_qty"] += (
                    transaction_adjustment
                )

                if abs(transaction_adjustment) > BALANCE_TOLERANCE:
                    accumulator["reconciliation_adjustment_rows"] += 1
        else:
            if (
                previous_balance is not None
                and transaction_adjustment is not None
            ):
                accumulator["unexplained_adjustment_qty"] += (
                    transaction_adjustment
                )

                if abs(transaction_adjustment) > BALANCE_TOLERANCE:
                    accumulator["unexplained_adjustment_rows"] += 1

        accumulator["transaction_balances"].append(
            transaction_balance
        )
        accumulator["closing_balance"] = transaction_balance

        # The current SLE snapshot becomes the previous snapshot for the
        # next transaction, including when this transaction is a first-ever
        # Stock Reconciliation.
        previous_balance = transaction_balance
        previous_posting_date = posting_date
        has_previous_record = True

    flush_current_day()

    return movements_by_pair


def get_stock_availability_dataset(
    from_date,
    to_date,
    warehouses=None,
    item_codes=None,
):
    """
    Build a daily stock-availability calendar for demand-relevant pairs.

    Grain:
        Posting Date x Item Code x Warehouse

    Candidate pairs are the union of:
        1. Enabled stock-item/warehouse pairs with submitted Sales Invoice
           demand during the requested period.
        2. Enabled stock-item/warehouse pairs with active SLE movement
           during the requested period.

    This scope is designed for demand availability/stockout analysis.
    It does not attempt to list every warehouse balance for items that had
    neither demand nor SLE movement during the period.

    Period SLE rows are streamed twice using the same date-range query:
    first to discover candidate pairs, then to build daily movements.
    Opening balances are fetched separately in batches using the latest active
    pre-period SLE snapshot for each candidate pair.

    Days before a pair's first-ever in-period SLE remain UNKNOWN. A first
    non-Stock-Reconciliation SLE may establish that day's opening balance
    using qty_after_transaction - actual_qty. A first Stock Reconciliation
    cannot establish its opening balance.

    Only enabled stock items and active SLE records are included.
    Source ERPNext records are read-only.
    """
    from_date, to_date = _validate_date_range(from_date, to_date)

    warehouses = _normalize_filter(warehouses, "Warehouse")
    item_codes = _normalize_filter(item_codes, "Item code")

    demand_pairs = _get_demand_pairs(
        from_date=from_date,
        to_date=to_date,
        warehouses=warehouses,
        item_codes=item_codes,
    )

    # Pass 1: stream period SLE rows to discover candidate item/warehouse pairs.
    # The iterator is consumed here and is not retained in memory.
    candidate_ledger_rows = _get_period_ledger_rows(
        from_date=from_date,
        to_date=to_date,
        warehouses=warehouses,
        item_codes=item_codes,
    )

    pairs = _build_candidate_pairs(
        demand_pairs=demand_pairs,
        period_ledger_rows=candidate_ledger_rows,
    )

    if not pairs:
        return []

    prior_map = _get_prior_balances(
        pairs=pairs,
        from_date=from_date,
    )

    # Pass 2: query the same ordered SLE range again and stream it directly
    # into the daily accumulator. Do not materialize raw SLE rows as a list.
    daily_ledger_rows = _get_period_ledger_rows(
        from_date=from_date,
        to_date=to_date,
        warehouses=warehouses,
        item_codes=item_codes,
    )

    movements_by_pair = _build_daily_movements(
        period_ledger_rows=daily_ledger_rows,
        prior_map=prior_map,
        from_date=from_date,
    )

    calendar_days = []
    current_date = from_date

    while current_date <= to_date:
        calendar_days.append(current_date)
        current_date += timedelta(days=1)

    dataset = []

    for item_code, warehouse in pairs:
        pair_key = (item_code, warehouse)
        pair_movements = movements_by_pair.get(pair_key, [])

        movement_map = {
            getdate(movement["posting_date"]): movement
            for movement in pair_movements
        }

        prior = prior_map.get(pair_key) or {}
        prior_exists = bool(prior.get("prior_ledger_name"))
        prior_balance = (
            prior.get("prior_closing_balance")
            if prior_exists
            else None
        )

        current_balance = prior_balance
        initial_source = (
            "PRE_PERIOD_LEDGER"
            if prior_exists and prior_balance is not None
            else "UNKNOWN"
        )

        for posting_date in calendar_days:
            movement = movement_map.get(posting_date)

            if movement is not None:
                opening_balance = movement.get("opening_balance")
                minimum_balance = movement.get("minimum_balance")
                closing_balance = movement.get("closing_balance")

                availability = _classify_availability(minimum_balance)

                row = {
                    "posting_date": posting_date,
                    "item_code": item_code,
                    "warehouse": warehouse,

                    "opening_balance": opening_balance,
                    "incoming_qty": movement.get("incoming_qty") or 0,
                    "outgoing_qty": movement.get("outgoing_qty") or 0,
                    "net_movement_qty": (
                        movement.get("net_movement_qty") or 0
                    ),

                    "reconciliation_adjustment_qty": (
                        movement.get("reconciliation_adjustment_qty") or 0
                    ),
                    "unexplained_adjustment_qty": (
                        movement.get("unexplained_adjustment_qty") or 0
                    ),

                    "minimum_balance": minimum_balance,
                    "closing_balance": closing_balance,

                    "stockout_flag": availability["stockout_flag"],
                    "negative_stock_flag": (
                        availability["negative_stock_flag"]
                    ),
                    "availability_status": (
                        availability["availability_status"]
                    ),

                    "has_ledger_movement": 1,
                    "ledger_rows": movement.get("ledger_rows") or 0,
                    "opening_balance_source": (
                        movement.get("opening_balance_source") or "UNKNOWN"
                    ),
                    "availability_source": "DAILY_LEDGER",

                    "is_reconciled": movement.get("is_reconciled"),
                    "balance_difference": movement.get("balance_difference"),
                    "reconciliation_adjustment_rows": (
                        movement.get("reconciliation_adjustment_rows") or 0
                    ),
                    "unexplained_adjustment_rows": (
                        movement.get("unexplained_adjustment_rows") or 0
                    ),
                    "unresolved_initial_reconciliation_rows": (
                        movement.get(
                            "unresolved_initial_reconciliation_rows"
                        ) or 0
                    ),
                }

                current_balance = closing_balance
                initial_source = (
                    "CARRIED_FORWARD"
                    if closing_balance is not None
                    else "UNKNOWN"
                )

            else:
                opening_balance = current_balance
                closing_balance = current_balance
                minimum_balance = current_balance

                availability = _classify_availability(minimum_balance)

                row = {
                    "posting_date": posting_date,
                    "item_code": item_code,
                    "warehouse": warehouse,

                    "opening_balance": opening_balance,
                    "incoming_qty": 0,
                    "outgoing_qty": 0,
                    "net_movement_qty": 0,

                    "reconciliation_adjustment_qty": 0,
                    "unexplained_adjustment_qty": 0,

                    "minimum_balance": minimum_balance,
                    "closing_balance": closing_balance,

                    "stockout_flag": availability["stockout_flag"],
                    "negative_stock_flag": (
                        availability["negative_stock_flag"]
                    ),
                    "availability_status": (
                        availability["availability_status"]
                    ),

                    "has_ledger_movement": 0,
                    "ledger_rows": 0,
                    "opening_balance_source": (
                        initial_source
                        if posting_date == from_date
                        else "CARRIED_FORWARD"
                    ),
                    "availability_source": (
                        "CARRIED_FORWARD"
                        if current_balance is not None
                        else "UNKNOWN"
                    ),

                    "is_reconciled": None,
                    "balance_difference": None,
                    "reconciliation_adjustment_rows": 0,
                    "unexplained_adjustment_rows": 0,
                    "unresolved_initial_reconciliation_rows": 0,
                }

            dataset.append(row)

    return dataset


def get_stock_availability_summary(dataset):
    """
    Summarize daily availability coverage and status.

    Quantities are deliberately not summed across SKUs because stock
    UOMs may differ between items.
    """
    summary = {
        "total_rows": 0,
        "unique_skus": 0,
        "unique_warehouses": 0,
        "calendar_days": 0,

        "movement_rows": 0,
        "carried_forward_rows": 0,

        "available_rows": 0,
        "stockout_rows": 0,
        "negative_stock_rows": 0,
        "unknown_rows": 0,

        "availability_status_counts": {},
        "availability_source_counts": {},
    }

    sku_set = set()
    warehouse_set = set()
    date_set = set()

    for row in dataset:
        summary["total_rows"] += 1

        if row.get("item_code"):
            sku_set.add(row["item_code"])

        if row.get("warehouse"):
            warehouse_set.add(row["warehouse"])

        if row.get("posting_date"):
            date_set.add(getdate(row["posting_date"]))

        if row.get("has_ledger_movement"):
            summary["movement_rows"] += 1
        else:
            summary["carried_forward_rows"] += 1

        status = row.get("availability_status") or "UNKNOWN"
        summary["availability_status_counts"][status] = (
            summary["availability_status_counts"].get(status, 0) + 1
        )

        if status == "AVAILABLE":
            summary["available_rows"] += 1
        elif status == "STOCKOUT":
            summary["stockout_rows"] += 1
        elif status == "NEGATIVE_STOCK":
            summary["stockout_rows"] += 1
            summary["negative_stock_rows"] += 1
        else:
            summary["unknown_rows"] += 1

        source = row.get("availability_source") or "UNKNOWN"
        summary["availability_source_counts"][source] = (
            summary["availability_source_counts"].get(source, 0) + 1
        )

    summary["unique_skus"] = len(sku_set)
    summary["unique_warehouses"] = len(warehouse_set)
    summary["calendar_days"] = len(date_set)

    return summary


# ---------------------------------------------------------------------------
# Sparse stock-availability dataset
# ---------------------------------------------------------------------------
#
# The legacy dataset above intentionally remains available as a regression
# oracle. The sparse path stores only one record per item/warehouse movement
# day. Carry-forward rows are derived when a summary or page is requested.


def prepare_stock_availability_context(
    from_date,
    to_date,
    warehouses=None,
    item_codes=None,
):
    """
    Prepare the sparse source context for one dashboard request.

    The context contains:
        - candidate item/warehouse pairs,
        - the latest pre-period SLE snapshot for each pair,
        - aggregated daily movement records only.

    No carry-forward calendar rows are materialized here.
    """
    from_date, to_date = _validate_date_range(from_date, to_date)

    warehouses = _normalize_filter(warehouses, "Warehouse")
    item_codes = _normalize_filter(item_codes, "Item code")

    demand_pairs = _get_demand_pairs(
        from_date=from_date,
        to_date=to_date,
        warehouses=warehouses,
        item_codes=item_codes,
    )

    # Pass 1 discovers candidate pairs. The SLE result is streamed and not
    # retained after candidate-pair discovery.
    candidate_ledger_rows = _get_period_ledger_rows(
        from_date=from_date,
        to_date=to_date,
        warehouses=warehouses,
        item_codes=item_codes,
    )

    pairs = _build_candidate_pairs(
        demand_pairs=demand_pairs,
        period_ledger_rows=candidate_ledger_rows,
    )

    if not pairs:
        return {
            "from_date": from_date,
            "to_date": to_date,
            "pairs": [],
            "prior_map": {},
            "movements_by_pair": {},
            "movement_dates_by_pair": {},
            "warehouses": warehouses,
            "item_codes": item_codes,
        }

    prior_map = _get_prior_balances(
        pairs=pairs,
        from_date=from_date,
    )

    # Pass 2 rebuilds daily movements from the same ordered SLE range.
    # Only movement days are retained; no calendar-day expansion occurs.
    period_ledger_rows = _get_period_ledger_rows(
        from_date=from_date,
        to_date=to_date,
        warehouses=warehouses,
        item_codes=item_codes,
    )

    movements_by_pair = _build_daily_movements(
        period_ledger_rows=period_ledger_rows,
        prior_map=prior_map,
        from_date=from_date,
    )

    movement_dates_by_pair = {
        pair_key: [
            getdate(movement["posting_date"])
            for movement in movements
        ]
        for pair_key, movements in movements_by_pair.items()
    }

    return {
        "from_date": from_date,
        "to_date": to_date,
        "pairs": pairs,
        "prior_map": prior_map,
        "movements_by_pair": movements_by_pair,
        "movement_dates_by_pair": movement_dates_by_pair,
        "warehouses": warehouses,
        "item_codes": item_codes,
    }


def _sparse_pair_prior_balance(context, pair_key):
    prior = context["prior_map"].get(pair_key) or {}
    prior_exists = bool(prior.get("prior_ledger_name"))

    prior_balance = (
        prior.get("prior_closing_balance")
        if prior_exists
        else None
    )

    return prior_exists, prior_balance


def _build_sparse_movement_row(
    posting_date,
    item_code,
    warehouse,
    movement,
):
    availability = _classify_availability(
        movement.get("minimum_balance")
    )

    return {
        "posting_date": posting_date,
        "item_code": item_code,
        "warehouse": warehouse,

        "opening_balance": movement.get("opening_balance"),
        "incoming_qty": movement.get("incoming_qty") or 0,
        "outgoing_qty": movement.get("outgoing_qty") or 0,
        "net_movement_qty": movement.get("net_movement_qty") or 0,

        "reconciliation_adjustment_qty": (
            movement.get("reconciliation_adjustment_qty") or 0
        ),
        "unexplained_adjustment_qty": (
            movement.get("unexplained_adjustment_qty") or 0
        ),

        "minimum_balance": movement.get("minimum_balance"),
        "closing_balance": movement.get("closing_balance"),

        "stockout_flag": availability["stockout_flag"],
        "negative_stock_flag": availability["negative_stock_flag"],
        "availability_status": availability["availability_status"],

        "has_ledger_movement": 1,
        "ledger_rows": movement.get("ledger_rows") or 0,
        "opening_balance_source": (
            movement.get("opening_balance_source") or "UNKNOWN"
        ),
        "availability_source": "DAILY_LEDGER",

        "is_reconciled": movement.get("is_reconciled"),
        "balance_difference": movement.get("balance_difference"),
        "reconciliation_adjustment_rows": (
            movement.get("reconciliation_adjustment_rows") or 0
        ),
        "unexplained_adjustment_rows": (
            movement.get("unexplained_adjustment_rows") or 0
        ),
        "unresolved_initial_reconciliation_rows": (
            movement.get("unresolved_initial_reconciliation_rows") or 0
        ),
    }


def _build_sparse_carry_row(
    posting_date,
    item_code,
    warehouse,
    current_balance,
    initial_opening_source,
    from_date,
):
    availability = _classify_availability(current_balance)

    return {
        "posting_date": posting_date,
        "item_code": item_code,
        "warehouse": warehouse,

        "opening_balance": current_balance,
        "incoming_qty": 0,
        "outgoing_qty": 0,
        "net_movement_qty": 0,

        "reconciliation_adjustment_qty": 0,
        "unexplained_adjustment_qty": 0,

        "minimum_balance": current_balance,
        "closing_balance": current_balance,

        "stockout_flag": availability["stockout_flag"],
        "negative_stock_flag": availability["negative_stock_flag"],
        "availability_status": availability["availability_status"],

        "has_ledger_movement": 0,
        "ledger_rows": 0,
        "opening_balance_source": (
            initial_opening_source
            if posting_date == from_date
            else "CARRIED_FORWARD"
        ),
        "availability_source": (
            "CARRIED_FORWARD"
            if current_balance is not None
            else "UNKNOWN"
        ),

        "is_reconciled": None,
        "balance_difference": None,
        "reconciliation_adjustment_rows": 0,
        "unexplained_adjustment_rows": 0,
        "unresolved_initial_reconciliation_rows": 0,
    }


def _get_sparse_pair_day_row(context, pair_key, posting_date):
    """
    Build one logical daily row for a pair/date without expanding other days.
    """
    item_code, warehouse = pair_key
    movements = context["movements_by_pair"].get(pair_key) or []
    movement_dates = context["movement_dates_by_pair"].get(pair_key) or []

    movement_index = bisect_right(movement_dates, posting_date) - 1

    if (
        movement_index >= 0
        and movement_dates[movement_index] == posting_date
    ):
        movement = movements[movement_index]
        return _build_sparse_movement_row(
            posting_date=posting_date,
            item_code=item_code,
            warehouse=warehouse,
            movement=movement,
        )

    if movement_index >= 0:
        current_balance = movements[movement_index].get("closing_balance")
    else:
        _, current_balance = _sparse_pair_prior_balance(
            context,
            pair_key,
        )

    prior_exists, prior_balance = _sparse_pair_prior_balance(
        context,
        pair_key,
    )

    initial_opening_source = (
        "PRE_PERIOD_LEDGER"
        if prior_exists and prior_balance is not None
        else "UNKNOWN"
    )

    return _build_sparse_carry_row(
        posting_date=posting_date,
        item_code=item_code,
        warehouse=warehouse,
        current_balance=current_balance,
        initial_opening_source=initial_opening_source,
        from_date=context["from_date"],
    )


def iter_stock_availability_rows(context, pairs=None):
    """
    Lazily yield daily rows in dashboard order:

        posting_date DESC, warehouse DESC, item_code DESC

    This generator is intended for exports, downstream calculations, and
    small-period regression tests. Dashboard pagination should use
    get_stock_availability_page() instead.
    """
    from_date = context["from_date"]
    to_date = context["to_date"]

    selected_pairs = (
        list(context["pairs"])
        if pairs is None
        else list(pairs)
    )
    selected_pairs.sort(
        key=lambda pair: (pair[1], pair[0]),
        reverse=True,
    )

    posting_date = to_date

    while posting_date >= from_date:
        for pair_key in selected_pairs:
            yield _get_sparse_pair_day_row(
                context=context,
                pair_key=pair_key,
                posting_date=posting_date,
            )

        posting_date -= timedelta(days=1)


def get_stock_availability_page(
    context,
    offset=0,
    page_length=50,
    pairs=None,
):
    """
    Return only the requested page of daily rows.

    Pair filters should be applied to `pairs` by the API before calling this
    function. Summary calculation remains based on the unfiltered context.
    """
    try:
        offset = int(offset or 0)
        page_length = int(page_length or 0)
    except (TypeError, ValueError):
        frappe.throw("offset and page_length must be integers.")

    if offset < 0:
        frappe.throw("offset cannot be negative.")

    if page_length < 0:
        frappe.throw("page_length cannot be negative.")

    if page_length == 0:
        return []

    selected_pairs = (
        list(context["pairs"])
        if pairs is None
        else list(pairs)
    )
    selected_pairs.sort(
        key=lambda pair: (pair[1], pair[0]),
        reverse=True,
    )

    total_pairs = len(selected_pairs)
    if not total_pairs:
        return []

    total_days = (
        context["to_date"] - context["from_date"]
    ).days + 1
    total_rows = total_days * total_pairs

    if offset >= total_rows:
        return []

    stop = min(offset + page_length, total_rows)
    result = []

    for row_index in range(offset, stop):
        day_index, pair_index = divmod(row_index, total_pairs)
        posting_date = context["to_date"] - timedelta(days=day_index)
        pair_key = selected_pairs[pair_index]

        result.append(
            _get_sparse_pair_day_row(
                context=context,
                pair_key=pair_key,
                posting_date=posting_date,
            )
        )

    return result


def _increment_summary_status(summary, status, count=1):
    status = status or "UNKNOWN"
    counts = summary["availability_status_counts"]
    counts[status] = counts.get(status, 0) + count

    if status == "AVAILABLE":
        summary["available_rows"] += count
    elif status == "STOCKOUT":
        summary["stockout_rows"] += count
    elif status == "NEGATIVE_STOCK":
        summary["stockout_rows"] += count
        summary["negative_stock_rows"] += count
    else:
        summary["unknown_rows"] += count


def _increment_summary_source(summary, source, count=1):
    source = source or "UNKNOWN"
    counts = summary["availability_source_counts"]
    counts[source] = counts.get(source, 0) + count


def _add_sparse_gap(summary, gap_days, balance):
    """
    Add a run of carry-forward days to summary counters without creating rows.
    """
    if gap_days <= 0:
        return

    availability = _classify_availability(balance)
    status = availability["availability_status"]
    source = "CARRIED_FORWARD" if balance is not None else "UNKNOWN"

    summary["carried_forward_rows"] += gap_days
    _increment_summary_status(summary, status, gap_days)
    _increment_summary_source(summary, source, gap_days)


def _summarize_sparse_pair(
    summary,
    movements,
    prior_balance,
    from_date,
    to_date,
):
    """
    Summarize one pair by counting movement days and carry-forward intervals.
    """
    cursor_date = from_date
    current_balance = prior_balance

    for movement in movements:
        movement_date = getdate(movement["posting_date"])

        # Days before this movement carry the prior closing balance.
        gap_days = (movement_date - cursor_date).days
        _add_sparse_gap(
            summary=summary,
            gap_days=gap_days,
            balance=current_balance,
        )

        # The movement day is classified using its intraday minimum balance,
        # exactly as in the legacy daily dataset.
        status = movement.get("stockout_status") or "UNKNOWN"
        summary["movement_rows"] += 1
        _increment_summary_status(summary, status)
        _increment_summary_source(summary, "DAILY_LEDGER")

        current_balance = movement.get("closing_balance")
        cursor_date = movement_date + timedelta(days=1)

    # Remaining days after the final movement carry its closing balance.
    trailing_gap_days = (to_date - cursor_date).days + 1
    _add_sparse_gap(
        summary=summary,
        gap_days=trailing_gap_days,
        balance=current_balance,
    )


def get_stock_availability_summary_sparse(context):
    """
    Summarize the full logical daily dataset without materializing daily rows.

    Quantities are deliberately not summed across SKUs because stock UOMs
    may differ between items.
    """
    pairs = context["pairs"]
    from_date = context["from_date"]
    to_date = context["to_date"]

    summary = {
        "total_rows": 0,
        "unique_skus": 0,
        "unique_warehouses": 0,
        "calendar_days": 0,

        "movement_rows": 0,
        "carried_forward_rows": 0,

        "available_rows": 0,
        "stockout_rows": 0,
        "negative_stock_rows": 0,
        "unknown_rows": 0,

        "availability_status_counts": {},
        "availability_source_counts": {},
    }

    if not pairs:
        return summary

    calendar_days = (to_date - from_date).days + 1
    summary["unique_skus"] = len({
        item_code for item_code, _ in pairs
    })
    summary["unique_warehouses"] = len({
        warehouse for _, warehouse in pairs
    })
    summary["calendar_days"] = calendar_days
    summary["total_rows"] = len(pairs) * calendar_days

    for pair_key in pairs:
        _, prior_balance = _sparse_pair_prior_balance(
            context,
            pair_key,
        )

        _summarize_sparse_pair(
            summary=summary,
            movements=context["movements_by_pair"].get(pair_key) or [],
            prior_balance=prior_balance,
            from_date=from_date,
            to_date=to_date,
        )

    # Catch malformed movement streams rather than silently returning a
    # summary whose row counts do not match the logical daily dataset.
    expected_carried_rows = (
        summary["total_rows"] - summary["movement_rows"]
    )
    if summary["carried_forward_rows"] != expected_carried_rows:
        frappe.throw(
            "Sparse stock availability summary row-count mismatch."
        )

    return summary


def get_stock_availability_ordered_pairs(context):
    """
    Return candidate pairs in dashboard table order:
    warehouse DESC, item_code DESC.
    """
    return sorted(
        context["pairs"],
        key=lambda pair: (pair[1], pair[0]),
        reverse=True,
    )
