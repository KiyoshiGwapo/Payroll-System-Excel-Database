"""Create the empty HR payroll workbook: python -m scripts.init_database"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from payroll import config  # noqa: E402
from payroll.repository.schema import create_workbook  # noqa: E402


def main() -> int:
    path = config.DATABASE_PATH
    if path.exists():
        print(f"Database already exists, nothing changed: {path}")
        return 0
    create_workbook(path)
    print(f"Database created: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
