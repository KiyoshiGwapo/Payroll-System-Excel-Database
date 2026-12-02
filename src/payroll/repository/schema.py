"""Workbook layout: sheet names and headers (docs/DATABASE_SETUP.md section 2)."""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

SCHEMA_VERSION = 1

SHEETS: dict[str, list[str]] = {
    "Settings": ["key", "value", "description", "verified_by", "verified_at"],
    "Users": ["user_id", "username", "full_name", "role", "is_active", "created_at"],
    "Employees": [
        "employee_id", "last_name", "first_name", "middle_name", "position",
        "department", "salary_type", "daily_rate", "monthly_salary",
        "pay_schedule", "salary_rule_id", "tin", "sss_no", "philhealth_no",
        "pagibig_no", "sss_enabled", "philhealth_enabled", "pagibig_enabled",
        "tax_enabled", "pagibig_custom_ee", "date_hired", "date_separated",
        "is_active",
    ],
    "Salary_Rules": [
        "rule_id", "rule_name", "salary_type", "working_days_per_month",
        "hours_per_day", "semi_monthly_allocation", "absence_deduction_method",
        "late_deduction_method", "undertime_deduction_method", "ot_multiplier",
        "nd_multiplier", "rest_day_multiplier", "regular_holiday_multiplier",
        "special_holiday_multiplier", "notes", "verified_by", "verified_at",
    ],
    "Holidays": ["holiday_date", "name", "type", "year"],
    "SSS_Table": [
        "effective_from", "effective_to", "range_from", "range_to", "msc",
        "ee_share", "er_share", "ec", "verified_by", "verified_at",
    ],
    "PhilHealth_Table": [
        "effective_from", "effective_to", "rate", "ee_split", "floor",
        "ceiling", "verified_by", "verified_at",
    ],
    "PagIBIG_Table": [
        "effective_from", "effective_to", "ee_rate", "er_rate",
        "fund_salary_cap", "verified_by", "verified_at",
    ],
    "Tax_Table": [
        "effective_from", "effective_to", "period_type", "range_from",
        "range_to", "fixed_tax", "percent_over", "verified_by", "verified_at",
    ],
    "Payroll_Periods": [
        "period_id", "schedule", "start_date", "end_date", "pay_date", "cutoff_no",
    ],
    "Attendance_Records": [
        "attendance_id", "employee_id", "period_id", "source", "import_id",
        "regular_days", "paid_leave_days", "unpaid_leave_days", "absences",
        "ot_hours", "nd_hours", "holiday_hours", "special_holiday_hours", "rest_day_hours",
        "late_minutes", "undertime_minutes", "status", "created_by",
        "created_at", "updated_by", "updated_at",
    ],
    "Attendance_Import_Logs": [
        "import_id", "file_name", "file_hash", "imported_by", "imported_at",
        "period_id", "column_mapping", "total_rows", "accepted_rows",
        "rejected_rows", "error_details", "status",
    ],
    "Payroll_Records": [
        "payroll_id", "employee_id", "period_id", "schedule", "salary_type",
        "status", "attendance_id",
        "basic_salary", "ot_pay", "nd_pay", "holiday_pay", "rest_day_pay",
        "other_earnings", "total_earnings", "gross_salary",
        "late_deduction", "undertime_deduction", "absence_deduction",
        "sss_ee", "philhealth_ee", "pagibig_ee", "withholding_tax",
        "other_deductions", "total_deductions", "net_pay",
        "sss_er", "sss_ec", "philhealth_er", "pagibig_er",
        "created_by", "created_at", "reviewed_by", "reviewed_at",
        "finalized_by", "finalized_at", "calc_version",
    ],
    "Payroll_Adjustments": [
        "adjustment_id", "payroll_id", "employee_id", "period_id", "field_name",
        "previous_value", "adjustment_amount", "new_value", "net_pay_impact",
        "reason", "description", "adjusted_by", "adjusted_at",
    ],
    "Audit_Logs": [
        "audit_id", "timestamp", "user_id", "action", "entity", "entity_id",
        "employee_id", "previous_status", "new_status", "details",
    ],
}


def create_workbook(path: Path) -> None:
    """Create a new empty database workbook. Never overwrites an existing file."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing database: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    wb.remove(wb.active)
    bold = Font(bold=True)
    for name, headers in SHEETS.items():
        ws = wb.create_sheet(name)
        ws.append(headers)
        for cell in ws[1]:
            cell.font = bold
        ws.freeze_panes = "A2"
    wb["Settings"].append(
        ["schema_version", SCHEMA_VERSION, "Workbook layout version", None, None]
    )
    wb.save(path)
