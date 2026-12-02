# Agent Instructions

Read `docs/HANDOFF.md` first (current status and next steps), then `docs/RULES.md`. Key points:

- Never create, edit, or delete files outside this project folder.
- Scratch files go only in `Temporary Files/` (create it if missing), with fake data only.
- Finalized payroll is immutable; corrections go in `Payroll_Adjustments`.
- Money is `Decimal`, never `float`. Rates and tables live in the workbook, not in code.
- Read `docs/MEMORY.md` and `docs/TASK.md` before starting; update them when done.
- Run tests with `.venv\Scripts\python -m pytest`.
