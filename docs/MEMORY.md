# MEMORY — Project Knowledge and Decision Log

Long-term memory for the project. AI agents and developers read this file at the start of each session and add to it when a decision is made. Keep entries short and dated.

## 1. Project Snapshot

- **What:** HR Payroll Management System that uses `HR_PAYROLL_DATABASE.xlsx` as its database.
- **Country context:** Philippines (SSS, PhilHealth, Pag-IBIG, BIR withholding tax).
- **Source of truth for requirements:** `The plan.txt` (project root).
- **Current phase:** Documentation and planning. No code yet.

## 2. Confirmed Decisions (from The plan.txt)

| Date | Decision |
|---|---|
| 2026-12-02 | Both DAILY and MONTHLY salary types are supported. |
| 2026-12-02 | Both SEMI_MONTHLY (1–15, 16–end of month) and MONTHLY schedules are supported. |
| 2026-12-02 | Attendance can be entered manually or imported from Excel. An import never auto-calculates or auto-finalizes. |
| 2026-12-02 | Status workflow: DRAFT → REVIEWED → FINALIZED, REVIEWED → DRAFT, FINALIZED → ADJUSTED (via adjustment records). |
| 2026-12-02 | Finalized payroll is immutable. Corrections live in Payroll_Adjustments. Reports never double count. |
| 2026-12-02 | All rules and tables are configurable and must be verified before live use. |
| 2026-12-02 | Keep the system simple. No extra HR modules. |
| 2026-12-02 | AI agents must stay inside the project folder and put scratch files in `Temporary Files/`. |
| 2026-12-02 | D1: Python 3.12 + openpyxl + pytest + reportlab; Tkinter UI (user confirmed Python). |
| 2026-12-02 | D2: statutory allocation is configurable (SPLIT_EVEN default, odd centavo to cutoff 2). *Default applied, user not yet asked.* |
| 2026-12-02 | D3: working days per month is configured per Salary_Rule; no default assumed. |
| 2026-12-02 | D4: rounding is ROUND_HALF_UP to 2 decimals. |
| 2026-12-02 | D5: employer contributions are in reports only, not on the payslip. |
| 2026-12-02 | D6: segregation of duties (preparer cannot finalize) is on by default, configurable. |
| 2026-12-02 | D7: imported source files are archived in `data/imports/`. |
| 2026-12-02 | D8: users are identified by Windows username (no password login). |
| 2026-12-02 | D9: withholding tax uses the semi-monthly table for semi-monthly cutoffs, configurable. |
| 2026-12-03 | Only DRAFT payroll rows may be physically deleted (`delete_draft`, audited as DELETE_DRAFT, one atomic save, enforced in the repository). Everything else is never deleted. |
| 2026-12-02 | Employees get per-employee options: sss_enabled, philhealth_enabled, pagibig_enabled, tax_enabled, and optional pagibig_custom_ee. |
| 2026-12-02 | Pay formulas (Phase 3): daily-paid basic = daily_rate x (regular_days + paid_leave_days); monthly basic = full allocated pay (HALF or DAYS_BASED by calendar days), prorated by calendar days only for hire/separation; absences and unpaid leave are deductions (monthly employees only), not subtracted from basic. |
| 2026-12-02 | OT = hourly x hours x ot multiplier; night differential multiplier is the extra fraction (0.10 = +10%); holiday and rest-day hours are hours worked on those days and are paid entirely by their multiplier, so those days must not also be counted in regular_days. |
| 2026-12-02 | Late/undertime deduct hourly x minutes / 60 (rule method PER_MINUTE or NONE). Blank policy cells are rejected, never treated as NONE. |
| 2026-12-02 | Special holidays: attendance has a separate special_holiday_hours field (paid at the special-holiday multiplier); holiday_hours means regular-holiday hours. |

## 3. Open Decisions

None. D1–D9 were resolved on 2026-12-02 (see section 2). D2–D9 used the proposed defaults. Tell the AI agent to change any of them.

## 3b. Open Questions for the User

None right now.

## 4. Gotchas and Lessons Learned

- February has 28 or 29 days. Cutoff 2 runs from the 16th to the **last calendar day**.
- Recalculating a DRAFT cutoff must not re-deduct statutory amounts already deducted in the other cutoff of the same month.
- Excel creates `~$filename.xlsx` lock files while a workbook is open. Check for one before writing.
- Never copy statutory rates from memory or AI output. Enter them from official circulars and have HR verify them.

## 5. Session Log

| Date | Who | Summary |
|---|---|---|
| 2026-12-02 | AI agent | Created the docs/ folder with the 10 documentation files based on The plan.txt. |
| 2026-12-02 | AI agent | Phases 0 and 1 done: skeleton, config, money, period_calc, status machine (27 tests). |
| 2026-12-02 | AI agent | Phase 2 done (subagent-driven: Sonnet built, Haiku reviewed): schema, init script, ExcelRepository with lock check, atomic save, backup, and immutability guard. 73 tests. |
| 2026-12-02 | AI agent | Phase 3 done (Sonnet built, Haiku reviewed): models with strict row parsers, daily and monthly basic pay, premiums, late/undertime/absence deductions. 218 tests (includes special-holiday hours and proration boundary tests). |
| 2026-12-02 | AI agent | Stopped mid-Phase 4 at the user's request. 4.1, 4.2 done; 4.3 implemented, review fix pending. Handoff written to docs/HANDOFF.md; working notes saved in docs/superpowers/working-notes/. 321 tests passing. |
| 2026-12-03 | AI agent | Task 4.4 done: statutory_for_employee (per-employee SSS/PhilHealth/Pag-IBIG flags) in statutory_calc.py. 336 tests passing. |
| 2026-12-03 | AI agent | Phase 4 complete: 4.3 fix, 4.5 allocate (Decimal-only, rejects >2dp), 4.6 compute_payroll. 411 tests passing. Ruling: already_deducted default is Decimal("0.00"). |
| 2026-12-03 | AI agent | Phase 5 done: AttendanceService (manual rows REVIEWED; edits keep source/import_id; PeriodLocked) and import_service (validate/confirm, single atomic multi-sheet save, confirm rechecks state and is single-use). 441 tests passing. Open duty for Phase 6: stale DRAFT/REVIEWED payroll after attendance change. |
| 2026-12-03 | AI agent | Phase 6 done: PayrollService, WorkflowService (atomic status+audit, backup, SoD default ON, verified-config and stale-figure checks, compare-and-set), AdjustmentService (per-field, one atomic save), delete_draft. 565 tests passing. Duties for Phases 7-9 are in HANDOFF.md section 2. |
| 2026-12-03 | AI agent | Phase 7 done: ReportService (net impact per payroll: net_pay adjustments only if present, else component rows only; derived subtotals never counted; ADJUSTMENT_OVERLAP warning) and PayslipService (PDF, NOT FINAL watermark fail-closed, IDs masked). 600 tests passing. |
| 2026-12-03 | AI agent | Phases 8-9 built: SecuredServices (roles in service layer), ConfigService (verified checkbox, users), WriterLock, Tkinter views with tested logic, Reports screen, seed_config/seed_demo, end-to-end tests, HR user guide. Not yet independently reviewed; real table verification and the parallel run need HR. |
| 2026-12-03 | AI agent | Opus review of Phases 8-9 done. Fixed: sign-in now uses the Windows username (typing a name only in demo workbooks under Temporary Files), attendance edits no longer lost when a draft exists (recalculates), attendance blocked unless DRAFT, OSError shown as plain text, duplicate payslip button. Open (not fixed): ADMIN can view salaries (decide if intended), no deactivate/change-role for users, seed scripts do not take the writer lock. 637 tests passing. |
