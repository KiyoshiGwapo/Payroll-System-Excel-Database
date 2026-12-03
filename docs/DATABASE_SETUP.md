# DATABASE SETUP — HR_PAYROLL_DATABASE.xlsx

The workbook is the database. Each worksheet is a table. Row 1 holds the column headers. Rows 2 and below hold the records. **Never rename or reorder headers manually.** Change them only through a schema migration (see §5).

Location: `data/HR_PAYROLL_DATABASE.xlsx` (see [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md)).

## 1. Conventions

| Item | Rule |
|---|---|
| IDs | Text with a prefix and zero padding: `EMP-0001`, `PAY-2026-12-A-0001`, `ATT-000001`, `ADJ-000001`, `IMP-000001`, `AUD-000001` |
| Dates | ISO `YYYY-MM-DD`, stored as Excel dates |
| Timestamps | `YYYY-MM-DD HH:MM:SS` local time (Asia/Manila) |
| Money | Numeric, 2 decimals. Computed in code with Decimal. |
| Booleans | `TRUE` / `FALSE` |
| Deletion | Rows are never physically deleted from Payroll_Records, Payroll_Adjustments, or Audit_Logs, with ONE exception: a Payroll_Records row whose status is DRAFT (never finalized) may be removed by `PayrollService.delete_draft`, and the removal plus an Audit_Logs row (action `DELETE_DRAFT`) is one atomic save. Payroll IDs are never reused: a deleted draft's ID stays in Audit_Logs and new IDs continue after it. A REVIEWED row cannot be deleted while REVIEWED (return it to DRAFT first); FINALIZED and ADJUSTED rows, and every row of Payroll_Adjustments and Audit_Logs, can never be deleted (the repository refuses). Use `is_active` / `is_void` flags only where allowed. |
| Formulas | None in data sheets. The app writes values. |

## 2. Worksheets

### 2.1 `Settings`
| Column | Description |
|---|---|
| key | Setting name (e.g. `schema_version`, `company_name`, `rounding_rule`, `statutory_allocation_rule`) |
| value | Setting value |
| description | What the setting does |
| verified_by / verified_at | Who verified the setting before live use, and when |

### 2.2 `Users`
user_id, username, full_name, role (`HR_STAFF`, `HR_APPROVER`, `ADMIN`), is_active, created_at

### 2.3 `Employees`
employee_id, last_name, first_name, middle_name, position, department, salary_type (`DAILY` / `MONTHLY`), daily_rate, monthly_salary, pay_schedule (`SEMI_MONTHLY` / `MONTHLY`), salary_rule_id, tin, sss_no, philhealth_no, pagibig_no, sss_enabled, philhealth_enabled, pagibig_enabled, tax_enabled, pagibig_custom_ee, date_hired, date_separated, is_active

The four `*_enabled` columns (TRUE/FALSE) switch each deduction on or off per employee. When off, both the employee and employer share are 0. `pagibig_custom_ee` is an optional amount above the table minimum; blank uses the table default.

### 2.4 `Salary_Rules`
Configurable computation rules (one row per rule group):
rule_id, rule_name, salary_type, working_days_per_month (e.g. 261/12 or 313/12; must be configured), hours_per_day, semi_monthly_allocation (`HALF` / `DAYS_BASED`), absence_deduction_method, late_deduction_method, undertime_deduction_method, ot_multiplier, nd_multiplier, rest_day_multiplier, regular_holiday_multiplier, special_holiday_multiplier, notes, verified_by, verified_at

### 2.5 `Holidays`
holiday_date, name, type (`REGULAR` / `SPECIAL_NON_WORKING` / `SPECIAL_WORKING`), year

### 2.6 `SSS_Table`, `PhilHealth_Table`, `PagIBIG_Table`, `Tax_Table`
Statutory tables loaded from official sources. **Values must be entered and verified by HR or an administrator. Do not copy rates from memory or AI output.**
- Common columns: effective_from, effective_to, range_from, range_to, plus the table-specific columns (ee_share, er_share, ec, msc, rate, cap, fixed_tax, percent_over, period_type).
- verified_by, verified_at

Exact columns (decided in Phase 2, `src/payroll/repository/schema.py`):
- `SSS_Table`: effective_from, effective_to, range_from, range_to, msc, ee_share, er_share, ec, verified_by, verified_at
- `PhilHealth_Table`: effective_from, effective_to, rate, ee_split, floor, ceiling, verified_by, verified_at
- `PagIBIG_Table`: effective_from, effective_to, ee_rate, er_rate, fund_salary_cap, verified_by, verified_at
- `Tax_Table`: effective_from, effective_to, period_type, range_from, range_to, fixed_tax, percent_over, verified_by, verified_at

### 2.7 `Payroll_Periods`
period_id (e.g. `2026-12-A` for cutoff 1, `2026-12-B` for cutoff 2, `2026-12-M` for monthly), schedule, start_date, end_date, pay_date, cutoff_no (1/2/blank)

### 2.8 `Attendance_Records`
attendance_id, employee_id, period_id, source (`MANUAL` / `IMPORT`), import_id, regular_days, paid_leave_days, unpaid_leave_days, absences, ot_hours, nd_hours, holiday_hours (hours worked on regular holidays), special_holiday_hours (hours worked on special holidays), rest_day_hours, late_minutes, undertime_minutes, status (`IMPORTED` / `REVIEWED` / `USED_IN_PAYROLL`), created_by, created_at, updated_by, updated_at

Unique key: (employee_id, period_id). A duplicate is flagged on import.

### 2.9 `Attendance_Import_Logs`
import_id, file_name, file_hash, imported_by, imported_at, period_id, column_mapping (JSON text), total_rows, accepted_rows, rejected_rows, error_details (JSON text), status (`PREVIEWED` / `CONFIRMED` / `CANCELLED`)

### 2.10 `Payroll_Records`
payroll_id, employee_id, period_id, schedule, salary_type, status (`DRAFT` / `REVIEWED` / `FINALIZED` / `ADJUSTED`), attendance_id,
basic_salary, ot_pay, nd_pay, holiday_pay, rest_day_pay, other_earnings, total_earnings, gross_salary,
late_deduction, undertime_deduction, absence_deduction,
sss_ee, philhealth_ee, pagibig_ee, withholding_tax, other_deductions, total_deductions, net_pay,
sss_er, sss_ec, philhealth_er, pagibig_er,
created_by, created_at, reviewed_by, reviewed_at, finalized_by, finalized_at, calc_version

Unique key: (employee_id, period_id). Rows with status `FINALIZED` or `ADJUSTED` are **read-only**. Only the `status` field may change, from FINALIZED to ADJUSTED.

### 2.11 `Payroll_Adjustments`
adjustment_id, payroll_id, employee_id, period_id, field_name, previous_value, adjustment_amount, new_value, net_pay_impact, reason, description, adjusted_by, adjusted_at

Multiple rows per payroll_id are allowed. The effective value of a field is the original value plus the sum of its adjustments.

### 2.12 `Audit_Logs`
audit_id, timestamp, user_id, action (`STATUS_CHANGE`, `ADJUSTMENT`, `IMPORT`, `CONFIG_CHANGE`, `LOGIN`, ...), entity (`PAYROLL`, `ATTENDANCE`, `SETTINGS`, ...), entity_id, employee_id, previous_status, new_status, details

Append-only.

## 3. Initial Setup

1. Activate the project venv and install the dependencies (see [DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md)).
2. Run the setup script (planned: `python -m scripts.init_database`). It creates `data/HR_PAYROLL_DATABASE.xlsx` with every sheet and header, then sets `schema_version`.
3. The administrator enters the company settings, Salary_Rules, Holidays, and **verified** statutory tables.
4. The administrator marks each configuration row as verified (`verified_by` / `verified_at`). **The app must refuse to finalize payroll while any required configuration is unverified.**
5. Add users and employees.
6. Run a parallel test: compute one past payroll period and compare it with the known-correct payroll before going live.

## 4. Backups

- Automatic: `backups/HR_PAYROLL_DATABASE_YYYYMMDD_HHMMSS.xlsx` before every finalization, import confirmation, and migration.
- Manual: copy the workbook to secure external storage on a regular schedule.
- Never store backups in `Temporary Files/`.

## 5. Schema Migrations

- `Settings.schema_version` tracks the version.
- Migrations live in `scripts/migrations/` and are numbered (`001_initial.py`, `002_add_column_x.py`).
- Each migration backs up the workbook first, only ever adds columns or sheets (it never deletes historical data), and bumps the version.
