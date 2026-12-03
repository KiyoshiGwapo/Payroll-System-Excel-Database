# HR Payroll: One-Page User Guide

Start the app: `.venv\Scripts\python -m payroll.main` (or `--db "Temporary Files\demo_payroll.xlsx"` to practise on the demo; only the demo shows a username box).
Try it safely first: `python -m scripts.seed_demo` creates a fake-data demo with users `staff`, `boss` and `admin`.

> Screenshots below come from the demo workbook (fake people, demo tables). Your screens will show your own data.

## Before the first real payroll (administrator, once)

1. `python -m scripts.init_database`, then `python -m scripts.seed_config`.
2. Open the app as an ADMIN, go to **Settings**. Check every row of the SSS, PhilHealth, Pag-IBIG and Tax tables and the Salary Rules against the official circulars and company policy. **The seeded figures are unverified starter values, not official.** Correct them in the workbook (close Excel first), then tick **verified** on each row.
3. Add users (Settings > Users). Roles: HR_STAFF, HR_APPROVER, ADMIN.
4. Payroll cannot be finalized while any required table is unverified.

## The 8-step flow

| Step | Screen | What you do |
|---|---|---|
| 1 | Sign in | Automatic, using your Windows username. An administrator must have added that exact username in Settings > Users. |
| 2 | New Payroll | Search the employee, choose year/month, pick the period. A warning appears if payroll already exists. |
| 3 | Attendance | Type the attendance (blank = 0) and **Save attendance**, or **Import from Excel**. |
| 4 | Import wizard | Choose file, check the preview, map columns, **Check file**. **Confirm import** stays off while there are errors. Importing never calculates payroll. |
| 5 | Create payroll draft | Opens the draft with the full breakdown. Add other earnings/deductions and **Save and recalculate**. |
| 6 | Mark as Reviewed | Locks nothing yet; an approver can still return it to Draft. |
| 7 | Finalize | HR_APPROVER only, and not the person who prepared it. After this nothing can be edited. |
| 8 | Payslip | **Payslip (PDF)** saves to `exports/` and opens it. It reads NOT FINAL until the payroll is Finalized. |

## Screens (demo data)

| | |
|---|---|
| Sign in | ![Sign in](screenshots/01_sign_in.png) |
| Select employee and period | ![Select](screenshots/02_select_employee.png) |
| Attendance | ![Attendance](screenshots/03_attendance.png) |
| Draft review (staff) | ![Draft](screenshots/04_draft_review.png) |
| Records list (approver) | ![Records](screenshots/05_records_list.png) |
| Reviewed, ready to finalize | ![Reviewed](screenshots/06_reviewed_finalize.png) |
| Adjustments | ![Adjustments](screenshots/07_adjustments.png) |
| Audit trail | ![Audit](screenshots/08_audit_trail.png) |
| Settings, verified checkbox | ![Settings](screenshots/09_settings.png) |

## Corrections after finalizing

Finalized payroll is never edited. An HR_APPROVER opens it and chooses **Add Adjustment**: field, amount (+ or -), a reason (required) and a description. The screen previews before/after and the net pay impact. Reports count each adjustment once. Do not adjust both net pay and one of its parts; the screen warns you.

## Who can do what

- **HR_STAFF:** enter and import attendance, create/edit drafts, mark Reviewed.
- **HR_APPROVER:** all of the above, plus Return to Draft, Finalize, Add Adjustment, Audit Trail.
- **ADMIN:** full access: everything HR_APPROVER can do, plus Settings and users.

## Good to know

- Only one copy of the app can be open at a time. If you see "Another copy is open" and none is, delete the `.writer.lock` file next to the workbook.
- If Excel has the workbook open, the app asks you to close it. Nothing is lost.
- Backups are written to `backups/` before every finalization and import.
- Never send the workbook, backups or exports to online tools.

## Known limits (tell HR)

- Pag-IBIG low-income 1% tier is not modeled. No non-taxable earnings concept. Statutory contributions are not prorated for part-month employees.
- Screenshots were taken on the demo. Parallel run is still to do: recompute one past real period with HR and compare each employee's net pay before going live.
