# PRD — HR Payroll Management System

**Source of truth:** `The plan.txt` (confirmed requirements). This PRD restates the plan in structured form. If the two disagree, `The plan.txt` wins. Update this file to match it.

## 1. Purpose

Give HR a simple, reliable tool for computing, reviewing, finalizing, and printing employee payroll. All data is stored in one Excel workbook, `HR_PAYROLL_DATABASE.xlsx`. Every payroll must be accurate, traceable, and auditable.

## 2. Users

| User | Needs |
|---|---|
| HR Staff | Enter or import attendance, compute payroll, review payslips, and print them. |
| HR Reviewer / Approver | Review and finalize payroll, record adjustments, and view the audit trail. |
| Administrator | Maintain configuration: salary rules, contribution tables, tax tables, and users. |

## 3. The HR Flow (core user journey)

1. Select an employee.
2. Select the payroll schedule and period.
3. Enter attendance manually **or** import an Excel attendance file.
4. Review attendance.
5. Review earnings and deductions.
6. Automatically calculate payroll.
7. Review the final payslip.
8. Save and print payroll.

**No unnecessary HR modules.** Anything outside this flow needs explicit approval.

## 4. Functional Requirements

### FR-1 Employee Salary Types
- **Daily-paid:** daily rate, days worked, paid holidays, overtime, absences, late and undertime, and other earnings and deductions. Basic salary follows the configured daily-rate rules.
- **Monthly-paid:** monthly salary, semi-monthly allocation, monthly payroll, absences, unpaid leave, overtime, and other earnings and deductions. Proration and allocation rules are configurable **per employee or per rule group**. Do not assume every monthly employee follows identical rules.

### FR-2 Payroll Schedules
- **Semi-monthly:** cutoff 1 is the 1st–15th. Cutoff 2 is the 16th to the last calendar day of the month. Each cutoff has its own payroll record. Monthly earnings and statutory deductions are allocated correctly across both cutoffs.
- **Monthly:** covers the full calendar month.
- Duplicate processing for the same employee and period is prevented.
- HR selects the schedule and period.

### FR-3 Attendance
- **Manual entry fields:** regular days worked, paid leave days, unpaid leave days, absences, OT hours, night differential hours, holiday hours, rest day hours, late minutes, and undertime minutes.
- **Excel import:** select a file → preview → map columns → validate employee IDs → flag missing or duplicate employees → flag invalid dates and values → preview errors → confirm → review imported data.
- An import **never** auto-calculates or auto-finalizes payroll.
- Manual corrections are allowed before payroll processing.

### FR-4 Payroll Computation
Inputs: salary info + period + attendance + earnings + government contributions + tax + other deductions.

Outputs: Basic Salary, Total Earnings, Gross Salary, Employee SSS, Employee PhilHealth, Employee Pag-IBIG, Withholding Tax, Other Deductions, Total Deductions, and Net Take-Home Pay.

- Employee shares are kept separate from employer shares.
- Statutory contributions are never deducted twice across semi-monthly cutoffs.

### FR-5 Workbook Sheets
The workbook must include, among others, `Attendance_Records`, `Attendance_Import_Logs`, `Payroll_Adjustments`, `Payroll_Records`, and `Audit_Logs`. History is preserved. An import never overwrites finalized payroll. See [DATABASE_SETUP.md](DATABASE_SETUP.md).

### FR-6 Payroll Status Workflow
- Statuses are `DRAFT`, `REVIEWED`, `FINALIZED`, and `ADJUSTED`.
- `DRAFT → REVIEWED → FINALIZED`
- `REVIEWED → DRAFT` for corrections before finalization.
- `FINALIZED → ADJUSTED` happens by creating an adjustment record. The original record is never changed.
- Each status has a distinct visual indicator in Payroll Records.
- Every transition is written to `Audit_Logs`.
- Duplicate finalization and deletion of finalized payroll are prevented.

### FR-7 Adjusted Payroll (critical)
- `ADJUSTED` means the record is finalized **and** has one or more post-finalization corrections.
- The original finalized values are immutable.
- Each adjustment is a separate record linked to the Payroll ID. It records the reason, description, affected field, previous value, adjustment amount, new value, user, and timestamp.
- Multiple adjustments per payroll are supported.
- Payroll history shows the original and its adjustments together.
- Reports show original amounts and adjustment amounts separately, with no double counting.

### FR-8 Output
- Payslip view, print, and export, available for FINALIZED and ADJUSTED payroll. Draft and Reviewed payslips are watermarked "NOT FINAL".

## 5. Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-1 | All salary rules, attendance policies, and statutory tables are configurable and must be verified before live use. |
| NFR-2 | Currency math uses decimal arithmetic with a documented rounding rule. |
| NFR-3 | Full audit trail for status changes and adjustments. |
| NFR-4 | Simple UI that HR can use without training beyond a one-page guide. |
| NFR-5 | Employee personal and salary data stays local. See [SECURITY.md](SECURITY.md). |
| NFR-6 | The workbook is backed up automatically before every finalization and schema change. |

## 6. Required Test Coverage

Daily-paid employees · monthly-paid employees · semi-monthly payroll · monthly payroll · manual attendance · Excel attendance import · duplicate attendance detection · missing employee identification · payroll cutoff calculations · monthly salary allocation · statutory deduction allocation · duplicate payroll prevention · historical payroll preservation · status workflow transitions · adjustment handling without double counting.

## 7. Out of Scope

Recruitment, performance management, employee self-service portals, leave-request approval workflows, biometric device integration (the system imports their Excel exports instead), and bank file integration (unless added later by decision).

## 8. Open Questions (confirm with the user)

See the "Open Decisions" section in [MEMORY.md](MEMORY.md).
