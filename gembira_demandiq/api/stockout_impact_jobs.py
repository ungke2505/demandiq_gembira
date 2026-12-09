import json
import os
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

from gembira_demandiq.repositories.stockout_impact import (
    get_stockout_impact_profiles,
    get_stockout_impact_summary,
)


JOB_TTL_SECONDS = 3600
JOB_TIMEOUT_SECONDS = 900
JOB_DIRECTORY = "demandiq_stock_impact_jobs"


# =========================================================
# JOB METADATA
# =========================================================

def _job_cache_key(job_id):
    return f"demandiq:stockout_impact_job:{job_id}"


def _normalize_job_id(job_id):
    try:
        return str(uuid.UUID(str(job_id)))
    except (ValueError, TypeError, AttributeError):
        frappe.throw("Invalid Stockout Impact Job ID.")


def _get_job_metadata(job_id):
    return frappe.cache().get_value(_job_cache_key(job_id))


def _save_job_metadata(metadata):
    frappe.cache().set_value(
        _job_cache_key(metadata["job_id"]),
        metadata,
        expires_in_sec=JOB_TTL_SECONDS,
    )


def _get_owned_job(job_id):
    job_id = _normalize_job_id(job_id)
    metadata = _get_job_metadata(job_id)

    if not metadata:
        frappe.throw("Stockout Impact Job tidak ditemukan atau sudah kedaluwarsa.")

    if metadata.get("owner") != frappe.session.user:
        frappe.throw(
            "Anda tidak memiliki akses ke Stockout Impact Job ini.",
            frappe.PermissionError,
        )

    return metadata


# =========================================================
# RESULT FILE
# =========================================================

def _get_job_directory():
    directory = frappe.get_site_path(
        "private",
        "files",
        JOB_DIRECTORY,
    )

    os.makedirs(directory, mode=0o700, exist_ok=True)

    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass

    return directory


def _write_job_result(job_id, profiles, summary):
    directory = _get_job_directory()

    filename = f"{job_id}.json"
    final_path = os.path.join(directory, filename)
    temporary_path = f"{final_path}.tmp"

    payload = {
        "profiles": profiles,
        "summary": summary,
    }

    try:
        content = frappe.as_json(payload, indent=0)

        with open(temporary_path, "w", encoding="utf-8") as result_file:
            result_file.write(content)
            result_file.flush()
            os.fsync(result_file.fileno())

        try:
            os.chmod(temporary_path, 0o600)
        except OSError:
            pass

        os.replace(temporary_path, final_path)

        try:
            os.chmod(final_path, 0o600)
        except OSError:
            pass

        return filename

    finally:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)


def _read_job_result(filename):
    if not filename or os.path.basename(filename) != filename:
        frappe.throw("Invalid Stockout Impact result file.")

    directory = _get_job_directory()
    filepath = os.path.join(directory, filename)

    if not os.path.isfile(filepath):
        frappe.throw("Stockout Impact result file tidak ditemukan.")

    with open(filepath, "r", encoding="utf-8") as result_file:
        return frappe.parse_json(result_file.read())


# =========================================================
# START JOB
# =========================================================

@frappe.whitelist()
def start_stockout_impact_job(
    from_date=None,
    to_date=None,
    warehouse=None,
):
    _validate_access()

    from_date, to_date = _normalize_dates(from_date, to_date)

    job_id = str(uuid.uuid4())
    timestamp = str(now_datetime())

    metadata = {
        "job_id": job_id,
        "owner": frappe.session.user,
        "status": "queued",
        "from_date": str(from_date),
        "to_date": str(to_date),
        "warehouse": warehouse or "",
        "result_file": None,
        "error": None,
        "created_at": timestamp,
        "updated_at": timestamp,
    }

    _save_job_metadata(metadata)

    try:
        frappe.enqueue(
            "gembira_demandiq.api.stockout_impact_jobs.process_stockout_impact_job",
            queue="long",
            timeout=JOB_TIMEOUT_SECONDS,
            enqueue_after_commit=True,
            stockout_job_id=job_id,
        )

    except Exception as exc:
        metadata["status"] = "failed"
        metadata["error"] = str(exc)
        metadata["updated_at"] = str(now_datetime())

        _save_job_metadata(metadata)

        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stockout Impact Job Enqueue Failed",
        )

        raise

    return {
        "job_id": job_id,
        "status": metadata["status"],
    }


# =========================================================
# BACKGROUND WORKER
# =========================================================

def process_stockout_impact_job(stockout_job_id):
    job_id = _normalize_job_id(stockout_job_id)

    metadata = _get_job_metadata(job_id)

    if not metadata:
        return

    metadata["status"] = "running"
    metadata["error"] = None
    metadata["updated_at"] = str(now_datetime())

    _save_job_metadata(metadata)

    try:
        # -------------------------------------------------
        # 1. Hitung seluruh profil Impact SATU KALI
        # -------------------------------------------------

        profiles = get_stockout_impact_profiles(
            from_date=metadata["from_date"],
            to_date=metadata["to_date"],
            categories=("RETAIL",),
            warehouse=metadata.get("warehouse") or None,
        )

        # -------------------------------------------------
        # 2. Hitung summary SATU KALI
        # -------------------------------------------------

        summary = get_stockout_impact_summary(profiles)

        # -------------------------------------------------
        # 3. Simpan profil dan summary bersama-sama
        # -------------------------------------------------

        result_filename = _write_job_result(
            job_id,
            profiles,
            summary,
        )

        # Ambil metadata terbaru sebelum memperbarui status.
        latest_metadata = _get_job_metadata(job_id)

        if not latest_metadata:
            return

        latest_metadata["status"] = "completed"
        latest_metadata["result_file"] = result_filename
        latest_metadata["error"] = None
        latest_metadata["updated_at"] = str(now_datetime())

        _save_job_metadata(latest_metadata)

    except Exception as exc:
        latest_metadata = _get_job_metadata(job_id)

        if latest_metadata:
            latest_metadata["status"] = "failed"
            latest_metadata["error"] = str(exc)
            latest_metadata["updated_at"] = str(now_datetime())

            _save_job_metadata(latest_metadata)

        frappe.log_error(
            frappe.get_traceback(),
            "DemandIQ Stockout Impact Job Failed",
        )

        raise


# =========================================================
# JOB STATUS
# =========================================================

@frappe.whitelist()
def get_stockout_impact_job_status(job_id):
    _validate_access()

    metadata = _get_owned_job(job_id)

    return {
        "job_id": metadata["job_id"],
        "status": metadata["status"],
        "error": metadata.get("error"),
        "created_at": metadata.get("created_at"),
        "updated_at": metadata.get("updated_at"),
    }


# =========================================================
# JOB RESULT
# =========================================================

@frappe.whitelist()
def get_stockout_impact_job_result(
    job_id,
    item_code=None,
    item_name=None,
    warehouse_filter=None,
    column_filters=None,
    page=1,
    page_length=PAGE_LENGTH_DEFAULT,
):
    _validate_access()

    metadata = _get_owned_job(job_id)

    if metadata["status"] != "completed":
        return {
            "job_id": metadata["job_id"],
            "status": metadata["status"],
            "error": metadata.get("error"),
        }

    # -----------------------------------------------------
    # 1. Baca hasil tersimpan.
    # Tidak menjalankan ulang perhitungan repository.
    # -----------------------------------------------------

    payload = _read_job_result(metadata.get("result_file"))

    profiles = payload.get("profiles") or []
    summary = payload.get("summary") or {}

    # -----------------------------------------------------
    # 2. Filter tabel dari hasil tersimpan.
    # -----------------------------------------------------

    filtered_profiles = _filter_rows(
        profiles,
        item_code=item_code,
        item_name=item_name,
        warehouse_filter=warehouse_filter,
    )
    filtered_profiles = _filter_column_values(filtered_profiles, column_filters)

    # -----------------------------------------------------
    # 3. Pagination.
    # Urutan profil asli tidak diubah.
    # -----------------------------------------------------

    table = _paginate(
        filtered_profiles,
        page,
        page_length,
    )

    # -----------------------------------------------------
    # 4. KPI menggunakan summary hasil background job.
    # Tidak dihitung ulang berdasarkan halaman/filter.
    # -----------------------------------------------------

    financial_statuses = {}
    total_estimated_lost_gross_profit = 0.0
    has_financial_estimate = False
    for profile in profiles:
        status_key = str(profile.get("financial_estimate_status") or "UNKNOWN")
        financial_statuses[status_key] = financial_statuses.get(status_key, 0) + 1

        # SUM hanya menjumlahkan nilai ELGP yang memang tersedia pada profil.
        # Profil dengan estimasi None tetap tidak dianggap bernilai nol.
        estimate = profile.get("estimated_lost_gross_profit")
        if estimate is not None:
            try:
                total_estimated_lost_gross_profit += float(estimate)
                has_financial_estimate = True
            except (TypeError, ValueError):
                continue

    kpi = {
        "total_profiles": summary.get("total_profiles", 0),
        "financial_estimate_statuses": financial_statuses,
        "total_estimated_lost_gross_profit": (
            total_estimated_lost_gross_profit if has_financial_estimate else None
        ),
        "financial_estimate_currency": "IDR",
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
            "weighted_availability_rate", 0
        ),
        "weighted_stockout_rate": summary.get(
            "weighted_stockout_rate", 0
        ),
        "average_impact_score": summary.get("average_impact_score", 0),
    }

    return _base_response(
        metadata["from_date"],
        metadata["to_date"],
        metadata.get("warehouse") or None,
        table,
        kpi,
    )
