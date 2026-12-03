"""Excel attendance import: preview, validate, confirm. Never touches payroll."""
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

from payroll.domain.period_calc import Period
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.attendance_service import _FIELDS, _LOCKED, next_attendance_id

_HOUR_FIELDS = ("ot_hours", "nd_hours", "holiday_hours", "special_holiday_hours", "rest_day_hours")
_DAY_FIELDS = ("regular_days", "paid_leave_days", "unpaid_leave_days", "absences")


@dataclass
class Preview:
    headers: list[str]
    rows: list[list]


@dataclass
class ImportError:  # noqa: A001 - domain name required by the spec
    row: int
    employee_id: str
    field: str
    problem: str


@dataclass
class ImportReport:
    rows_ok: int
    errors: list[ImportError]
    warnings: list[str] = field(default_factory=list)
    file_name: str = ""
    file_hash: str = ""
    period_id: str = ""
    mapping: dict = field(default_factory=dict)
    total_rows: int = 0
    accepted: list[dict] = field(default_factory=list)  # parsed rows ready to write
    repo: ExcelRepository | None = None


def _check_ext(file: Path) -> None:
    if Path(file).suffix.lower() != ".xlsx":
        raise ValueError("Only .xlsx files can be imported (not .xlsm or other formats).")


def _read(file: Path):
    wb = load_workbook(file, read_only=True, data_only=True)
    try:
        yield from wb.active.iter_rows(values_only=True)
    finally:
        wb.close()


def _blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def preview(file: Path, max_rows: int = 20) -> Preview:
    _check_ext(file)
    headers: list[str] = []
    rows: list[list] = []
    for i, values in enumerate(_read(file)):
        if i == 0:
            headers = ["" if v is None else str(v) for v in values]
        elif len(rows) < max_rows:
            rows.append(list(values))
        else:
            break
    return Preview(headers, rows)


def _parse(value, fname: str, length: int) -> tuple[Decimal | None, str | None]:
    """Return (Decimal, None) or (None, problem). Problem never echoes the value."""
    if _blank(value):
        return Decimal(0), None
    if isinstance(value, bool):
        return None, "Value must be a number."
    try:
        num = Decimal(str(value).strip())
    except InvalidOperation:
        return None, "Value must be a number."
    if not num.is_finite():
        return None, "Value must be a number."
    if num < 0:
        return None, "Value cannot be negative."
    if fname in _HOUR_FIELDS and num > 24:
        return None, "Hours cannot exceed 24 in a day."
    if fname in _DAY_FIELDS and num > length:
        return None, f"Days cannot exceed the {length} days in the period."
    return num, None


def validate(file: Path, mapping: dict[str, str], period: Period, repo: ExcelRepository) -> ImportReport:
    _check_ext(file)
    file_hash = hashlib.sha256(Path(file).read_bytes()).hexdigest()
    report = ImportReport(
        rows_ok=0, errors=[], file_name=Path(file).name, file_hash=file_hash,
        period_id=period.period_id, mapping=dict(mapping), repo=repo,
    )
    if "employee_id" not in mapping:
        report.errors.append(ImportError(1, "", "employee_id", "No column mapped to employee_id."))
        return report
    known = {str(r["employee_id"]).strip() for r in repo.read_all("Employees")}
    existing = {str(r["employee_id"]).strip() for r in repo.read_all("Attendance_Records")
                if r["period_id"] == period.period_id}
    locked = {str(r["employee_id"]).strip() for r in repo.read_all("Payroll_Records")
              if r["period_id"] == period.period_id
              and str(r["status"] or "").strip().upper() in _LOCKED}
    length = (period.end - period.start).days + 1

    rows = _read(file)
    header = next(rows, None) or ()
    index = {str(h).strip(): i for i, h in enumerate(header) if h is not None}
    cols: dict[str, int] = {}
    for fname, col in mapping.items():
        if fname != "employee_id" and fname not in _FIELDS:
            report.errors.append(ImportError(1, "", fname, "Unknown target field in mapping."))
        elif col.strip() in index:
            cols[fname] = index[col.strip()]
        else:
            report.errors.append(ImportError(1, "", fname, "Mapped column not found in file."))
    if "employee_id" not in cols:
        return report

    seen: set[str] = set()
    for rownum, values in enumerate(rows, start=2):
        if all(_blank(v) for v in values):
            continue
        report.total_rows += 1
        raw = values[cols["employee_id"]] if cols["employee_id"] < len(values) else None
        emp = "" if _blank(raw) else str(raw).strip()
        before = len(report.errors)

        def err(fld: str, problem: str) -> None:
            report.errors.append(ImportError(rownum, emp, fld, problem))

        if not emp:
            err("employee_id", "Employee ID is missing.")
        elif emp not in known:
            err("employee_id", "Unknown employee.")
        elif emp in seen:
            err("employee_id", "Duplicate employee in file.")
        elif emp in locked:
            err("employee_id", "Payroll for this period is finalized or adjusted; "
                               "use Payroll_Adjustments.")
        elif emp in existing:
            err("employee_id", "Attendance already exists for this employee and period.")
        if emp:
            seen.add(emp)
        parsed: dict[str, Decimal] = {}
        for fname in _FIELDS:
            if fname in cols:
                v = values[cols[fname]] if cols[fname] < len(values) else None
                num, problem = _parse(v, fname, length)
                if problem:
                    err(fname, problem)
                else:
                    parsed[fname] = num
            else:
                parsed[fname] = Decimal(0)
        if len(report.errors) == before:
            report.rows_ok += 1
            report.accepted.append({"employee_id": emp, **parsed})
    return report


def confirm(report: ImportReport, user: str) -> str:
    if report.errors:
        raise ValueError("Import has errors; fix the file and validate again before confirming.")
    repo = report.repo
    logs = repo.read_all("Attendance_Import_Logs")
    top = 0
    for r in logs:
        m = re.fullmatch(r"IMP-([0-9]+)", str(r["import_id"] or "").strip())
        if m:
            top = max(top, int(m.group(1)))
    import_id = f"IMP-{top + 1:06d}"
    first = int(next_attendance_id(repo).split("-")[1])
    now = datetime.now().isoformat(timespec="seconds")
    rows = []
    for i, row in enumerate(report.accepted):
        rows.append({
            "attendance_id": f"ATT-{first + i:06d}", "employee_id": row["employee_id"],
            "period_id": report.period_id, "source": "IMPORT", "import_id": import_id,
            **{f: str(row[f]) for f in _FIELDS}, "status": "IMPORTED",
            "created_by": user, "created_at": now, "updated_by": user, "updated_at": now,
        })
    repo.append_many("Attendance_Records", rows)  # single atomic save
    repo.append("Attendance_Import_Logs", {
        "import_id": import_id, "file_name": report.file_name, "file_hash": report.file_hash,
        "imported_by": user, "imported_at": now, "period_id": report.period_id,
        "column_mapping": json.dumps(report.mapping), "total_rows": report.total_rows,
        "accepted_rows": len(rows), "rejected_rows": 0, "error_details": "[]",
        "status": "CONFIRMED",
    })
    return import_id
