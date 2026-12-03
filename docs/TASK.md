# TASK — Work Tracker

> **Authoritative phase numbering and current status are in `docs/HANDOFF.md` and the plan file `docs/superpowers/plans/2026-12-02-hr-payroll-system.md`.** The checklist below is the older planning outline.

Status keys: `[ ]` To Do · `[~]` In Progress · `[x]` Done · `[!]` Blocked

Update this file when you start or finish a task. Follow the rules in [RULES.md](RULES.md).

## Phase 0 — Planning
- [x] Write confirmed requirements (`The plan.txt`)
- [x] Create the docs/ folder and the documentation set
- [x] Resolve the open decisions D1–D9 in [MEMORY.md](MEMORY.md)
- [x] Confirm the tech stack and update ARCHITECTURE.md and PROJECT_STRUCTURE.md

## Phase 1 — Foundation
- [x] Create the project skeleton per PROJECT_STRUCTURE.md, plus `.gitignore` and `requirements.txt`
- [x] Set up the project-local `.venv`
- [x] `repository/schema.py`: sheet names and headers
- [x] `scripts/init_database.py`: create the workbook with all sheets
- [x] ExcelRepository: read/write, lock check, atomic save, backup
- [x] Test fixtures: fake employees and a sample workbook (`scripts/seed_demo.py`)

## Phase 2 — Calculation Core (test-first)
- [x] period_calc: semi-monthly and monthly periods (including leap years)
- [x] salary_calc: daily-paid basic pay
- [x] salary_calc: monthly-paid allocation and proration
- [x] salary_calc: OT, ND, holiday, rest day, late, undertime
- [x] statutory_calc: SSS / PhilHealth / Pag-IBIG with EE and ER shares from tables
- [x] statutory_calc: allocation across cutoffs with the no-double-deduction check
- [x] tax_calc: withholding tax from the configured table
- [x] Payroll totals: gross, total deductions, net pay (compute_payroll)

## Phase 3 — Attendance
- [x] Manual attendance entry and validation
- [x] Import: file selection and preview
- [x] Import: column mapping
- [x] Import: validation (missing IDs, duplicates, invalid dates/values, finalized periods)
- [x] Import: error preview, confirm, write to the log
- [x] Attendance review and edit before payroll

## Phase 4 — Payroll Workflow
- [x] PayrollService: create DRAFT, block duplicates
- [x] WorkflowService: state machine and audit logs
- [x] Finalize: lock, backup, block duplicate finalization
- [x] AdjustmentService: adjustment records, ADJUSTED status, net impact
- [x] Block deletion of finalized payroll

## Phase 5 — UI
- [x] Payroll Records list with status badges
- [x] Employee and period selection
- [x] Attendance screens (manual + import wizard)
- [x] Earnings and deductions review
- [x] Payslip preview, print, PDF export
- [x] Adjustment screen and history
- [x] Audit trail viewer
- [x] Settings screens with verification flags

## Phase 6 — Reports and Go-Live
- [x] Payroll summary report (original + adjustments, no double counting)
- [x] Employee payroll history
- [x] Statutory contribution report (EE / ER)
- [ ] Enter and verify the statutory tables
- [ ] Parallel run against a known-correct past payroll
- [x] Write the one-page HR user guide (screenshots still to add)
