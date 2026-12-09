import json
import os
import time
import uuid
from decimal import Decimal

import frappe

from frappe.utils import getdate, now_datetime

from gembira_demandiq.api.phase2_dashboard import (
    PAGE_LENGTH_DEFAULT,
    PAGE_LENGTH_MAX,
    _base_response,
    _filter_column_values,
    _get_item_names,
    _get_retail_warehouses,
    _normalize_dates,
    _validate_access,
)
from gembira_demandiq.repositories.stock_availability import (
    get_stock_availability_ordered_pairs,
    get_stock_availability_page,
    get_stock_availability_summary_sparse,
    prepare_stock_availability_context,
)


JOB_TTL_SECONDS = 3600
JOB_TIMEOUT_SECONDS = 900
JOB_DIRECTORY = "demandiq_stock_availability_jobs"


def _job_cache_key(job_id):
    return "demandiq:stock_availability:job:{}".format(job_id)


def _normalize_job_id(job_id):
    try:
        return str(uuid.UUID(str(job_id)))
    except (ValueError, TypeError, AttributeError):
        frappe.throw("Job ID tidak valid.")


def _get_job_metadata(job_id):
    return frappe.cache().get_value(_job_cache_key(job_id), expires=True)


def _save_job_metadata(job_id, metadata):
    metadata["updated_at"] = str(now_datetime())
    frappe.cache().set_value(
        _job_cache_key(job_id),
        metadata,
        expires_in_sec=JOB_TTL_SECONDS,
    )


def _get_owned_job(job_id):
    job_id = _normalize_job_id(job_id)
    metadata = _get_job_metadata(job_id)

    if not metadata:
        frappe.throw(
            "Job tidak ditemukan atau masa penyimpanannya sudah berakhir."
        )

    if metadata.get("owner") != frappe.session.user:
        frappe.throw(
            "Anda tidak memiliki akses ke job ini.",
            frappe.PermissionError,
        )

    return job_id, metadata


def _get_job_directory():
    path = frappe.get_site_path("private", "files", JOB_DIRECTORY)
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _cleanup_old_job_files(directory):
    cutoff = time.time() - JOB_TTL_SECONDS

    try:
        for filename in os.listdir(directory):
            if not (filename.endswith(".json") or filename.endswith(".tmp")):
                continue

            path = os.path.join(directory, filename)
            try:
                if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)
            except OSError:
                frappe.log_error(
                    frappe.get_traceback(),
                    "DemandIQ Stock Availability Job File Cleanup",
                )
    except OSError:
        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stock Availability Job Directory Cleanup",
        )


def _encode_json_value(value):
    """Preserve Decimal precision while converting nested values to JSON."""
    if isinstance(value, Decimal):
        return {"__demandiq_decimal__": str(value)}
    if isinstance(value, dict):
        return {key: _encode_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_encode_json_value(item) for item in value]
    return value


def _decode_json_value(value):
    """Restore Decimal values encoded by _encode_json_value()."""
    if isinstance(value, dict):
        if set(value) == {"__demandiq_decimal__"}:
            return Decimal(value["__demandiq_decimal__"])
        return {key: _decode_json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decode_json_value(item) for item in value]
    return value


def _serialize_context(context):
    """Convert tuple-keyed sparse context maps into a JSON-safe structure."""
    prior_records = []
    for (item_code, warehouse), prior in context["prior_map"].items():
        prior_data = dict(prior or {})
        if prior_data.get("prior_posting_date"):
            prior_data["prior_posting_date"] = str(
                prior_data["prior_posting_date"]
            )

        prior_records.append({
            "item_code": item_code,
            "warehouse": warehouse,
            "data": _encode_json_value(prior_data),
        })

    movement_records = []
    for (item_code, warehouse), movements in context[
        "movements_by_pair"
    ].items():
        movement_data = []
        for movement in movements or []:
            row = dict(movement)
            if row.get("posting_date"):
                row["posting_date"] = str(row["posting_date"])
            movement_data.append(_encode_json_value(row))

        movement_records.append({
            "item_code": item_code,
            "warehouse": warehouse,
            "movements": movement_data,
        })

    return {
        "from_date": str(context["from_date"]),
        "to_date": str(context["to_date"]),
        "pairs": [
            [item_code, warehouse]
            for item_code, warehouse in context["pairs"]
        ],
        "prior_records": prior_records,
        "movement_records": movement_records,
        "warehouses": context.get("warehouses"),
        "item_codes": context.get("item_codes"),
    }


def _deserialize_context(payload):
    """Restore the data structures expected by the sparse repository."""
    pairs = [
        (record[0], record[1])
        for record in payload.get("pairs", [])
    ]

    prior_map = {}
    for record in payload.get("prior_records", []):
        pair_key = (record["item_code"], record["warehouse"])
        prior = _decode_json_value(dict(record.get("data") or {}))
        if prior.get("prior_posting_date"):
            prior["prior_posting_date"] = getdate(
                prior["prior_posting_date"]
            )
        prior_map[pair_key] = prior

    movements_by_pair = {}
    movement_dates_by_pair = {}

    for record in payload.get("movement_records", []):
        pair_key = (record["item_code"], record["warehouse"])
        movements = []

        for source_row in record.get("movements", []):
            movement = _decode_json_value(dict(source_row))
            if movement.get("posting_date"):
                movement["posting_date"] = getdate(
                    movement["posting_date"]
                )
            movements.append(movement)

        movements_by_pair[pair_key] = movements
        movement_dates_by_pair[pair_key] = [
            movement["posting_date"]
            for movement in movements
        ]

    return {
        "from_date": getdate(payload["from_date"]),
        "to_date": getdate(payload["to_date"]),
        "pairs": pairs,
        "prior_map": prior_map,
        "movements_by_pair": movements_by_pair,
        "movement_dates_by_pair": movement_dates_by_pair,
        "warehouses": payload.get("warehouses"),
        "item_codes": payload.get("item_codes"),
    }


def _write_job_result(job_id, context, summary):
    directory = _get_job_directory()
    _cleanup_old_job_files(directory)

    filename = "{}.json".format(job_id)
    final_path = os.path.join(directory, filename)
    temporary_path = final_path + ".tmp"

    payload = {
        "context": _serialize_context(context),
        "summary": summary,
    }

    try:
        with open(temporary_path, "w", encoding="utf-8") as result_file:
            result_file.write(frappe.as_json(payload, indent=0))

        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, final_path)
    except Exception:
        try:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)
        except OSError:
            pass
        raise

    return filename


def _read_job_result(filename):
    if not filename or os.path.basename(filename) != filename:
        frappe.throw("Referensi hasil job tidak valid.")

    if not filename.endswith(".json"):
        frappe.throw("Format hasil job tidak valid.")

    path = os.path.join(_get_job_directory(), filename)
    if not os.path.isfile(path):
        frappe.throw(
            "Hasil job sudah tidak tersedia. Silakan jalankan analisis ulang."
        )

    with open(path, "r", encoding="utf-8") as result_file:
        return json.load(result_file)


def _build_availability_response(
    metadata,
    context,
    summary,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    column_filters=None,
    page=1,
    page_length=PAGE_LENGTH_DEFAULT,
):
    try:
        page = max(int(page or 1), 1)
        page_length = int(page_length or PAGE_LENGTH_DEFAULT)
    except (TypeError, ValueError):
        frappe.throw("Parameter halaman tidak valid.")

    page_length = min(max(page_length, 1), PAGE_LENGTH_MAX)

    item_code_filter = (item_code or "").strip().lower()
    item_name_filter = (item_name or "").strip().lower()
    warehouse_text_filter = (warehouse_filter or "").strip().lower()

    # Table filters affect candidate pairs only. KPI stays unfiltered.
    filtered_pairs = get_stock_availability_ordered_pairs(context)
    code_warehouse_filtered_pairs = []

    for pair_key in filtered_pairs:
        code, pair_warehouse = pair_key

        if item_code_filter and item_code_filter not in str(code or "").lower():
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

    from_date = context["from_date"]
    to_date = context["to_date"]
    total_days = (to_date - from_date).days + 1
    total_rows = len(selected_pairs) * total_days
    total_pages = (
        (total_rows + page_length - 1) // page_length
        if total_rows
        else 0
    )

    requested_page = page
    page = min(page, total_pages) if total_pages else 1
    offset = (page - 1) * page_length

    # Reads the persisted sparse context; never reruns Stock Ledger Entry analysis.
    if isinstance(column_filters, str):
        try:
            column_filters = json.loads(column_filters)
        except (TypeError, ValueError):
            frappe.throw("Filter kolom tidak valid.")

    if column_filters:
        # Additional column filters (date, balances, status, ledger count) must
        # be applied before pagination. Scan the serialized context in bounded
        # chunks so memory usage is limited to the matching rows.
        chunk_size = max(page_length, 500)
        matched_count = 0
        rows = []
        total_source_rows = len(selected_pairs) * total_days
        requested_start = (requested_page - 1) * page_length
        requested_end = requested_start + page_length
        for scan_offset in range(0, total_source_rows, chunk_size):
            chunk = get_stock_availability_page(
                context=context,
                offset=scan_offset,
                page_length=min(chunk_size, total_source_rows - scan_offset),
                pairs=selected_pairs,
            )
            chunk_item_names = _get_item_names(chunk)
            if not item_names:
                item_names = chunk_item_names
            enriched = [
                {**row, "item_name": chunk_item_names.get(row.get("item_code")) or row.get("item_code") or ""}
                for row in chunk
            ]
            matched_chunk = _filter_column_values(enriched, column_filters)
            chunk_start = matched_count
            chunk_end = chunk_start + len(matched_chunk)
            if chunk_end > requested_start and chunk_start < requested_end:
                local_start = max(0, requested_start - chunk_start)
                local_end = min(len(matched_chunk), requested_end - chunk_start)
                rows.extend(matched_chunk[local_start:local_end])
            matched_count = chunk_end

        total_rows = matched_count
        total_pages = (total_rows + page_length - 1) // page_length if total_rows else 0
        page = min(requested_page, total_pages) if total_pages else 1
        if page != requested_page:
            requested_start = (page - 1) * page_length
            requested_end = requested_start + page_length
            # The page was clamped after filtering; rescan only to collect the
            # corrected page while keeping the same exact filtered row count.
            rows = []
            matched_count = 0
            for scan_offset in range(0, total_source_rows, chunk_size):
                chunk = get_stock_availability_page(
                    context=context,
                    offset=scan_offset,
                    page_length=min(chunk_size, total_source_rows - scan_offset),
                    pairs=selected_pairs,
                )
                chunk_names = _get_item_names(chunk)
                enriched = [
                    {**row, "item_name": chunk_names.get(row.get("item_code")) or row.get("item_code") or ""}
                    for row in chunk
                ]
                matched_chunk = _filter_column_values(enriched, column_filters)
                chunk_start = matched_count
                chunk_end = chunk_start + len(matched_chunk)
                if chunk_end > requested_start and chunk_start < requested_end:
                    local_start = max(0, requested_start - chunk_start)
                    local_end = min(len(matched_chunk), requested_end - chunk_start)
                    rows.extend(matched_chunk[local_start:local_end])
                matched_count = chunk_end
    else:
        rows = get_stock_availability_page(
            context=context,
            offset=offset,
            page_length=page_length,
            pairs=selected_pairs,
        )
        if not item_names:
            item_names = _get_item_names(rows)

    table = {
        "rows": [
            {
                **row,
                "item_name": item_names.get(row.get("item_code")) or row.get("item_name") or row.get("item_code") or "",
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
        metadata.get("warehouse") or "",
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
def start_stock_availability_job(
    from_date=None,
    to_date=None,
    warehouse=None,
):
    """Queue one sparse Stock Availability calculation."""
    _validate_access()
    from_date, to_date = _normalize_dates(from_date, to_date)

    # Validate the selected warehouse before creating the job.
    _get_retail_warehouses(warehouse or None)

    job_id = str(uuid.uuid4())
    metadata = {
        "job_id": job_id,
        "owner": frappe.session.user,
        "status": "queued",
        "from_date": str(from_date),
        "to_date": str(to_date),
        "warehouse": warehouse or "",
        "result_file": None,
        "error": None,
        "created_at": str(now_datetime()),
        "updated_at": str(now_datetime()),
    }
    _save_job_metadata(job_id, metadata)

    try:
        frappe.enqueue(
            "gembira_demandiq.api.stock_availability_jobs.process_stock_availability_job",
            queue="long",
            timeout=JOB_TIMEOUT_SECONDS,
            job_id="demandiq_stock_availability_{}".format(job_id),
            enqueue_after_commit=True,
            availability_job_id=job_id,
        )
    except Exception:
        metadata["status"] = "failed"
        metadata["error"] = "Gagal memasukkan analisis ke antrean."
        _save_job_metadata(job_id, metadata)
        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stock Availability Enqueue Failed",
        )
        frappe.throw(
            "Gagal memulai analisis Stock Availability. Silakan coba kembali."
        )

    return {
        "job_id": job_id,
        "status": "queued",
    }


def process_stock_availability_job(availability_job_id):
    """Worker: build and persist one sparse context plus its summary."""
    job_id = _normalize_job_id(availability_job_id)
    metadata = _get_job_metadata(job_id)

    if not metadata:
        return

    try:
        metadata["status"] = "running"
        metadata["error"] = None
        _save_job_metadata(job_id, metadata)

        warehouses = _get_retail_warehouses(
            metadata.get("warehouse") or None
        )

        context = prepare_stock_availability_context(
            from_date=getdate(metadata["from_date"]),
            to_date=getdate(metadata["to_date"]),
            warehouses=warehouses,
        )
        summary = get_stock_availability_summary_sparse(context)

        result_filename = _write_job_result(job_id, context, summary)

        current_metadata = _get_job_metadata(job_id)
        if not current_metadata:
            return

        current_metadata["status"] = "completed"
        current_metadata["result_file"] = result_filename
        current_metadata["error"] = None
        _save_job_metadata(job_id, current_metadata)

    except Exception:
        current_metadata = _get_job_metadata(job_id)
        if current_metadata:
            current_metadata["status"] = "failed"
            current_metadata["error"] = (
                "Terjadi kesalahan saat menghitung Stock Availability."
            )
            _save_job_metadata(job_id, current_metadata)

        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stock Availability Background Job Failed",
        )
        raise


@frappe.whitelist()
def get_stock_availability_job_status(job_id):
    _validate_access()
    _, metadata = _get_owned_job(job_id)

    return {
        "job_id": metadata.get("job_id"),
        "status": metadata.get("status") or "unknown",
        "error": metadata.get("error"),
        "updated_at": metadata.get("updated_at"),
    }


@frappe.whitelist()
def get_stock_availability_job_result(
    job_id,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    column_filters=None,
    page=1,
    page_length=PAGE_LENGTH_DEFAULT,
):
    _validate_access()
    _, metadata = _get_owned_job(job_id)

    if metadata.get("status") != "completed":
        frappe.throw("Hasil Stock Availability belum selesai dihitung.")

    payload = _read_job_result(metadata.get("result_file"))
    context = _deserialize_context(payload["context"])

    return _build_availability_response(
        metadata=metadata,
        context=context,
        summary=payload.get("summary") or {},
        item_code=item_code,
        item_name=item_name,
        warehouse_filter=warehouse_filter,
        column_filters=column_filters,
        page=page,
        page_length=page_length,
    )
