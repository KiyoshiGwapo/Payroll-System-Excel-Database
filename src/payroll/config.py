"""Project paths. Everything is derived from this file's location (RULES.md section 1)."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
BACKUP_DIR = PROJECT_ROOT / "backups"
EXPORT_DIR = PROJECT_ROOT / "exports"
TEMP_DIR = PROJECT_ROOT / "Temporary Files"
DATABASE_PATH = DATA_DIR / "HR_PAYROLL_DATABASE.xlsx"
