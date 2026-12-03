"""Start the HR payroll app: python -m payroll.main  (or --db PATH for a demo workbook)."""
import argparse
import getpass
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from payroll import config
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.writer_lock import WriterBusy, WriterLock


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HR payroll app")
    ap.add_argument("--db", type=Path, default=config.DATABASE_PATH, help="workbook path")
    args = ap.parse_args(argv)
    db = args.db
    if not db.exists():
        print(f"Database not found: {db}\nRun: python -m scripts.init_database", file=sys.stderr)
        return 1
    try:
        lock = WriterLock(db)
        lock.acquire()
    except WriterBusy as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("HR Payroll", str(exc))
        return 1
    try:
        from payroll.ui.app import App  # imported late so --help works without a display
        demo = config.TEMP_DIR in db.resolve().parents  # fake-data demo only
        App(ExcelRepository(db, config.BACKUP_DIR), fixed_user=getpass.getuser(), demo=demo).mainloop()
    finally:
        lock.release()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
