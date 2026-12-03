# HANDOFF — Start Here (next AI agent)

Last updated: 2026-12-03. Read this file first, then `docs/RULES.md`, then `docs/MEMORY.md`.

## 1. Where the project stands

- **Plan:** `docs/superpowers/plans/2026-12-02-hr-payroll-system.md` (10 phases, 0–9; Task 3.5 was added during execution). Requirements source of truth: `The plan.txt`.
- **Git:** single branch `main` (the old `phase-0-1` branch was merged and deleted on 2026-12-02). Remote `origin` = `https://github.com/KiyoshiGwapo/Payroll-System-Excel-Database.git`; `main` is pushed and up to date. Work directly on `main` unless the user asks for a branch; later pushes need the user's go-ahead.
- **Tests:** 441 passing. Run: `.venv\Scripts\python -m pytest -q` (project-local venv; recreate with `python -m venv .venv` then `pip install -r requirements.txt` if missing).
- **Last commit:** `8a1a52d` (Task 5.2 import pipeline; Phase 5 complete). Before it, `50b2705` (Task 4.6 payroll totals; Phase 4 complete). Note: git history was squashed to one base commit `3fef546`, so older hashes in the ledger no longer exist.

| Phase | Status |
|---|---|
| 0 Decisions and scaffold | Done |
| 1 Domain basics (money, periods, status machine) | Done |
| 2 Workbook layer (schema, ExcelRepository, immutability guard) | Done |
| 3 Salary calculation (Tasks 3.1–3.5) | Done |
| 4 Statutory and tax (4.1-4.6) | Done and reviewed |
| 5 Attendance (5.1 manual service, 5.2 Excel import) | Done and reviewed |
| 6–9 | Not started (workflow and adjustments, reports and payslip, UI, go-live) |

## 2. Immediate next steps (in order)

1. **Phase 6 onward** (workflow and adjustments, reports and payslip, UI, go-live) per the plan file. Phase 4 is finished; `compute_payroll` is in `src/payroll/domain/payroll_calc.py`.
2. Phase 6 MUST also handle: when attendance changes (manual edit or import) while a DRAFT/REVIEWED payroll exists for that employee and period, flag or invalidate the payroll so it cannot be finalized on stale numbers (ledger Task 5.1 finding). Before Phase 6 wires `compute_payroll`, triage the deferred minors for it (ledger-snapshot.md, Task 4.6): an unknown `already_deducted` key silently counts as 0 and could double-deduct, so validate keys; `other_earnings`/`other_deductions` are silently rounded and negatives not rejected.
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
