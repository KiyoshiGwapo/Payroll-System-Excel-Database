# DEVELOPMENT GUIDE

Read [RULES.md](RULES.md) first. These instructions assume the proposed Python stack in [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Setup (Windows, PowerShell, run from the project root)

```powershell
cd "C:\Jeremiah\_Own Systems\Payroll System Excel Database"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m scripts.init_database      # creates data\HR_PAYROLL_DATABASE.xlsx
```

Everything installs into `.venv/` inside the project. **Never install packages globally.**

## 2. Running

```powershell
.\.venv\Scripts\Activate.ps1
python -m src.payroll.main
pytest                                # run all tests
pytest tests/unit -k statutory        # run a subset
```

## 3. Development Workflow

1. Read [MEMORY.md](MEMORY.md) and [TASK.md](TASK.md).
2. Pick a task in TASK.md and mark it **In Progress**.
3. Write a failing test first for any calculation or rule change.
4. Implement the smallest change that passes the test.
5. Run the full test suite.
6. Update the docs (schema → DATABASE_SETUP.md, structure → PROJECT_STRUCTURE.md, decisions → MEMORY.md).
7. Mark the task **Done** in TASK.md.
8. Clean up `Temporary Files/`.

## 4. Coding Standards

- Keep calculation code in `domain/` as **pure functions**: inputs in, results out, no file access. This makes them easy to test.
- Only `repository/excel_repository.py` opens the workbook.
- Use `Decimal` for all money and quantize with the configured rounding rule. Never use `float` for currency.
- Rates, multipliers, and tables come from configuration sheets, never from constants in code.
- Use type hints and docstrings on public functions.
- Name things in HR language: `net_pay`, `gross_salary`, `cutoff_no`.
- Errors shown to HR must be plain language. Log technical details separately, without sensitive data.

## 5. Testing

- Use `pytest` and keep fixtures in `tests/fixtures/` with **fake** employees only.
- Build test workbooks in pytest's `tmp_path`, which is cleaned up automatically. Never test against `data/HR_PAYROLL_DATABASE.xlsx`.
- Verify every calculation test against a **hand-calculated expected value**, and write the computation in a comment.

### Required test suites (from the plan)

| Suite | Examples |
|---|---|
| Daily-paid | Rate × days, paid holidays, OT, absences, late/undertime |
| Monthly-paid | Semi-monthly allocation, proration for absence and unpaid leave, different rule groups |
| Semi-monthly payroll | Cutoff 1/2 dates for 28/29/30/31-day months |
| Monthly payroll | Full-month computation |
| Manual attendance | Field validation, edits before payroll |
| Excel import | Column mapping, preview, confirm, no auto-calculation |
| Duplicate attendance | Same employee twice in a file, or already present for the period |
| Missing employee | Unknown IDs flagged |
| Cutoff calculations | Boundary dates, leap year February |
| Monthly salary allocation | HALF vs DAYS_BASED |
| Statutory allocation | SPLIT_EVEN / FIRST / SECOND, recalculation does not double-deduct |
| Duplicate payroll prevention | Second payroll for same employee and period is rejected |
| Historical preservation | Finalized record unchanged after import, recalculation, or adjustment |
| Status workflow | Every legal and illegal transition, audit log entries |
| Adjustments | Multiple adjustments, report totals without double counting |

## 6. Using Temporary Files

Agents and developers who need scratch space must use the project's `Temporary Files/` folder. Create it if it is missing. Do not use the OS temp folder or any location outside the project. Use date-prefixed names and fake data only, and clean up afterwards. See [RULES.md](RULES.md) §1.2.

## 7. Before Going Live

1. All statutory tables entered from official sources and marked verified.
2. All Salary_Rules reviewed and verified by HR.
3. Parallel run: at least one full past period recomputed and matched against known-correct payroll.
4. Backup and restore tested.
5. Full test suite passes.
