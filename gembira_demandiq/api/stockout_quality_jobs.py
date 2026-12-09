import json
import os
import time
import uuid

import frappe

from frappe.utils import now_datetime

from gembira_demandiq.api.phase2_dashboard import (
    PAGE_LENGTH_DEFAULT,
    _base_response,
    _filter_rows,
    _normalize_dates,
    _paginate,
    _filter_column_values,
    _validate_access,
)
from gembira_demandiq.repositories.stockout_quality import (
    get_stockout_quality_profiles,
    get_stockout_quality_summary,
)


JOB_TTL_SECONDS = 3600
JOB_TIMEOUT_SECONDS = 900
JOB_DIRECTORY = "demandiq_stock_quality_jobs"


def _job_cache_key(job_id):
    return "demandiq:stock_quality:job:{}".format(job_id)


def _normalize_job_id(job_id):
    try:
        return str(uuid.UUID(str(job_id)))
    except (ValueError, TypeError, AttributeError):
        frappe.throw("Job ID tidak valid.")


def _get_job_metadata(job_id):
    return frappe.cache().get_value(
        _job_cache_key(job_id),
        expires=True,
    )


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
    path = frappe.get_site_path(
        "private",
        "files",
        JOB_DIRECTORY,
    )

    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _cleanup_old_job_files(directory):
    """Remove job files older than the result retention period."""
    cutoff = time.time() - JOB_TTL_SECONDS

    try:
        for filename in os.listdir(directory):
            if not (
                filename.endswith(".json")
                or filename.endswith(".tmp")
            ):
                continue

            path = os.path.join(directory, filename)

            try:
                if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)
            except OSError:
                frappe.log_error(
                    frappe.get_traceback(),
                    "DemandIQ Stock Quality Job File Cleanup",
                )

    except OSError:
        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stock Quality Job Directory Cleanup",
        )


def _write_job_result(job_id, profiles, summary):
    directory = _get_job_directory()
    _cleanup_old_job_files(directory)

    filename = "{}.json".format(job_id)
    final_path = os.path.join(directory, filename)
    temporary_path = final_path + ".tmp"

    payload = {
        "profiles": profiles,
        "summary": summary,
    }

    try:
        with open(temporary_path, "w", encoding="utf-8") as result_file:
            result_file.write(frappe.as_json(payload, indent=0))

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
    # Never accept a path supplied directly by the API caller.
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


@frappe.whitelist()
def start_stockout_quality_job(
    from_date=None,
    to_date=None,
    warehouse=None,
):
    """Create an asynchronous Stock Quality calculation job."""
    _validate_access()

    from_date, to_date = _normalize_dates(from_date, to_date)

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
            "gembira_demandiq.api.stockout_quality_jobs.process_stockout_quality_job",
            queue="long",
            timeout=JOB_TIMEOUT_SECONDS,
            job_id="demandiq_stock_quality_{}".format(job_id),
            enqueue_after_commit=True,
            stockout_job_id=job_id,
        )

    except Exception:
        metadata["status"] = "failed"
        metadata["error"] = "Gagal memasukkan analisis ke antrean."
        _save_job_metadata(job_id, metadata)

        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stock Quality Enqueue Failed",
        )

        frappe.throw(
            "Gagal memulai analisis Stock Quality. Silakan coba kembali."
        )

    return {
        "job_id": job_id,
        "status": "queued",
    }


def process_stockout_quality_job(stockout_job_id):
    """Background worker: calculate and persist Stock Quality profiles."""
    job_id = _normalize_job_id(stockout_job_id)
    metadata = _get_job_metadata(job_id)

    if not metadata:
        return

    try:
        metadata["status"] = "running"
        metadata["error"] = None
        _save_job_metadata(job_id, metadata)

        profiles = get_stockout_quality_profiles(
            from_date=metadata["from_date"],
            to_date=metadata["to_date"],
            categories=("RETAIL",),
            warehouse=metadata.get("warehouse") or None,
        )

        summary = get_stockout_quality_summary(profiles)

        result_filename = _write_job_result(
            job_id,
            profiles,
            summary,
        )

        # Do not overwrite a job whose metadata has expired.
        current_metadata = _get_job_metadata(job_id)

        if not current_metadata:
            return

        current_metadata["status"] = "completed"
        current_metadata["result_file"] = result_filename
        current_metadata["error"] = None

        _save_job_metadata(job_id, current_metadata)

    except Exception:
        metadata = _get_job_metadata(job_id)

        if metadata:
            metadata["status"] = "failed"
            metadata["error"] = (
                "Terjadi kesalahan saat menghitung Stock Quality."
            )
            _save_job_metadata(job_id, metadata)

        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stock Quality Background Job Failed",
        )

        raise


@frappe.whitelist()
def get_stockout_quality_job_status(job_id):
    """Return the status of a Stock Quality job."""
    _validate_access()

    job_id, metadata = _get_owned_job(job_id)

    return {
        "job_id": job_id,
        "status": metadata.get("status"),
        "error": metadata.get("error"),
        "created_at": metadata.get("created_at"),
        "updated_at": metadata.get("updated_at"),
    }


@frappe.whitelist()
def get_stockout_quality_job_result(
    job_id,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    column_filters=None,
    page=1,
    page_length=PAGE_LENGTH_DEFAULT,
):
    """Return a paginated result from a completed Stock Quality job."""
    _validate_access()

    job_id, metadata = _get_owned_job(job_id)

    status = metadata.get("status")

    if status != "completed":
        return {
            "job_id": job_id,
            "status": status,
            "error": metadata.get("error"),
        }

    payload = _read_job_result(metadata.get("result_file"))

    profiles = payload.get("profiles") or []
    summary = payload.get("summary") or {}

    filtered = _filter_rows(
        profiles,
        item_code=item_code,
        item_name=item_name,
        warehouse_filter=warehouse_filter,
    )
    filtered = _filter_column_values(filtered, column_filters)

    filtered.sort(
        key=lambda row: (
            row.get("stockout_rate") is not None,
            row.get("stockout_rate") or -1,
        ),
        reverse=True,
    )

    table = _paginate(
        filtered,
        page,
        page_length,
    )

    return _base_response(
        metadata["from_date"],
        metadata["to_date"],
        metadata.get("warehouse"),
        table,
        {
            "total_profiles": summary.get("total_profiles", 0),
            "unique_skus": summary.get("unique_skus", 0),
            "unique_warehouses": summary.get("unique_warehouses", 0),
            "available_days": summary.get("available_days", 0),
            "stockout_days": summary.get("stockout_days", 0),
            "negative_stock_days": summary.get("negative_stock_days", 0),
            "stockout_exposure_days": summary.get(
                "stockout_exposure_days", 0
            ),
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
