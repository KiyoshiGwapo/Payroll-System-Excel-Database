# Phase 4 rulings (binding for Tasks 4.1-4.6; controller decisions where the plan is silent)

General: Decimal only; money() only at returned values; no rates/tables in code. Every rate, bracket and cap comes from table rows (the Excel sheets), so tests build rows with the shared fixture module. NO salary amounts in error messages (name the table/column only).

## Shared test fixture (Task 4.1 creates it)
- Add `tests` to `pythonpath` in pytest.ini (`pythonpath = src tests`). Create the module `tests/support/statutory_rows.py` (no `__init__.py` needed; import as `from support.statutory_rows import ...`) exposing row builders that return lists of dicts shaped exactly like the sheets in src/payroll/repository/schema.py (SSS_Table, PhilHealth_Table, PagIBIG_Table, Tax_Table). verified_by/verified_at are blank unless `verified=True` is passed (then "TESTER" and a date).
  - `sss_rows(effective_from=date(2025,1,1), verified=False)`: 61 rows. MSC = 5000 + 500*i for i in 0..60 (5,000..35,000). range_from: row 0 = 0; row i>=1 = MSC - 250 (5250, 5750, ...). range_to = next row's range_from - 0.01; last row blank (open). ee_share = MSC x 0.05, er_share = MSC x 0.10, ec = 10 if MSC < 15000 else 30. These are REFERENCE values from memory of the 2025 SSS schedule and are UNVERIFIED until HR checks the official table.
  - `philhealth_rows(...)`: one row: rate 0.05, ee_split 0.5, floor 10000, ceiling 100000 (reference 2025; UNVERIFIED).
  - `pagibig_rows(...)`: one row: ee_rate 0.02, er_rate 0.02, fund_salary_cap 10000 (reference; UNVERIFIED; a low-income 1% tier is NOT modeled because the sheet has no range columns).
  - `tax_rows(...)`: BIR TRAIN (2023+) brackets, `percent_over` stored as a FRACTION (0.15 = 15%). MONTHLY brackets as (range_from, fixed_tax, percent_over): (0, 0, 0), (20833, 0, 0.15), (33333, 2500, 0.20), (66667, 10833, 0.25), (166667, 40833.33, 0.30), (666667, 200833.33, 0.35). SEMI_MONTHLY: (0, 0, 0), (10417, 0, 0.15), (16667, 1250, 0.20), (33333, 5416.67, 0.25), (83333, 20416.67, 0.30), (333333, 100416.67, 0.35). range_to = next range_from - 0.01; last blank. period_type column is "MONTHLY" / "SEMI_MONTHLY". Reference values from memory; UNVERIFIED until HR checks the BIR table.
  - Tests may also build tiny hand-made row lists when that makes a hand calculation clearer.

## Tables (Task 4.1, src/payroll/domain/tables.py)
- Rows are dicts as read by ExcelRepository.read_all (raw cell values: float/int/str/datetime/None). Convert numbers with Decimal(str(v)); datetimes -> date. Blank or garbage required cells raise ValueError naming the TABLE and COLUMN (never the value).
- Frozen classes: SssTable, PhilHealthTable, PagibigTable, TaxTable, plus `Tables(sss, philhealth, pagibig, tax)`. Loaders: load_sss(rows), load_philhealth(rows), load_pagibig(rows), load_tax(rows).
- Each table has `.verified: bool` (True only if EVERY row has non-blank verified_by AND verified_at) and picks the rows in force on a date: effective_from <= on and (effective_to blank or on <= effective_to); if several effective-date groups apply, use the one with the latest effective_from; none -> `class NoTableForDate(Exception)`.
- Bracket lookup (SSS and Tax): among the in-force rows (for Tax only rows whose period_type matches), choose the row with the GREATEST range_from that is <= the amount. range_to is informational only (gaps like 5249.99 -> 5250 must not fail). Negative amount -> ValueError. `SssTable.bracket(base, on) -> SssBracket(msc, ee_share, er_share, ec)`. `TaxTable.bracket(taxable, period_type, on) -> TaxBracket(range_from, fixed_tax, percent_over)`.
- `PhilHealthTable.params(on) -> (rate, ee_split, floor, ceiling)`; `PagibigTable.params(on) -> (ee_rate, er_rate, fund_salary_cap)`.

## Statutory (Tasks 4.2 and 4.4; src/payroll/domain/statutory_calc.py)
- `@dataclass(frozen=True) Contribution(ee: Decimal, er: Decimal, ec: Decimal)`.
- Contribution BASE: MONTHLY employee -> monthly_salary; DAILY employee -> daily_rate x rule.working_days_per_month (a configured monthly estimate, not actual earnings). Provide `contribution_base(emp, rule) -> Decimal` (unrounded). Contributions use the full monthly base (not prorated).
- `sss_monthly(base, table, on) -> Contribution(ee=bracket.ee_share, er=bracket.er_share, ec=bracket.ec)`, each money().
- `philhealth_monthly(base, table, on)`: clamped = min(max(base, floor), ceiling); premium = money(clamped x rate); ee = money(premium x ee_split); er = premium - ee; ec = 0.00.
- `pagibig_monthly(base, table, on, custom_ee: Decimal | None)`: ee = money(min(base, cap) x ee_rate); er = money(min(base, cap) x er_rate); if custom_ee is not None and custom_ee > ee then ee = money(custom_ee) (a custom amount below the table minimum is ignored); ec = 0.00.
- `statutory_for_employee(emp, base, tables, on) -> dict[str, Contribution]` with keys "sss", "philhealth", "pagibig". A False flag (sss_enabled / philhealth_enabled / pagibig_enabled) gives Contribution(0.00, 0.00, 0.00) for that key (employer share too). All values are quantized to 2 places (a zero is "0.00").

## Allocation (Task 4.5; same module)
- `allocate(monthly_due: Decimal, rule: str, cutoff_no: int | None, already_deducted: Decimal) -> Decimal`.
- already_deducted = amount already deducted for this employee, this month, in OTHER payroll records (never the record being calculated). remaining = max(monthly_due - already_deducted, 0).
- cutoff_no None (monthly schedule) -> money(remaining). Otherwise target by rule: SPLIT_EVEN: cutoff 1 -> monthly_due / 2 rounded DOWN to the cent (ROUND_DOWN), cutoff 2 -> monthly_due - that amount (the odd centavo falls in cutoff 2); FIRST_CUTOFF: 1 -> monthly_due, 2 -> 0; SECOND_CUTOFF: 1 -> 0, 2 -> monthly_due. Result = money(min(target, remaining)). Unknown rule or cutoff_no not in (None, 1, 2) -> ValueError. Guarantees: both cutoffs together never exceed monthly_due, and recalculating a cutoff gives the same answer.
- Applied component by component (ee, er, ec for sss; ee, er for philhealth and pagibig). The `already_deducted` dict keys everywhere = the PayrollResult field names: sss_ee, sss_er, sss_ec, philhealth_ee, philhealth_er, pagibig_ee, pagibig_er (missing key = Decimal("0.00"), i.e. already_deducted.get(key, Decimal("0.00")); allocate stays Decimal-only).

## Tax (Task 4.3, src/payroll/domain/tax_calc.py)
- `withholding_tax(taxable_income: Decimal, period_type: str, table: TaxTable, on: date) -> Decimal` = money(bracket.fixed_tax + (taxable_income - bracket.range_from) x bracket.percent_over); negative taxable -> 0.00. period_type is "MONTHLY" or "SEMI_MONTHLY" (D9: a semi-monthly cutoff uses the semi-monthly table).
- No non-taxable earnings concept yet: all other_earnings are taxable (open limitation, logged for the user).

## Totals (Task 4.6, src/payroll/domain/payroll_calc.py)
- `compute_payroll(emp, rule, period, att, other_earnings, other_deductions, tables, already_deducted, *, allocation_rule="SPLIT_EVEN") -> PayrollResult`.
- basic = daily_basic (DAILY) or monthly_basic (MONTHLY); premiums from premium_pay; total_earnings = basic + ot_pay + nd_pay + holiday_pay + rest_day_pay + other_earnings; gross_salary = total_earnings.
- time deductions from time_deductions. Statutory monthly due from statutory_for_employee(emp, contribution_base(emp, rule), tables, period.end), allocated per component with allocate(..., period.cutoff_no, already_deducted.get(key, Decimal("0.00"))).
- taxable_income = gross_salary - late - undertime - absence - sss_ee - philhealth_ee - pagibig_ee (floor 0). withholding_tax = 0.00 if not emp.tax_enabled, else withholding_tax(taxable, period.schedule, tables.tax, period.end).
- total_deductions = late + undertime + absence + sss_ee + philhealth_ee + pagibig_ee + withholding_tax + other_deductions; net_pay = gross_salary - total_deductions. Employer shares (sss_er, sss_ec, philhealth_er, pagibig_er) are reported but NEVER enter net or total_deductions.
- Not employed in the period (no calendar day of the period falls between date_hired and date_separated): every statutory amount and the tax are 0.00 and warnings include "NOT_EMPLOYED_IN_PERIOD".
- net_pay < 0: warnings include "NEGATIVE_NET"; never clamp.
- Every money value in the result is quantized to 2 places.
