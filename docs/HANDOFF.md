# HANDOFF — Start Here (next AI agent)

Last updated: 2026-12-03 (Phases 8-9 built). Read this file first, then `docs/RULES.md`, then `docs/MEMORY.md`.

## 1. Where the project stands

- **Plan:** `docs/superpowers/plans/2026-12-02-hr-payroll-system.md` (10 phases, 0–9; Task 3.5 was added during execution). Requirements source of truth: `The plan.txt`.
- **Git:** single branch `main` (the old `phase-0-1` branch was merged and deleted on 2026-12-02). Remote `origin` = `https://github.com/KiyoshiGwapo/Payroll-System-Excel-Database.git`; `main` has local commits since the last push (nothing pushed since Phase 4 work began; ask the user before pushing). Work directly on `main` unless the user asks for a branch; later pushes need the user's go-ahead.
- **Tests:** 636 passing (full suite takes about 2 minutes). Run: `.venv\Scripts\python -m pytest -q` (project-local venv; recreate with `python -m venv .venv` then `pip install -r requirements.txt` if missing).
- **Last commit:** `162fea2` (Task 7.2 fix round; Phase 7 complete). Git history was squashed to one base commit `3fef546`, so older hashes in the ledger no longer exist.

| Phase | Status |
|---|---|
| 0 Decisions and scaffold | Done |
| 1 Domain basics (money, periods, status machine) | Done |
| 2 Workbook layer (schema, ExcelRepository, immutability guard) | Done |
| 3 Salary calculation (Tasks 3.1–3.5) | Done |
| 4 Statutory and tax (4.1-4.6) | Done and reviewed |
| 5 Attendance (5.1 manual service, 5.2 Excel import) | Done and reviewed |
| 6 Workflow and adjustments (6.1 payroll service, 6.2 workflow/finalize, 6.3 adjustments, 6.4 delete-draft and history) | Done and reviewed |
| 7 Reports and payslip (7.1 ReportService, 7.2 PayslipService PDF) | Done and reviewed |
| 8 User interface (8.1–8.5 plus a Reports screen) | Built; logic tested, windows smoke-tested headlessly; not yet reviewed or run by a person |
| 9 Verification and go-live | 9.1 seed scripts, 9.2 end-to-end tests, 9.3 `docs/HR_USER_GUIDE.md` written. **Still needs HR:** real tables verified, parallel run on a past payroll, screenshots |

## 2. Immediate next steps (in order)

1. **Review Phase 8–9** (not yet reviewed by a separate reviewer), run the app by hand with the `run` skill on the demo (`python -m scripts.seed_demo`), then do the HR-dependent parts of Task 9.3 (enter and verify real tables, parallel run, screenshots).
2. Duties handed forward from Phase 6 (all in `docs/superpowers/working-notes/ledger-snapshot.md`):
   - **Reports (done in 7.1, rule for any new report):** adjustments are per field and do not cascade. Use `effective_value(net_pay)` alone OR component rows alone, never sum `net_pay_impact` over all rows (double counting, RULES 2.2). Derived columns: total_earnings, gross_salary, total_deductions, net_pay.
   - **UI (Phase 8):** enforce roles (HR_APPROVER may finalize and return to draft, SECURITY.md) and allow one writer at a time (audit/adjustment/payroll IDs use len+1 or max+1 read before the save, so concurrent writers could collide). Warn when both a component and a derived total are adjusted.
   - **Config (Phase 9):** finalize checks `verified_by`/`verified_at` only for the four statutory tables and the employee's salary rule, not for Settings rows (deferred M4). The real tables must be entered and verified by HR.
   - **UI (Phase 8) also:** `ReportService.statutory_report` returns a final row with employee_id "TOTAL" (sentinel): slice it off or treat it specially. Payslips: `PayslipService(repo).render_payslip(payroll_id, out_dir)` writes to the `exports/` folder the UI passes in; currency prints as "PHP".
   - Draft payroll rows can be physically deleted (audited exception, `delete_draft`); nothing else is ever deleted.
3. When all tasks are done: one whole-branch review (see section 5), then `superpowers:finishing-a-development-branch`.

## 3. How the work has been done (keep doing it this way)

- **Method:** `superpowers:subagent-driven-development`. A fresh **Sonnet** subagent implements each task (TDD: red, green, commit); a fresh **Haiku** subagent reviews each task (spec compliance + quality); fixes go back to the same implementer; every fix round ends with a scoped re-review. The user asked for Sonnet to build and Haiku to test/review.
- **Skill scripts** (in the skill's `scripts/` folder): `sdd-workspace PLAN`, `task-brief PLAN N`, `review-package PLAN BASE HEAD`. Briefs and diffs are handed to subagents as files, never pasted.
- **Working notes live in `.superpowers/sdd/2026-12-02-hr-payroll-system/`, which is git-ignored.** Copies are saved in `docs/superpowers/working-notes/`:
  - `ledger-snapshot.md`: the progress ledger (completed tasks, every ruling, every deferred minor). If `.superpowers/` is missing, recreate the folder with `sdd-workspace` and copy this file back as `progress.md`.
  - `phase3-rulings.md` and `phase4-rulings.md`: the binding formulas the plan left open (contribution base, bracket lookup, allocation, totals, and so on).
- The plan file already has Task 3.5 inserted; task briefs are generated from it.
- Update `docs/TASK.md`, `docs/MEMORY.md` and this file when you finish a chunk of work.

## 4. Key decisions already made (details in `docs/MEMORY.md`)

- Python 3.12 + openpyxl + pytest + reportlab; Tkinter UI. Decisions D2–D9 used the proposed defaults (the user has not objected, but never confirmed them either).
- Money is `Decimal`, rounded half-up once at each returned value. Models reject int/float and give errors that name the column and employee/rule ID but never show salary amounts.
- Absences and unpaid leave are **deductions** (monthly-paid employees only), not subtracted from basic pay. Holiday and rest-day hours are paid entirely at their multipliers; `special_holiday_hours` is a separate attendance field.
- Finalized payroll is immutable at the repository level (`ImmutableRecord`); `Audit_Logs` and `Payroll_Adjustments` are append-only.
- The user delegates decisions: "you decide". Make a reasoned ruling, record it in the ledger/docs, keep going.

## 5. Known gaps and things to tell the user

- **All statutory and tax figures are unverified reference values from an AI's memory.** They exist only as test fixtures (`tests/support/statutory_rows.py`). The system must block finalizing payroll until HR verifies the real tables (planned in Task 6.2 and Phase 9). Never present these figures as official.
- **Limitations by design:** Pag-IBIG's low-income 1% tier is not modeled (the sheet has no range columns). There is no "non-taxable earnings" concept yet (all other earnings are taxable). Contribution base for daily-paid staff is `daily_rate x working_days_per_month`, not actual earnings. Contributions are not prorated for part-month employees (Task 4.6 handles the not-employed-in-period case only).
- **Deferred Minor review findings** are listed in `ledger-snapshot.md` (lines starting `minor (deferred)`). Hand them to the final reviewer to triage.
- **Final whole-branch review:** Haiku is below the review model tier the skill recommends. Use a stronger model for the final review of the whole branch.
- Not done yet and worth doing: push to GitHub (ask first), a `README` update, HR user guide (Task 9.3), the parallel run against a real past payroll (Task 9.3).

## 6. Hard rules (from `docs/RULES.md`, repeated because they matter)

- Never create or edit files outside the project folder. Scratch files go only in `Temporary Files/` (create it if missing), with fake data only.
- Never modify finalized payroll; corrections go through `Payroll_Adjustments`.
- No rates or tables hard-coded in production code; they come from the workbook sheets.
- Never send employee data to external services. Do not push or publish without asking the user.
- Tip: in the Bash tool, a heredoc or `printf` containing an unbalanced apostrophe can abort the whole command; write long files with the Write tool.

## 7. Phase 8-9 notes (added when the UI was built)

- Roles are enforced in `services/access.py` (`SecuredServices`, the only door the UI uses). `ui/*` files hold testable logic (filters, actions per status, wizard model, adjustment preview) plus thin Tkinter classes.
- One writer at a time: `services/writer_lock.py`, taken in `main.py`.
- Settings "verified" checkbox: `services/config_service.py` (uses the new `ExcelRepository.update_row_at`, positional because the statutory tables have no unique key). Settings rows are still not checked at finalize (deferred M4).
- `existing_payroll_warning` takes the records list as a third argument (plan listed two); `statutory_report` TOTAL row is kept last in `ui/reports_view.py`.
- `scripts/reference_data.py` holds the starter tables, **unverified**; `seed_demo` marks its fake workbook verified as `DEMO-ONLY` so the flow can be tried.
- Not done: screenshots, Phase 8-9 independent review, push to GitHub (ask first).
