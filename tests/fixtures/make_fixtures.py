"""Deterministic fake attendance import files for tests. Fake data only."""
from pathlib import Path

from openpyxl import Workbook

HEADERS = ["Emp No", "Days Worked", "OT Hrs", "Late Min"]
MAPPING = {
    "employee_id": "Emp No",
    "regular_days": "Days Worked",
    "ot_hours": "OT Hrs",
    "late_minutes": "Late Min",
}


def make_import_file(path: Path, rows: list[list], headers: list[str] | None = None) -> Path:
    """Write an import workbook (.xlsx or .xlsm-named) with the given rows."""
    wb = Workbook()
    ws = wb.active
    ws.append(headers or HEADERS)
    for row in rows:
        ws.append(row)
    wb.save(path)
    wb.close()
    return path
