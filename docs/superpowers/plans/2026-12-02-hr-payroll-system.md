# HR Payroll System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local Python app where HR selects an employee and period, enters or imports attendance, computes payroll (daily and monthly paid, semi-monthly and monthly schedules), moves it through DRAFT → REVIEWED → FINALIZED → ADJUSTED, and prints payslips, all stored in `HR_PAYROLL_DATABASE.xlsx`.

**Architecture:** Pure `Decimal` calculation core (`domain/`), services on top, and one `ExcelRepository` as the only code that touches the workbook. UI is a thin Tkinter layer. Rules and statutory tables are read from workbook config sheets, never hard-coded.

**Tech Stack:** Python 3.12, openpyxl, pytest, reportlab (PDF), Tkinter (stdlib UI). Project-local `.venv`.

**Spec:** `The plan.txt` (source of truth), with `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE_SETUP.md`, `docs/DESIGN.md`, `docs/RULES.md`.

## Global Constraints

- All files stay inside the project root. Scratch files go in `Temporary Files/` only, with fake data (RULES §1).
- Money is `decimal.Decimal`, rounded `ROUND_HALF_UP` to 2 places. Never `float`.
- Semi-monthly cutoffs: 1st–15th, and 16th–last calendar day.
- One payroll per (employee_id, period_id). Duplicates rejected in code.
- FINALIZED and ADJUSTED payroll rows are immutable. Corrections are rows in `Payroll_Adjustments`.
- Statutory deductions never exceed the monthly amount due across both cutoffs.
- Statutory rates and tax tables are data in the workbook, flagged unverified until HR marks them verified. Finalizing is blocked while required config is unverified.
- An attendance import never triggers payroll calculation.
- Every status change writes `Audit_Logs` (previous status, new status, employee, payroll_id, user, timestamp).
- Tests use fake employees and `tmp_path` workbooks, never `data/HR_PAYROLL_DATABASE.xlsx`.
- Every task is red, green, commit: write failing test, run it and see it fail, implement, run it and see it pass, commit.

## Review Focus

- Month lengths 28/29/30/31 (Feb 2028 is a leap year): cutoff 2 ends on the last calendar day. Tested in Task 1.2.
- Employee hired or separated mid-period: pay must be prorated or flagged, not silently full. Tested in Task 3.3.
- Employee with SSS/PhilHealth/Pag-IBIG/tax turned off (e.g. no SSS number): that deduction is 0 and the employer share is 0. Tested in Task 4.4.
- Recalculating cutoff 1 after cutoff 2 is already deducted must not double-deduct. Tested in Task 4.5.
- Workbook open in Excel (lock file `~$...xlsx`) while saving: refuse with a plain message, no corruption. Tested in Task 2.2.
- Attendance import file with blank rows, text in numeric cells, or the same employee on two rows. Tested in Task 5.2.
- Net pay going negative after deductions: warn HR, do not silently clamp. Tested in Task 4.6.

---

## Phase Overview (10 phases, 30 tasks)

| Phase | Name | Delivers |
|---|---|---|
| 0 | Decisions and scaffold | Confirmed rules, project skeleton, venv, agent rules wired |
| 1 | Domain basics | Money, periods, status state machine |
| 2 | Workbook layer | Schema, init script, ExcelRepository with locks, backups, atomic saves |
| 3 | Salary calculation | Daily-paid and monthly-paid basic pay, premiums, late/undertime |
| 4 | Statutory and tax | SSS, PhilHealth, Pag-IBIG, tax, per-employee options, cutoff allocation, totals |
| 5 | Attendance | Manual entry and the Excel import pipeline |
| 6 | Payroll workflow | Create, review, finalize, audit, adjustments, history |
| 7 | Reports and payslip | No-double-count reports, payslip PDF |
| 8 | User interface | The 8-step HR flow in Tkinter |
| 9 | Verification and go-live | Seed data, parallel run, verification, user guide |

---

## Phase 0: Decisions and Scaffold

### Task 0.1: Project skeleton

**Files:**
- Create: `requirements.txt`, `.gitignore`, `README.md`, `src/payroll/__init__.py`, `src/payroll/config.py`, `tests/conftest.py`, `tests/unit/test_config.py`
- Create: `CLAUDE.md`, `AGENTS.md` (each says: read `docs/RULES.md` first; scratch files only in `Temporary Files/`)

**Interfaces:**
- Produces: `config.PROJECT_ROOT: Path`, `config.DATA_DIR`, `config.BACKUP_DIR`, `config.EXPORT_DIR`, `config.TEMP_DIR`, all derived from the location of `config.py`.

- [ ] **Step 1:** Test `test_paths_are_inside_project_root`: every `config.*_DIR` is relative to `PROJECT_ROOT`; `test_temp_dir_name`: `config.TEMP_DIR.name == "Temporary Files"`.
- [ ] **Step 2:** Run `pytest tests/unit/test_config.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3:** Create the files. `.gitignore` excludes `.venv/`, `data/`, `backups/`, `exports/`, `Temporary Files/`, `__pycache__/`. `requirements.txt` pins openpyxl, pytest, reportlab.
- [ ] **Step 4:** Create `.venv`, `pip install -r requirements.txt`, run the tests. Expected: PASS.
- [ ] **Step 5:** `git init`, commit `chore: project skeleton`.

### Task 0.2: Resolve open decisions D1–D9

**Files:**
- Modify: `docs/MEMORY.md` (move D1–D9 to Confirmed Decisions), `docs/ARCHITECTURE.md` (stack section), `docs/DATABASE_SETUP.md` (Employees sheet gets per-employee options, see below)

**Per-employee options to add to `Employees`** (user request): `sss_enabled`, `philhealth_enabled`, `pagibig_enabled`, `tax_enabled` (TRUE/FALSE), and `pagibig_custom_ee` (optional amount above the minimum; blank means the table default).

- [ ] **Step 1:** Ask the user D2–D9 in one question round (defaults are in MEMORY.md). D1 is confirmed: Python.
- [ ] **Step 2:** Update the three docs with the answers and the new Employees columns.
- [ ] **Step 3:** Commit `docs: confirm decisions D1-D9`.

---

## Phase 1: Domain Basics

### Task 1.1: Money helpers

**Files:** Create `src/payroll/domain/money.py`; Test `tests/unit/test_money.py`

**Interfaces:**
- Produces: `D(value) -> Decimal` (accepts str, int, Decimal; rejects float with `TypeError`), `money(value: Decimal) -> Decimal` (quantize to 0.01, ROUND_HALF_UP).

- [ ] **Tests:** `test_money_rounds_half_up`: `money(D("2.675")) == D("2.68")`; `test_D_rejects_float`: `D(1.1)` raises `TypeError`.
- [ ] Red, implement, green, commit `feat: money helpers`.

### Task 1.2: Period calculation

**Files:** Create `src/payroll/domain/period_calc.py`; Test `tests/unit/test_period_calc.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) Period(period_id: str, schedule: str, start: date, end: date, cutoff_no: int | None)`; `semi_monthly_periods(year: int, month: int) -> tuple[Period, Period]`; `monthly_period(year: int, month: int) -> Period`. IDs: `2026-12-A`, `2026-12-B`, `2026-12-M`.

- [ ] **Tests:** `test_cutoff2_ends_feb_28_2027`, `test_cutoff2_ends_feb_29_2028`, `test_cutoff2_ends_apr_30`, `test_cutoff2_ends_dec_31`, `test_cutoff1_is_1_to_15`, `test_monthly_covers_full_month`.
- [ ] Red, implement (use `calendar.monthrange`), green, commit.

### Task 1.3: Status state machine

**Files:** Create `src/payroll/domain/status.py`; Test `tests/unit/test_status.py`

**Interfaces:**
- Produces: `class Status(str, Enum)` with `DRAFT, REVIEWED, FINALIZED, ADJUSTED`; `ALLOWED: dict[Status, set[Status]]`; `check_transition(old: Status, new: Status) -> None` raising `InvalidTransition(ValueError)`.

- [ ] **Tests:** each legal transition passes (`DRAFT→REVIEWED`, `REVIEWED→DRAFT`, `REVIEWED→FINALIZED`, `FINALIZED→ADJUSTED`, `ADJUSTED→ADJUSTED`); illegal ones raise (`DRAFT→FINALIZED`, `FINALIZED→DRAFT`, `ADJUSTED→DRAFT`, `FINALIZED→FINALIZED`).
- [ ] Red, implement, green, commit.

---

## Phase 2: Workbook Layer

### Task 2.1: Schema and init script

**Files:** Create `src/payroll/repository/schema.py`, `scripts/init_database.py`; Test `tests/unit/test_schema.py`

**Interfaces:**
- Produces: `SHEETS: dict[str, list[str]]` (sheet name to headers, exactly as in `docs/DATABASE_SETUP.md` §2, including the Task 0.2 Employees options); `create_workbook(path: Path) -> None` writes every sheet with headers and `Settings.schema_version = 1`.

- [ ] **Tests:** `test_all_sheets_created` (includes `Attendance_Records`, `Attendance_Import_Logs`, `Payroll_Adjustments`, `Audit_Logs`); `test_headers_match_schema`; `test_schema_version_set`.
- [ ] Red, implement, green, commit.

### Task 2.2: ExcelRepository

**Files:** Create `src/payroll/repository/excel_repository.py`; Test `tests/unit/test_excel_repository.py`

**Interfaces:**
- Consumes: `SHEETS`.
- Produces: `class ExcelRepository(path: Path, backup_dir: Path)` with `read_all(sheet: str) -> list[dict]`, `append(sheet: str, row: dict) -> None`, `update(sheet: str, key_col: str, key: str, changes: dict) -> None`, `backup() -> Path`; `class WorkbookLocked(Exception)`.
- Writes are atomic (temp file in the same folder, then `os.replace`). Writing raises `WorkbookLocked` when `~$<name>` exists.

- [ ] **Tests:** `test_append_then_read`, `test_update_changes_only_given_columns`, `test_locked_workbook_refuses_write` (create `~$` file in `tmp_path`), `test_failed_save_leaves_original_intact`, `test_backup_creates_timestamped_copy`.
- [ ] Red, implement, green, commit.

### Task 2.3: Immutability guard

**Files:** Modify `excel_repository.py`; Test `tests/unit/test_immutable_payroll.py`

**Interfaces:**
- Produces: `class ImmutableRecord(Exception)`. `update("Payroll_Records", ...)` raises it when the stored row is FINALIZED or ADJUSTED and `changes` touches any column except `status` (and only FINALIZED→ADJUSTED for that). `Audit_Logs` and `Payroll_Adjustments` reject `update` entirely (append-only).

- [ ] **Tests:** `test_finalized_amount_cannot_change`, `test_finalized_can_become_adjusted`, `test_audit_log_update_rejected`, `test_finalized_delete_not_possible` (no delete API exists for `Payroll_Records`).
- [ ] Red, implement, green, commit.

---

## Phase 3: Salary Calculation

### Task 3.1: Domain models

**Files:** Create `src/payroll/domain/models.py`; Test `tests/unit/test_models.py`

**Interfaces:**
- Produces frozen dataclasses with `Decimal` money fields: `Employee(employee_id, salary_type, daily_rate, monthly_salary, schedule, salary_rule_id, sss_enabled, philhealth_enabled, pagibig_enabled, tax_enabled, pagibig_custom_ee, date_hired, date_separated)`, `SalaryRule(rule_id, working_days_per_month, hours_per_day, semi_monthly_allocation, absence_method, late_method, undertime_method, ot_mult, nd_mult, rest_day_mult, regular_holiday_mult, special_holiday_mult)`, `Attendance(regular_days, paid_leave_days, unpaid_leave_days, absences, ot_hours, nd_hours, holiday_hours, rest_day_hours, late_minutes, undertime_minutes)`, `PayrollResult` (all output fields from `docs/DATABASE_SETUP.md` §2.10); `employee_from_row(row: dict) -> Employee`.

- [ ] **Tests:** `test_employee_from_row_parses_flags`, `test_blank_pagibig_custom_is_none`, `test_negative_attendance_rejected`.
- [ ] Red, implement, green, commit.

### Task 3.2: Daily-paid basic pay

**Files:** Create `src/payroll/domain/salary_calc.py`; Test `tests/unit/test_salary_daily.py`

**Interfaces:**
- Produces: `daily_basic(emp: Employee, att: Attendance) -> Decimal` = daily_rate × (regular_days + paid_leave_days + paid holiday days per rule).

- [ ] **Tests:** `test_daily_basic_rate_times_days` (rate 600, 11 days → 6600.00); `test_daily_paid_leave_included`; `test_daily_absence_gives_no_pay`.
- [ ] Red, implement, green, commit.

### Task 3.3: Monthly-paid allocation and proration

**Files:** Modify `salary_calc.py`; Test `tests/unit/test_salary_monthly.py`

**Interfaces:**
- Produces: `monthly_basic(emp, rule: SalaryRule, period: Period, att: Attendance) -> Decimal`. Semi-monthly: `HALF` pays monthly/2 per cutoff; `DAYS_BASED` pays by the cutoff's share of working days. Monthly period pays the full salary. Absences and unpaid leave deduct per `rule.absence_method`. Hire or separation inside the period prorates by calendar days in the period.

- [ ] **Tests:** `test_half_allocation` (30,000 → 15,000.00 per cutoff); `test_monthly_schedule_full_salary`; `test_unpaid_leave_deducts`; `test_two_rules_give_different_results` (spec: monthly employees do not share one rule); `test_hired_mid_cutoff_prorated`; `test_separated_mid_cutoff_prorated`.
- [ ] Red, implement, green, commit.

### Task 3.4: Premiums, late, undertime

**Files:** Modify `salary_calc.py`; Test `tests/unit/test_salary_premiums.py`

**Interfaces:**
- Produces: `hourly_rate(emp, rule) -> Decimal`; `premium_pay(emp, rule, att) -> dict[str, Decimal]` with keys `ot_pay, nd_pay, holiday_pay, rest_day_pay`; `time_deductions(emp, rule, att) -> dict[str, Decimal]` with keys `late_deduction, undertime_deduction, absence_deduction`. Multipliers come from the rule row.

- [ ] **Tests:** one hand-calculated case per key, with the working in a test comment; `test_zero_attendance_gives_zero_premiums`.
- [ ] Red, implement, green, commit.

### Task 3.5: Special-holiday hours and proration boundary tests

(Added during execution: the user decided that special holidays get their own attendance field, and that the proration boundary tests are written now, not later.)

**Files:**
- Modify: `src/payroll/domain/models.py` (Attendance), `src/payroll/repository/schema.py` (Attendance_Records), `src/payroll/domain/salary_calc.py` (premium_pay), `docs/DATABASE_SETUP.md` (section 2.8)
- Test: `tests/unit/test_models.py`, `tests/unit/test_schema.py`, `tests/unit/test_salary_premiums.py`, `tests/unit/test_salary_monthly.py`

**Interfaces:**
- Consumes: `Attendance`, `premium_pay`, `monthly_basic`, `SHEETS["Attendance_Records"]`.
- Produces: `Attendance.special_holiday_hours: Decimal` (default `D(0)`, same validation as the other hour fields), placed right after `holiday_hours`. `holiday_hours` now means hours worked on REGULAR holidays. The Attendance_Records sheet gets a `special_holiday_hours` column right after `holiday_hours`. `premium_pay` keeps its four keys; `holiday_pay = money(hourly x (holiday_hours x regular_holiday_mult + special_holiday_hours x special_holiday_mult))`.

- [ ] **Step 1:** Write failing tests: premium_pay with both holiday fields and distinct multipliers (regular 2.00, special 1.30), special-only, and zero special reproducing the old value; Attendance default, negative and non-finite rejection for the new field; the pinned header list in `test_schema.py` gets the new column after `holiday_hours`.
- [ ] **Step 2:** Write failing `monthly_basic` boundary tests (hand-calculated, calendar days, inclusive): hired on the cutoff's last day (1 of 15); hired on its first day (full); separated on its first day (1 of 15); separated on its last day (full); hired and separated inside one cutoff (e.g. 7 of 15); hired before the period with no separation (full); a 30-day month with DAYS_BASED (April 2026, 15/30 each); leap-year February 2028 with DAYS_BASED (15/29 and 14/29); monthly period hired on the last day (1 of 31). Zero results are asserted as the string `"0.00"`.
- [ ] **Step 3:** Run them and see them fail for the right reason (the proration tests may already pass: if so say so in the report, they still stay as regression tests).
- [ ] **Step 4:** Implement the model field, the sheet column, the premium formula and the doc change; update `phase3-rulings.md` is the controller's job, not yours.
- [ ] **Step 5:** Run the full suite and commit.

---

## Phase 4: Statutory and Tax

### Task 4.1: Statutory table models and loaders

**Files:** Create `src/payroll/domain/tables.py`; Test `tests/unit/test_tables.py`

**Interfaces:**
- Produces: `load_sss(rows) -> SssTable`, `load_philhealth(rows) -> PhilHealthTable`, `load_pagibig(rows) -> PagibigTable`, `load_tax(rows) -> TaxTable`; each has `.verified: bool` (False if any row lacks `verified_by`) and picks the row valid on a given date; `class NoTableForDate(Exception)`.

- [ ] **Tests:** `test_effective_date_selects_row`, `test_unverified_table_flagged`, `test_no_row_raises`.
- [ ] Red, implement, green, commit.

### Task 4.2: SSS, PhilHealth, Pag-IBIG computation

**Files:** Create `src/payroll/domain/statutory_calc.py`; Test `tests/unit/test_statutory_calc.py`

**Interfaces:**
- Produces: `@dataclass Contribution(ee: Decimal, er: Decimal, ec: Decimal)`; `sss_monthly(base: Decimal, table: SssTable, on: date) -> Contribution`; `philhealth_monthly(base, table, on) -> Contribution`; `pagibig_monthly(base, table, on, custom_ee: Decimal | None) -> Contribution`.
- Seed values come from the tables in the workbook, not code. Reference values for the initial seed (from the 2025 schedules, **unverified until HR confirms**): SSS EE 5%, ER 10%, MSC ₱5,000–₱35,000 in ₱500 steps, EC ₱10 below MSC ₱15,000 else ₱30; PhilHealth 5% of monthly basic split 50/50, floor ₱10,000, ceiling ₱100,000; Pag-IBIG 2% each, fund salary cap ₱10,000, so max ₱200 each.

- [ ] **Tests:** `test_sss_msc_rounding_and_shares` (₱20,000 → EE 1,000.00 / ER 2,000.00 / EC 30.00); `test_sss_below_minimum_uses_5000_msc`; `test_sss_above_cap_uses_35000_msc`; `test_philhealth_floor_and_ceiling`; `test_philhealth_split_even`; `test_pagibig_cap_200`; `test_pagibig_custom_ee_above_minimum`; `test_pagibig_custom_below_minimum_ignored`.
- [ ] Red, implement, green, commit.

### Task 4.3: Withholding tax

**Files:** Create `src/payroll/domain/tax_calc.py`; Test `tests/unit/test_tax_calc.py`

**Interfaces:**
- Produces: `withholding_tax(taxable_income: Decimal, period_type: str, table: TaxTable, on: date) -> Decimal`. Taxable income = gross minus employee statutory contributions (SSS, PhilHealth, Pag-IBIG) for the period, minus any non-taxable items flagged in earnings.

- [ ] **Tests:** one case per bracket boundary of the seeded table; `test_below_exemption_is_zero`; `test_semi_monthly_uses_semi_monthly_table`.
- [ ] Red, implement, green, commit.

### Task 4.4: Per-employee options

**Files:** Modify `statutory_calc.py`; Test `tests/unit/test_statutory_options.py`

**Interfaces:**
- Produces: `statutory_for_employee(emp: Employee, base: Decimal, tables: Tables, on: date) -> dict[str, Contribution]` with keys `sss, philhealth, pagibig`. A disabled flag yields `Contribution(0, 0, 0)` (no employee or employer share). `tax_enabled=False` is applied in Task 4.6.

- [ ] **Tests:** `test_no_sss_employee_has_zero_sss_both_shares`; `test_no_pagibig_zero`; `test_all_enabled_matches_individual_calcs`; `test_disabling_sss_does_not_change_philhealth`.
- [ ] Red, implement, green, commit.

### Task 4.5: Cutoff allocation without double deduction

**Files:** Modify `statutory_calc.py`; Test `tests/unit/test_statutory_allocation.py`

**Interfaces:**
- Produces: `allocate(monthly_due: Decimal, rule: str, cutoff_no: int, already_deducted: Decimal) -> Decimal` where `rule` is `SPLIT_EVEN | FIRST_CUTOFF | SECOND_CUTOFF`, and the result never exceeds `monthly_due - already_deducted`. For cutoff 2 under `SPLIT_EVEN`, the amount is the remainder, so the two halves always sum to the monthly due (odd centavo goes to cutoff 2).

- [ ] **Tests:** `test_split_even_sums_to_monthly`; `test_odd_centavo_goes_to_cutoff2`; `test_first_cutoff_rule`; `test_second_cutoff_rule`; `test_recalculating_cutoff1_does_not_double_deduct`; `test_monthly_schedule_deducts_full`.
- [ ] Red, implement, green, commit.

### Task 4.6: Payroll totals

**Files:** Create `src/payroll/domain/payroll_calc.py`; Test `tests/unit/test_payroll_calc.py`

**Interfaces:**
- Consumes: Tasks 3.2–3.4, 4.2–4.5.
- Produces: `compute_payroll(emp, rule, period, att, other_earnings: Decimal, other_deductions: Decimal, tables, already_deducted: dict[str, Decimal]) -> PayrollResult`. Fills basic, premiums, total_earnings, gross, each EE deduction, tax, total_deductions, net_pay, and employer shares kept separate. Sets `warnings: list[str]`, including `NEGATIVE_NET` (net is not clamped).

- [ ] **Tests:** `test_daily_employee_full_payslip` and `test_monthly_employee_full_payslip` (hand-calculated, every output field asserted); `test_employer_shares_not_in_net`; `test_negative_net_warns_not_clamps`; `test_tax_disabled_zero_tax`.
- [ ] Red, implement, green, commit.

---

## Phase 5: Attendance

### Task 5.1: Manual attendance service

**Files:** Create `src/payroll/services/attendance_service.py`; Test `tests/unit/test_attendance_service.py`

**Interfaces:**
- Consumes: `ExcelRepository`, `Attendance`.
- Produces: `class AttendanceService(repo)` with `save_manual(employee_id: str, period: Period, att: Attendance, user: str) -> str` (returns `attendance_id`; updates the existing row for the same employee and period), `get(employee_id, period_id) -> Attendance | None`. Raises `PeriodLocked` if payroll for that employee and period is FINALIZED or ADJUSTED.

- [ ] **Tests:** `test_save_and_get`; `test_edit_existing_replaces_not_duplicates`; `test_days_beyond_period_length_rejected`; `test_finalized_period_locked`.
- [ ] Red, implement, green, commit.

### Task 5.2: Excel import pipeline

**Files:** Create `src/payroll/services/import_service.py`, `tests/fixtures/make_fixtures.py`; Test `tests/unit/test_import_service.py`

**Interfaces:**
- Produces: `preview(file: Path, max_rows: int = 20) -> Preview(headers, rows)`; `validate(file: Path, mapping: dict[str, str], period: Period, repo) -> ImportReport(rows_ok, errors: list[ImportError(row, employee_id, field, problem)], warnings)`; `confirm(report, user) -> str` (writes `Attendance_Records` with `source=IMPORT`, writes `Attendance_Import_Logs` with the file SHA-256, returns `import_id`). `confirm` raises if `report.errors` is non-empty. Neither `validate` nor `confirm` ever calls payroll code. Reads values only (`openpyxl` with `data_only=True`), `.xlsx` only.

- [ ] **Tests:** `test_unknown_employee_flagged`; `test_duplicate_employee_in_file_flagged`; `test_existing_attendance_for_period_flagged`; `test_finalized_period_rows_rejected`; `test_invalid_values_flagged` (text in numeric cell, negative, hours over 24); `test_blank_rows_skipped`; `test_confirm_blocked_with_errors`; `test_confirm_writes_log_with_hash`; `test_import_creates_no_payroll_record`; `test_xlsm_rejected`.
- [ ] Red, implement, green, commit.

---

## Phase 6: Payroll Workflow

### Task 6.1: Payroll creation and calculation

**Files:** Create `src/payroll/services/payroll_service.py`; Test `tests/integration/test_payroll_service.py`

**Interfaces:**
- Produces: `class PayrollService(repo)` with `create_draft(employee_id, period: Period, user) -> str` (returns `payroll_id`; raises `DuplicatePayroll`), `recalculate(payroll_id, user) -> PayrollResult` (DRAFT only; sums `already_deducted` from the employee's other payroll rows in the same month), `set_other_items(payroll_id, other_earnings, other_deductions, user)` (DRAFT only).

- [ ] **Tests:** `test_create_draft_default_status`; `test_duplicate_employee_period_rejected`; `test_semi_monthly_two_records_per_month`; `test_recalculate_only_in_draft`; `test_sss_total_across_cutoffs_equals_monthly`; `test_missing_attendance_blocks_calculation`.
- [ ] Red, implement, green, commit.

### Task 6.2: Workflow and audit

**Files:** Create `src/payroll/services/workflow_service.py`; Test `tests/integration/test_workflow_service.py`

**Interfaces:**
- Produces: `review(payroll_id, user)`, `return_to_draft(payroll_id, user, note: str = "")`, `finalize(payroll_id, user)`, `class RequiredConfigUnverified(Exception)`. Each calls `check_transition`, updates the row, and appends an `Audit_Logs` row. `finalize` takes a workbook backup first, blocks if statutory tables or the employee's salary rule are unverified, and (if `segregation_of_duties` is on in Settings) rejects the user who prepared the payroll.

- [ ] **Tests:** `test_draft_to_reviewed_records_reviewer_and_time`; `test_reviewed_to_draft`; `test_finalize_locks_record`; `test_second_finalize_rejected`; `test_every_transition_writes_audit_with_old_and_new_status`; `test_unverified_tables_block_finalize`; `test_preparer_cannot_finalize_when_sod_on`; `test_finalize_creates_backup`.
- [ ] Red, implement, green, commit.

### Task 6.3: Adjustments

**Files:** Create `src/payroll/services/adjustment_service.py`; Test `tests/integration/test_adjustment_service.py`

**Interfaces:**
- Produces: `add_adjustment(payroll_id, field_name: str, adjustment_amount: Decimal, reason: str, description: str, user) -> str` (returns `adjustment_id`; reason and description required; sets payroll status to ADJUSTED; writes `previous_value`, `new_value`, `net_pay_impact`, audit row), `list_adjustments(payroll_id) -> list[dict]`, `effective_value(payroll_id, field_name) -> Decimal` (original + sum of adjustments).

- [ ] **Tests:** `test_adjustment_requires_reason_and_description`; `test_only_finalized_or_adjusted_can_be_adjusted`; `test_original_row_values_unchanged`; `test_multiple_adjustments_accumulate`; `test_net_pay_impact_for_deduction_field_is_negated`; `test_status_becomes_adjusted_and_audit_logged`.
- [ ] Red, implement, green, commit.

### Task 6.4: Deletion guard and history preservation

**Files:** Modify `payroll_service.py`; Test `tests/integration/test_history_preservation.py`

**Interfaces:**
- Produces: `delete_draft(payroll_id, user)` (DRAFT only; REVIEWED, FINALIZED, ADJUSTED raise `ImmutableRecord`).

- [ ] **Tests:** `test_finalized_survives_attendance_import_for_same_period`; `test_finalized_survives_recalculate_attempt`; `test_finalized_survives_table_change` (change SSS table after finalize, original amounts unchanged); `test_finalized_cannot_be_deleted`; `test_history_shows_original_plus_adjustments`.
- [ ] Red, implement, green, commit.

---

## Phase 7: Reports and Payslip

### Task 7.1: Reports

**Files:** Create `src/payroll/services/report_service.py`; Test `tests/integration/test_report_service.py`

**Interfaces:**
- Produces: `payroll_summary(period_id: str) -> Summary(original_total, adjustment_total, grand_total, rows)`; `employee_history(employee_id) -> list[HistoryRow]` (original with its adjustments nested); `statutory_report(period_or_month) -> list[dict]` with EE and ER separated. DRAFT and REVIEWED rows are excluded from totals.

- [ ] **Tests:** `test_total_equals_original_plus_adjustments_not_twice`; `test_draft_excluded`; `test_employer_and_employee_shares_separate`; `test_history_nests_adjustments`.
- [ ] Red, implement, green, commit.

### Task 7.2: Payslip PDF

**Files:** Create `src/payroll/services/payslip_service.py`; Test `tests/integration/test_payslip.py`

**Interfaces:**
- Produces: `render_payslip(payroll_id, out_dir: Path) -> Path` (PDF in `exports/`). Layout per `docs/DESIGN.md` §5. DRAFT and REVIEWED payslips carry a "NOT FINAL" watermark. ADJUSTED lists adjustments separately. Government ID numbers are masked.

- [ ] **Tests:** `test_pdf_created_in_exports`; `test_not_final_watermark_for_draft` (check the text is in the PDF); `test_finalized_has_no_watermark`; `test_ids_masked`.
- [ ] Red, implement, green, commit.

---

## Phase 8: User Interface

Each UI task has a service-call test with a fake view object (no real window) plus a manual check using the `run` skill.

### Task 8.1: App shell and Payroll Records list

**Files:** Create `src/payroll/ui/app.py`, `ui/records_view.py`, `ui/status_badge.py`, `src/payroll/main.py`; Test `tests/unit/test_status_badge.py`

**Interfaces:**
- Produces: `badge_style(status: Status) -> BadgeStyle(color, icon, label)` using the colors in `docs/DESIGN.md` §3; `RecordsView(app, services)` with filters by period, status, employee. FINALIZED and ADJUSTED rows have no Delete action.

- [ ] **Tests:** `test_each_status_has_distinct_color_icon_and_label`; `test_no_delete_for_finalized`.
- [ ] Red, implement, green, commit.

### Task 8.2: Employee and period selection

**Files:** Create `ui/select_view.py`; Test `tests/unit/test_select_view_logic.py`

**Interfaces:**
- Produces: `available_periods(schedule: str, year: int, month: int) -> list[Period]`; `existing_payroll_warning(employee_id, period) -> str | None`.

- [ ] **Tests:** `test_semi_monthly_offers_two_periods`; `test_monthly_offers_one`; `test_existing_payroll_gives_warning`.
- [ ] Red, implement, green, commit.

### Task 8.3: Attendance screens (manual and import wizard)

**Files:** Create `ui/attendance_view.py`, `ui/import_wizard.py`

**Interfaces:**
- Consumes: `AttendanceService`, `import_service` functions. The Confirm button is disabled while `report.errors` is non-empty.

- [ ] **Tests:** `test_confirm_disabled_with_errors`; `test_wizard_never_calls_payroll_service` (fake `PayrollService` that fails if touched).
- [ ] Red, implement, green, commit.

### Task 8.4: Review, calculate, and payslip screens

**Files:** Create `ui/review_view.py`, `ui/payslip_view.py`

**Interfaces:**
- Consumes: `PayrollService`, `WorkflowService`, `payslip_service`. Buttons shown per status exactly as `docs/DESIGN.md` §4. Finalize shows the confirmation text from §7.

- [ ] **Tests:** `test_actions_per_status` (table-driven: DRAFT, REVIEWED, FINALIZED, ADJUSTED).
- [ ] Red, implement, green, commit.

### Task 8.5: Adjustments, audit trail, and settings screens

**Files:** Create `ui/adjustment_view.py`, `ui/audit_view.py`, `ui/settings_view.py`

**Interfaces:**
- Consumes: `AdjustmentService`, `Audit_Logs`. Audit view is available to HR_APPROVER and ADMIN only. Settings: each rule and table row has a "verified" checkbox that records `verified_by` and `verified_at`.

- [ ] **Tests:** `test_audit_view_denied_for_hr_staff`; `test_verify_checkbox_records_user_and_time`.
- [ ] Red, implement, green, commit.

---

## Phase 9: Verification and Go-Live

### Task 9.1: Seed data and sample workbook

**Files:** Create `scripts/seed_config.py`, `scripts/seed_demo.py`

- [ ] `seed_config.py` loads the SSS, PhilHealth, Pag-IBIG, and tax tables and default Salary_Rules as **unverified**, with a printed note that HR must check them against the official circulars.
- [ ] `seed_demo.py` creates a demo workbook with fake employees in `Temporary Files/` only.
- [ ] Test `test_seed_tables_are_flagged_unverified`; commit.

### Task 9.2: End-to-end test

**Files:** Create `tests/integration/test_end_to_end.py`

- [ ] **Tests:** `test_full_hr_flow_daily_employee`, `test_full_hr_flow_monthly_employee_semi_monthly`: create draft, import attendance, review, calculate, review status, finalize, payslip, then adjust, and check the report totals have no double counting.
- [ ] Run the full suite: `pytest -v`. Expected: all PASS. Commit.

### Task 9.3: Parallel run and user guide

**Files:** Create `docs/HR_USER_GUIDE.md`

- [ ] Write a one-page guide for the 8-step flow with screenshots.
- [ ] With HR: recompute one past real period offline and compare each employee's net pay with the known-correct payroll. List every difference and fix the rule or table that caused it.
- [ ] HR marks all config verified. Test backup and restore. Update `docs/TASK.md` and `docs/MEMORY.md`. Commit.
