"""Load starter statutory tables, salary rules and settings as UNVERIFIED.

    python -m scripts.seed_config [--db PATH]

Refuses to seed a sheet that already has rows, so it can never overwrite HR's real tables.
"""
import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from payroll import config  # noqa: E402
from payroll.repository.excel_repository import ExcelRepository  # noqa: E402
from scripts import reference_data as ref  # noqa: E402

SEEDS = {
    "SSS_Table": ref.sss_rows, "PhilHealth_Table": ref.philhealth_rows,
    "PagIBIG_Table": ref.pagibig_rows, "Tax_Table": ref.tax_rows,
    "Salary_Rules": ref.salary_rules,
}


def seed_config(repo: ExcelRepository, demo_verified_by: str | None = None) -> dict[str, int]:
    """Seed every empty config sheet. Returns rows added per sheet; sheets that already
    have data are skipped (count 0). Rows are UNVERIFIED unless demo_verified_by is given
    (only scripts.seed_demo does that, for fake demo workbooks)."""
    added: dict[str, int] = {}
    for sheet, make in SEEDS.items():
        if repo.read_all(sheet):
            added[sheet] = 0
            continue
        rows = make()
        if demo_verified_by:
            for r in rows:
                r.update(verified_by=demo_verified_by, verified_at=date.today())
        repo.append_many(sheet, rows)
        added[sheet] = len(rows)
    have = {r["key"] for r in repo.read_all("Settings")}
    new = [s for s in ref.default_settings() if s["key"] not in have]
    if new:
        repo.append_many("Settings", new)
    added["Settings"] = len(new)
    return added


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=config.DATABASE_PATH)
    args = ap.parse_args(argv)
    if not args.db.exists():
        print(f"Database not found: {args.db}\nRun: python -m scripts.init_database")
        return 1
    added = seed_config(ExcelRepository(args.db, config.BACKUP_DIR))
    for sheet, n in added.items():
        print(f"{sheet}: {n} row(s) added" if n else f"{sheet}: already has data, skipped")
    print()
    print(ref.UNVERIFIED_NOTICE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
