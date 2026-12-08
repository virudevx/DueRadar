"""CSV reading, schema validation, and row-level rejection reporting."""

import csv
from datetime import date, datetime
from functools import lru_cache
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Any, MutableMapping, Optional

import pandas as pd
from pydantic import ValidationError

from engine.constants import MAX_FILE_MB, MAX_ROWS
from engine.models import Invoice
from services.deep_links import normalise_whatsapp_number, validate_email

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SAMPLE_CSV_PATH = DATA_DIR / "sample_invoices.csv"
SAMPLE_PROFILE_PATH = DATA_DIR / "sample_profile.json"

REQUIRED_COLUMNS: tuple[str, ...] = (
    "invoice_no",
    "buyer_name",
    "invoice_date",
    "amount",
)

OPTIONAL_COLUMNS: tuple[str, ...] = (
    "buyer_gstin",
    "buyer_email",
    "buyer_whatsapp",
    "acceptance_date",
    "written_agreement",
    "agreed_credit_days",
    "paid_amount",
    "payment_date",
    "buyer_unresponsive",
)

TRUE_VALUES = {"y", "yes", "true", "1"}
FALSE_VALUES = {"n", "no", "false", "0", ""}


def _parse_date(raw: str) -> Optional[date]:
    """Parse strict ISO (YYYY-MM-DD) or DD/MM/YYYY date strings."""
    cleaned = raw.strip()
    if not cleaned:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError("Invalid date format; expected YYYY-MM-DD or DD/MM/YYYY")


def _parse_bool(raw: Any) -> bool:
    """Parse boolean flag from Y/N/true/false/1/0/empty."""
    if isinstance(raw, bool):
        return raw
    cleaned = str(raw).strip().lower()
    if cleaned in TRUE_VALUES:
        return True
    if cleaned in FALSE_VALUES:
        return False
    raise ValueError("Invalid boolean; expected Y/N or true/false")


def _parse_float(raw: Any) -> float:
    """Parse numeric string (allowing Indian/standard comma grouping)."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = float(raw)
    else:
        cleaned = str(raw).strip().replace(",", "")
        if not cleaned:
            raise ValueError("Missing numeric value")
        val = float(cleaned)
    if not math.isfinite(val):
        raise ValueError("Value must be finite")
    return val


def _normalize_buyer_name(raw: str) -> str:
    """Trim, collapse internal spaces, and title-case buyer name."""
    return " ".join(raw.strip().split()).title()


def validate_rows(
    rows: list[dict[str, Any]],
    start_row_num: int = 2,
) -> tuple[list[Invoice], list[dict[str, Any]], dict[str, Any]]:
    """Validate structured row dicts against Invoice rules without raising."""
    if not rows:
        rejection = {
            "row": 0,
            "column": "file",
            "value": "",
            "message": "No invoice rows found.",
        }
        return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1}

    normalized_rows: list[dict[str, Any]] = []
    for r in rows:
        norm = {str(k).strip().lower(): ("" if v is None else str(v).strip()) for k, v in r.items()}
        normalized_rows.append(norm)

    present_cols = set(normalized_rows[0].keys())
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in present_cols]
    if missing_cols:
        rejections = [
            {
                "row": 1,
                "column": col,
                "value": "",
                "message": f"Missing required column: {col}",
            }
            for col in missing_cols
        ]
        return (
            [],
            rejections,
            {
                "total_rows": len(normalized_rows),
                "imported": 0,
                "rejected": len(rejections),
                "error": f"Missing required column(s): {', '.join(missing_cols)}",
            },
        )

    invoices: list[Invoice] = []
    rejections: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen_keys: set[tuple[str, str]] = set()

    for idx, row_data in enumerate(normalized_rows):
        row_num = start_row_num + idx

        def add_err(col: str, val: Any, msg: str, current_row: int = row_num) -> None:
            rejections.append(
                {
                    "row": current_row,
                    "column": col,
                    "value": str(val),
                    "message": msg,
                }
            )

        raw_inv_no = row_data.get("invoice_no", "").strip()
        if not raw_inv_no:
            add_err("invoice_no", raw_inv_no, "invoice_no is required")
            continue

        raw_buyer = row_data.get("buyer_name", "")
        norm_buyer = _normalize_buyer_name(raw_buyer)
        if not norm_buyer:
            add_err("buyer_name", raw_buyer, "buyer_name is required")
            continue

        dedup_key = (norm_buyer, raw_inv_no.upper())
        if dedup_key in seen_keys:
            add_err(
                "invoice_no",
                raw_inv_no,
                f"Duplicate invoice_no '{raw_inv_no}' for buyer '{norm_buyer}'",
            )
            continue

        raw_inv_date = row_data.get("invoice_date", "")
        if not raw_inv_date:
            add_err("invoice_date", raw_inv_date, "invoice_date is required")
            continue
        try:
            inv_date = _parse_date(raw_inv_date)
        except ValueError as exc:
            add_err("invoice_date", raw_inv_date, str(exc))
            continue

        raw_acc_date = row_data.get("acceptance_date", "")
        try:
            acc_date = _parse_date(raw_acc_date) if raw_acc_date else None
        except ValueError as exc:
            add_err("acceptance_date", raw_acc_date, str(exc))
            continue

        raw_amount = row_data.get("amount", "")
        try:
            amount = _parse_float(raw_amount)
            if amount <= 0:
                raise ValueError("amount must be greater than 0")
        except ValueError as exc:
            add_err("amount", raw_amount, str(exc))
            continue

        raw_written = row_data.get("written_agreement", "")
        try:
            written_agreement = _parse_bool(raw_written)
        except ValueError as exc:
            add_err("written_agreement", raw_written, str(exc))
            continue

        raw_credit_days = row_data.get("agreed_credit_days", "")
        if raw_credit_days == "":
            agreed_credit_days: Optional[int] = None
        else:
            try:
                parsed_float = float(raw_credit_days)
                if not parsed_float.is_integer():
                    raise ValueError("agreed_credit_days must be a whole number")
                agreed_credit_days = int(parsed_float)
                if agreed_credit_days < 0:
                    raise ValueError("agreed_credit_days must be >= 0")
            except ValueError as exc:
                add_err("agreed_credit_days", raw_credit_days, str(exc))
                continue

        raw_paid = row_data.get("paid_amount", "")
        if raw_paid == "":
            paid_amount = 0.0
        else:
            try:
                paid_amount = _parse_float(raw_paid)
                if paid_amount < 0:
                    raise ValueError("paid_amount must be >= 0")
                if paid_amount > amount:
                    raise ValueError("paid_amount cannot exceed amount")
            except ValueError as exc:
                add_err("paid_amount", raw_paid, str(exc))
                continue

        raw_pay_date = row_data.get("payment_date", "")
        try:
            pay_date = _parse_date(raw_pay_date) if raw_pay_date else None
        except ValueError as exc:
            add_err("payment_date", raw_pay_date, str(exc))
            continue

        if paid_amount > 0 and pay_date is None:
            add_err("payment_date", raw_pay_date, "payment_date is required when paid_amount > 0")
            continue
        if pay_date is not None and inv_date is not None and pay_date < inv_date:
            add_err("payment_date", raw_pay_date, "payment_date cannot be before invoice_date")
            continue

        raw_gstin = row_data.get("buyer_gstin", "")
        if raw_gstin:
            gstin_clean = raw_gstin.strip().upper()
            if len(gstin_clean) != 15 or not gstin_clean.isalnum():
                add_err("buyer_gstin", raw_gstin, "buyer_gstin must be 15 alphanumeric characters")
                continue
        else:
            gstin_clean = None

        raw_unresp = row_data.get("buyer_unresponsive", "")
        try:
            buyer_unresponsive = _parse_bool(raw_unresp)
        except ValueError as exc:
            add_err("buyer_unresponsive", raw_unresp, str(exc))
            continue

        raw_email = row_data.get("buyer_email", "").strip()
        buyer_email: Optional[str] = None
        if raw_email:
            email_ok, email_or_err = validate_email(raw_email)
            if email_ok:
                buyer_email = email_or_err
            else:
                warnings.append(
                    f"Row {row_num} ({norm_buyer}): ignored invalid buyer_email '{raw_email}' — {email_or_err}"
                )

        raw_whatsapp = row_data.get("buyer_whatsapp", "").strip()
        buyer_whatsapp: Optional[str] = None
        if raw_whatsapp:
            try:
                buyer_whatsapp = normalise_whatsapp_number(raw_whatsapp)
            except ValueError as exc:
                warnings.append(
                    f"Row {row_num} ({norm_buyer}): ignored invalid buyer_whatsapp '{raw_whatsapp}' — {exc}"
                )

        try:
            invoice = Invoice(
                invoice_no=raw_inv_no,
                buyer_name=norm_buyer,
                buyer_gstin=gstin_clean,
                buyer_email=buyer_email,
                buyer_whatsapp=buyer_whatsapp,
                invoice_date=inv_date,  # type: ignore[arg-type]
                acceptance_date=acc_date,
                amount=amount,
                written_agreement=written_agreement,
                agreed_credit_days=agreed_credit_days,
                paid_amount=paid_amount,
                payment_date=pay_date,
                buyer_unresponsive=buyer_unresponsive,
            )
        except ValidationError as exc:
            first_err = exc.errors()[0]
            loc = ".".join(str(part) for part in first_err.get("loc", ("row",)))
            add_err(loc, row_data.get(loc, ""), first_err.get("msg", "Validation error"))
            continue

        seen_keys.add(dedup_key)
        invoices.append(invoice)

    summary = {
        "total_rows": len(normalized_rows),
        "imported": len(invoices),
        "rejected": len(rejections),
        "warnings": warnings,
    }
    return invoices, rejections, summary


def load_csv(file_bytes: bytes) -> tuple[list[Invoice], list[dict[str, Any]], dict[str, Any]]:
    """Read raw CSV bytes, enforce size/row caps before parsing, and validate rows."""
    if not isinstance(file_bytes, (bytes, bytearray)):
        rejection = {
            "row": 0,
            "column": "file",
            "value": "",
            "message": "Invalid file payload.",
        }
        return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1, "error": rejection["message"]}

    max_bytes = MAX_FILE_MB * 1024 * 1024
    if len(file_bytes) > max_bytes:
        msg = f"File exceeds maximum allowed size of {MAX_FILE_MB} MB."
        rejection = {"row": 0, "column": "file", "value": f"{len(file_bytes)} bytes", "message": msg}
        return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1, "error": msg}

    if not file_bytes.strip():
        msg = "Uploaded CSV file is empty."
        rejection = {"row": 0, "column": "file", "value": "", "message": msg}
        return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1, "error": msg}

    try:
        text = bytes(file_bytes).decode("utf-8-sig")
    except UnicodeDecodeError:
        msg = "File is not valid UTF-8 encoded text."
        rejection = {"row": 0, "column": "file", "value": "", "message": msg}
        return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1, "error": msg}

    try:
        reader = csv.reader(io.StringIO(text))
        header = next(reader, None)
        if header is None or not any(cell.strip() for cell in header):
            msg = "Uploaded CSV file has no header row."
            rejection = {"row": 1, "column": "file", "value": "", "message": msg}
            return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1, "error": msg}

        data_rows = 0
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            data_rows += 1
            if data_rows > MAX_ROWS:
                msg = f"CSV exceeds maximum limit of {MAX_ROWS} rows."
                rejection = {
                    "row": MAX_ROWS + 2,
                    "column": "file",
                    "value": f">{MAX_ROWS} rows",
                    "message": msg,
                }
                return (
                    [],
                    [rejection],
                    {
                        "total_rows": data_rows,
                        "imported": 0,
                        "rejected": 1,
                        "error": msg,
                    },
                )

        if data_rows == 0:
            msg = "Uploaded CSV contains headers only and zero invoice rows."
            rejection = {"row": 1, "column": "file", "value": "", "message": msg}
            return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1, "error": msg}

        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    except Exception as exc:
        msg = f"Could not parse CSV: {exc}"
        rejection = {"row": 0, "column": "file", "value": "", "message": msg}
        return [], [rejection], {"total_rows": 0, "imported": 0, "rejected": 1, "error": msg}

    # Drop completely blank rows while keeping alignment simple
    records: list[dict[str, Any]] = [
        rec for rec in df.to_dict(orient="records") if any(str(v).strip() for v in rec.values())
    ]
    return validate_rows(records, start_row_num=2)


@lru_cache(maxsize=2)
def _read_sample_csv_bytes() -> bytes:
    """Read bundled sample_invoices.csv bytes once per process."""
    return SAMPLE_CSV_PATH.read_bytes()


def load_sample_csv() -> tuple[list[Invoice], list[dict[str, Any]], dict[str, Any]]:
    """Load and validate the bundled sample_invoices.csv dataset."""
    try:
        return load_csv(_read_sample_csv_bytes())
    except OSError as exc:
        msg = f"Could not read sample CSV file: {exc}"
        return (
            [],
            [{"row": 0, "column": "file", "value": "", "message": msg}],
            {
                "total_rows": 0,
                "imported": 0,
                "rejected": 1,
                "error": msg,
            },
        )


@lru_cache(maxsize=2)
def _load_sample_profile_cached() -> dict[str, Any]:
    """Read bundled sample_profile.json once per process."""
    if SAMPLE_PROFILE_PATH.exists():
        return json.loads(SAMPLE_PROFILE_PATH.read_text(encoding="utf-8"))
    return {
        "supplier_name": "Patil Precision Works",
        "classification": "Small",
        "is_trader": False,
        "udyam_registered": True,
        "udyam_no": "UDYAM-MH-00-0000000",
    }


def load_sample_profile() -> dict[str, Any]:
    """Return a copy of the bundled sample_profile.json metadata."""
    try:
        return dict(_load_sample_profile_cached())
    except (OSError, json.JSONDecodeError):
        return {
            "supplier_name": "Patil Precision Works",
            "classification": "Small",
            "is_trader": False,
            "udyam_registered": True,
            "udyam_no": "UDYAM-MH-00-0000000",
        }


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection characters (=, +, -, @, tab, CR) on CSV export."""
    text = "" if value is None else str(value)
    stripped = text.lstrip(" ")
    if text and (
        text[0] in ("=", "+", "-", "@", "\t", "\r") or (stripped and stripped[0] in ("=", "+", "-", "@"))
    ):
        return "'" + text
    return text


def rejections_to_safe_csv_bytes(rejections: list[dict[str, Any]]) -> bytes:
    """Serialize rejection rows to CSV bytes with formula-injection neutralization."""
    if not rejections:
        return b"row,column,value,message\n"
    safe_rows = [{k: sanitize_csv_cell(v) for k, v in row.items()} for row in rejections]
    return pd.DataFrame(safe_rows).to_csv(index=False).encode("utf-8")


def sync_buyer_contacts_from_invoices(
    state: MutableMapping[str, Any],
    invoices: list[Invoice],
) -> None:
    """Populate session-only buyer_contacts mapping from valid CSV contact fields."""
    contacts: dict[str, dict[str, str]] = {}
    for inv in invoices:
        entry = contacts.setdefault(inv.buyer_name, {"email": "", "whatsapp": ""})
        if inv.buyer_email and not entry["email"]:
            entry["email"] = inv.buyer_email
        if inv.buyer_whatsapp and not entry["whatsapp"]:
            entry["whatsapp"] = inv.buyer_whatsapp
    state["buyer_contacts"] = contacts
    state["dataset_nonce"] = int(state.get("dataset_nonce", 0)) + 1


def apply_csv_to_state(
    state: MutableMapping[str, Any],
    file_bytes: bytes,
    source_name: str,
    force: bool = False,
) -> bool:
    """Validate CSV bytes and update state mapping; return True if new invoices loaded."""
    digest = hashlib.sha256(file_bytes).hexdigest()
    if not force and state.get("last_upload_digest") == digest:
        return False
    invoices, rejections, summary = load_csv(file_bytes)
    state["last_upload_digest"] = digest
    state["upload_rejections"] = rejections
    state["upload_summary"] = summary
    if invoices:
        state["data_source"] = source_name
        state["invoices"] = invoices
        state["selected_buyer"] = None
        sync_buyer_contacts_from_invoices(state, invoices)
        return True
    if not state.get("invoices"):
        state["data_source"] = source_name
    return False
