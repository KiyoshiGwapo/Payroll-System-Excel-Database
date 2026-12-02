# DESIGN — UI and UX

## 1. Principles

1. **Simple for HR.** One clear path that follows the 8-step flow. No clutter.
2. **Review before commit.** Each important action (import, calculate, finalize) has a preview or confirmation step.
3. **Status is always visible.** Every payroll record shows its status badge.
4. **Mistakes are recoverable.** Draft and Reviewed records can be edited. Finalized records can be adjusted, but never overwritten.
5. **Plain language.** Use HR terms, not developer terms. Error messages say what happened and what to do next.

## 2. Main Screens

| # | Screen | Purpose |
|---|---|---|
| 1 | **Home / Payroll Records** | List of payroll records with filters (period, status, employee), status badges, and a "New Payroll" button |
| 2 | **Select Employee & Period** | Employee search, schedule (Semi-Monthly / Monthly), period picker. Warns if payroll already exists. |
| 3 | **Attendance** | Two tabs: *Manual Entry* (form with every attendance field) and *Import from Excel* |
| 4 | **Import Wizard** | Step 1 select file → Step 2 preview → Step 3 map columns → Step 4 validation results → Step 5 confirm |
| 5 | **Attendance Review** | Read and edit attendance before calculating |
| 6 | **Earnings & Deductions Review** | Other earnings and deductions, editable in DRAFT |
| 7 | **Payroll Calculation / Payslip Preview** | Full breakdown with employee and employer shares shown separately |
| 8 | **Payslip** | Print / Save PDF. Watermarked "NOT FINAL" unless FINALIZED or ADJUSTED. |
| 9 | **Adjustments** | For FINALIZED records: add an adjustment (field, amount, reason, description) and view the adjustment history |
| 10 | **Audit Trail** | Filterable log (authorized users only) |
| 11 | **Settings** | Salary rules, statutory tables, holidays, and users (admin only), with a "verified" checkbox per item |

## 3. Status Indicators

Use **color + icon + text** together, so the status is never conveyed by color alone (accessibility).

| Status | Color | Icon | Label |
|---|---|---|---|
| DRAFT | Gray `#6B7280` | ✎ pencil | Draft |
| REVIEWED | Blue `#2563EB` | 👁 eye / check | Reviewed |
| FINALIZED | Green `#16A34A` | 🔒 lock | Finalized |
| ADJUSTED | Amber `#D97706` | ⚠ / ± | Adjusted |

## 4. Action Buttons by Status

| Status | Available actions |
|---|---|
| DRAFT | Edit attendance, Edit earnings/deductions, Recalculate, Save, **Mark as Reviewed** |
| REVIEWED | View breakdown, **Return to Draft**, **Finalize** (with confirmation dialog) |
| FINALIZED | View, Print, Export, **Add Adjustment** |
| ADJUSTED | View original + adjustments, Print, Export, **Add Adjustment**, View adjustment history |

"Delete" is never shown for FINALIZED or ADJUSTED records.

## 5. Payslip Layout

```
┌─────────────────────────────────────────────────┐
│ COMPANY NAME                       PAYSLIP      │
│ Period: 2026-12-01 to 2026-12-15  [STATUS BADGE]│
│ Employee: EMP-0001  Juan Dela Cruz              │
│ Position / Dept      Salary Type: Monthly       │
├───────────────────────┬─────────────────────────┤
│ EARNINGS              │ DEDUCTIONS              │
│ Basic Salary          │ SSS (EE)                │
│ Overtime              │ PhilHealth (EE)         │
│ Night Differential    │ Pag-IBIG (EE)           │
│ Holiday / Rest Day    │ Withholding Tax         │
│ Other Earnings        │ Late / Undertime / Abs. │
│                       │ Other Deductions        │
│ GROSS SALARY          │ TOTAL DEDUCTIONS        │
├───────────────────────┴─────────────────────────┤
│ NET TAKE-HOME PAY                    ₱ xx,xxx.xx│
├─────────────────────────────────────────────────┤
│ Adjustments (if any): listed separately         │
│ Prepared by / Reviewed by / Finalized by + dates│
└─────────────────────────────────────────────────┘
```

Employer contributions appear in reports. They do not appear on the employee payslip unless the company decides otherwise.

## 6. Import Error Preview

Show a table with these columns: row number, employee ID, field, problem, and suggested fix. Group the problems:
- Unknown employee ID
- Duplicate employee in file
- Attendance already exists for the period
- Period already finalized (row rejected)
- Invalid date or value (negative numbers, non-numeric values, hours > 24 per day, days beyond the period length)

The **Confirm Import** button stays disabled while blocking errors remain. Warnings can be acknowledged.

## 7. Confirmations

- Finalize: "Finalize payroll for {employee}, {period}? Finalized payroll cannot be edited. Corrections must be made through adjustments."
- Return to Draft: ask for an optional note.
- Add Adjustment: a reason is required. Show a before/after preview and the net pay impact.
