# PROJECT STRUCTURE

Everything lives inside the project root. Nothing is created outside it (see [RULES.md](RULES.md) §1).

The layout below is **proposed** and assumes the Python stack in [ARCHITECTURE.md](ARCHITECTURE.md). Update it if the stack changes.

```
Payroll System Excel Database/
├── The plan.txt                  # Confirmed requirements (source of truth)
├── README.md                     # Quick start for humans (to be created)
├── .gitignore                    # Must exclude: Temporary Files/, data/, backups/, .venv/, exports/
├── requirements.txt              # Pinned dependencies
│
├── docs/                         # Project documentation
│   ├── ARCHITECTURE.md
│   ├── DATABASE_SETUP.md
│   ├── DESIGN.md
│   ├── DEVELOPMENT_GUIDE.md
│   ├── MEMORY.md
│   ├── PRD.md
│   ├── PROJECT_STRUCTURE.md
│   ├── RULES.md
│   ├── SECURITY.md
│   └── TASK.md
│
├── src/payroll/                  # Application source code
│   ├── __init__.py
│   ├── main.py                   # App entry point
│   ├── config.py                 # Paths (all relative to project root)
│   ├── domain/                   # Pure calculation logic (no I/O)
│   │   ├── models.py             # Employee, Period, Attendance, PayrollRecord, Adjustment
│   │   ├── period_calc.py
│   │   ├── salary_calc.py
│   │   ├── statutory_calc.py
│   │   ├── tax_calc.py
│   │   └── status.py             # Status enum + allowed transitions
│   ├── services/
│   │   ├── attendance_service.py
│   │   ├── import_service.py
│   │   ├── payroll_service.py
│   │   ├── workflow_service.py
│   │   ├── adjustment_service.py
│   │   └── report_service.py
│   ├── repository/
│   │   ├── excel_repository.py   # The only module that opens the workbook
│   │   └── schema.py             # Sheet names + headers
│   └── ui/                       # Screens (see DESIGN.md)
│
├── scripts/
│   ├── init_database.py          # Creates a fresh workbook
│   └── migrations/               # Numbered schema migrations
│
├── tests/
│   ├── conftest.py               # Fixtures that build sample workbooks
│   ├── fixtures/                 # Sample attendance files (FAKE data only)
│   ├── unit/
│   └── integration/
│
├── templates/
│   └── attendance_import_template.xlsx
│
├── data/                         # Live database (NOT in version control)
│   └── HR_PAYROLL_DATABASE.xlsx
├── backups/                      # Automatic backups (NOT in version control)
├── exports/                      # Generated payslip PDFs and reports (NOT in version control)
│
├── Temporary Files/              # AI agent / developer scratch space (created on demand,
│                                 # NOT in version control, safe to delete at any time)
└── .venv/                        # Project-local Python environment
```

## Folder Rules

| Folder | Purpose | Who writes | In version control? |
|---|---|---|---|
| `docs/` | Documentation | Developers / agents | Yes |
| `src/` | Source code | Developers / agents | Yes |
| `tests/` | Tests and fake fixtures | Developers / agents | Yes |
| `scripts/` | Setup and migrations | Developers / agents | Yes |
| `templates/` | Blank templates | Developers | Yes |
| `data/` | Live workbook | The app only | **No** |
| `backups/` | Workbook backups | The app only | **No** |
| `exports/` | Payslips and reports | The app only | **No** |
| `Temporary Files/` | Scratch and temporary files | Agents / developers | **No** |
| `.venv/` | Dependencies | pip | **No** |

## Path Rule for Code

All file paths in code are built from the project root (e.g. `PROJECT_ROOT / "data" / "HR_PAYROLL_DATABASE.xlsx"`). Never hard-code absolute paths, and never use the OS temp directory. If code needs a temporary file at runtime, it uses `data/` with a `.tmp` suffix for atomic saves. Agent scratch work uses `Temporary Files/`.
