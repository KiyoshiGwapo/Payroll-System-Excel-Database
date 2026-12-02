# ARCHITECTURE

## 1. Overview

This is a local, single-workbook payroll application. A desktop application handles all logic. Excel (`HR_PAYROLL_DATABASE.xlsx`) is the storage layer only. Business rules live in the application and in configuration sheets. **Do not put payroll logic in Excel formulas.**

```
┌──────────────────────────────────────────────┐
│                 UI Layer                     │  HR screens: Employee → Period →
│   (simple forms, review screens, payslip)    │  Attendance → Review → Calculate → Payslip
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│              Service Layer                   │
│  AttendanceService   PayrollService          │
│  ImportService       WorkflowService         │
│  AdjustmentService   ReportService           │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│              Domain / Calculation Core        │  Pure functions, no I/O:
│  salary_calc  statutory_calc  tax_calc        │  easy to unit-test
│  period_calc  allocation_rules                │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│              Repository Layer                │  The only layer that touches
│   ExcelRepository (read/write sheets, locks)  │  the workbook
└──────────────────────┬───────────────────────┘
                       │
              HR_PAYROLL_DATABASE.xlsx
```

## 2. Technology Stack (CONFIRMED 2026-12-02)

| Concern | Proposed choice | Reason |
|---|---|---|
| Language | Python 3.12+ | Strong Excel libraries and decimal support, easy to test |
| Excel I/O | `openpyxl` | Reads and writes .xlsx without needing Excel installed |
| Money math | `decimal.Decimal` | Exact currency arithmetic |
| UI | Simple desktop UI (e.g. Tkinter/CustomTkinter or a local web UI) | Simple for HR; final choice is pending |
| Payslip output | PDF (e.g. `reportlab`) and print | Printable and archivable |
| Tests | `pytest` | Standard; fixtures generate sample workbooks |
| Environment | Project-local `.venv/` | Keeps everything inside the project (RULES §1) |

The stack is confirmed (decision D1 in [MEMORY.md](MEMORY.md)). The UI is Tkinter.

## 3. Key Components

| Component | Responsibility |
|---|---|
| **period_calc** | Builds payroll periods: semi-monthly 1–15 and 16–end of month (handles 28/29/30/31), or monthly. |
| **salary_calc** | Basic pay for daily-paid (rate × days, per configured rules) and monthly-paid (salary ÷ allocation rule, proration for absences and unpaid leave). OT, ND, holiday, and rest day premiums come from configured multipliers. Late and undertime deductions are handled here too. |
| **statutory_calc** | Employee and employer shares of SSS, PhilHealth, and Pag-IBIG from the configured tables. Applies the configured **allocation rule** across cutoffs, and checks already-deducted amounts for the month to prevent double deduction. |
| **tax_calc** | Withholding tax from the configured BIR table for the period type. |
| **ImportService** | Excel attendance import pipeline: preview → map columns → validate → error preview → confirm → stage. Never calls PayrollService. |
| **PayrollService** | Assembles inputs, runs the calculation core, and writes a DRAFT payroll record. Enforces uniqueness (employee + period). |
| **WorkflowService** | The status state machine and audit logging. Rejects any illegal transition. |
| **AdjustmentService** | Creates adjustment records for FINALIZED payroll, recalculates the net impact, and sets the status to ADJUSTED. The original record is never touched. |
| **ReportService** | Reports and payroll history: original amount + Σ adjustments, never double counted. |
| **ExcelRepository** | Atomic writes (write to a temp copy, then replace), file lock check, backups, and schema version check. |

## 4. Status State Machine

```
          create
            │
            ▼
        ┌───────┐   review    ┌──────────┐  finalize  ┌───────────┐
        │ DRAFT │ ──────────► │ REVIEWED │ ─────────► │ FINALIZED │
        └───────┘ ◄────────── └──────────┘            └─────┬─────┘
                   return to                                │ add adjustment
                     draft                                  ▼
                                                      ┌───────────┐
                                                      │ ADJUSTED  │◄─┐ add another
                                                      └───────────┘──┘ adjustment
```

Allowed transitions: `DRAFT→REVIEWED`, `REVIEWED→DRAFT`, `REVIEWED→FINALIZED`, `FINALIZED→ADJUSTED`, and `ADJUSTED→ADJUSTED` (another adjustment). All other transitions are rejected. Every transition writes to `Audit_Logs`.

## 5. Statutory Allocation Across Semi-Monthly Cutoffs

1. Contributions are computed on a **monthly basis** (the monthly salary credit or base).
2. A configurable `allocation_rule` decides how the month's employee share is split:
   - `SPLIT_EVEN` (50% in cutoff 1, 50% in cutoff 2)
   - `FIRST_CUTOFF` (all in cutoff 1)
   - `SECOND_CUTOFF` (all in cutoff 2)
3. Before deducting, the engine sums what is **already deducted for that employee and month** in existing payroll records. It deducts only the remainder (`monthly_due − already_deducted`). This guarantees there is no double deduction, even when a cutoff is recalculated.

## 6. Data Flow — Attendance Import

```
Excel file → Preview → Column mapping → Validation
   → Error preview (missing IDs, duplicates, bad dates/values)
   → HR confirms → rows written to Attendance_Records (status=IMPORTED)
   → log written to Attendance_Import_Logs
   → HR reviews/edits → HR triggers payroll calculation (separate action)
```

Rows whose period has FINALIZED or ADJUSTED payroll are rejected and listed in the import log.

## 7. Concurrency and File Safety

- Only one writer at a time. Check for an Excel lock file (`~$HR_PAYROLL_DATABASE.xlsx`) and refuse to write while the workbook is open in Excel.
- Atomic save: write to `HR_PAYROLL_DATABASE.tmp.xlsx` in the `data/` folder, then rename it over the original.
- Make an automatic backup to `backups/` before each finalization, batch import, and schema migration.
