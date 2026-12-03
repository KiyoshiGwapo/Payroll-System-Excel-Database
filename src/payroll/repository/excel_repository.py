"""The only module that opens the payroll workbook."""
import os
import shutil
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from payroll.repository.schema import SHEETS


class WorkbookLocked(Exception):
    """Raised when the workbook is open in Excel and cannot be written."""


def _plain(value: Any) -> Any:
    """Write enums (e.g. Status) as their plain value, not 'Status.X'."""
    return value.value if isinstance(value, Enum) else value


class StaleWrite(Exception):
    """The stored row no longer matches what the caller expected; nothing was written."""


class ImmutableRecord(Exception):
    """Raised when an update would alter a finalized or append-only record."""


APPEND_ONLY_SHEETS = frozenset({"Audit_Logs", "Payroll_Adjustments"})
_LOCKED_STATUSES = frozenset({"FINALIZED", "ADJUSTED"})


class ExcelRepository:
    def __init__(self, path: Path, backup_dir: Path) -> None:
        self.path = Path(path)
        self.backup_dir = Path(backup_dir)

    # ---- helpers -------------------------------------------------------
    @staticmethod
    def _check_sheet(sheet: str) -> list[str]:
        if sheet not in SHEETS:
            raise ValueError(f"Unknown sheet: {sheet!r}")
        return SHEETS[sheet]

    @staticmethod
    def _check_update_allowed(sheet: str, stored_status: Any, changes: dict) -> None:
        """Raise ImmutableRecord if this update is forbidden (nothing is written yet)."""
        if sheet in APPEND_ONLY_SHEETS:
            raise ImmutableRecord(f"{sheet} is append-only; rows cannot be updated.")
        if sheet == "Payroll_Records" and str(stored_status or "").strip().upper() in _LOCKED_STATUSES:
            if changes != {"status": "ADJUSTED"}:
                raise ImmutableRecord(
                    f"Payroll is {stored_status}; the only allowed change is "
                    "status -> ADJUSTED. Use an adjustment instead."
                )

    def _lock_path(self) -> Path:
        return self.path.with_name(f"~${self.path.name}")

    def _check_not_locked(self) -> None:
        if self._lock_path().exists():
            raise WorkbookLocked(
                f"The payroll file '{self.path.name}' is open in Excel. "
                "Please close Excel and try again."
            )

    def _save_atomic(self, wb) -> None:
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            wb.save(tmp)
            os.replace(tmp, self.path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    # ---- reads ---------------------------------------------------------
    def read_all(self, sheet: str) -> list[dict]:
        headers = self._check_sheet(sheet)
        wb = load_workbook(self.path, read_only=True)
        try:
            ws = wb[sheet]
            rows = []
            for values in ws.iter_rows(min_row=2, max_col=len(headers), values_only=True):
                if all(v is None or v == "" for v in values):
                    continue
                rows.append(dict(zip(headers, values)))
            return rows
        finally:
            wb.close()

    # ---- writes --------------------------------------------------------
    def append(self, sheet: str, row: dict) -> None:
        self.append_multi({sheet: [row]})

    def append_many(self, sheet: str, rows: list[dict]) -> None:
        """Append all rows in one atomic save (all or nothing)."""
        self.append_multi({sheet: rows})

    def append_multi(self, batches: dict[str, list[dict]]) -> None:
        """Append rows to several sheets in one load and one atomic save."""
        checked = {}
        for sheet, rows in batches.items():
            headers = self._check_sheet(sheet)
            for row in rows:
                for col in row:
                    if col not in headers:
                        raise ValueError(f"Unknown column {col!r} for sheet {sheet!r}")
            checked[sheet] = headers
        self._check_not_locked()
        wb = load_workbook(self.path)
        try:
            for sheet, rows in batches.items():
                ws = wb[sheet]
                for row in rows:
                    ws.append([_plain(row.get(h)) for h in checked[sheet]])
            self._save_atomic(wb)
        finally:
            wb.close()

    def update(self, sheet: str, key_col: str, key: Any, changes: dict) -> None:
        self.update_and_append(sheet, key_col, key, changes, {})

    def update_row_at(self, sheet: str, index: int, changes: dict,
                      appends: dict[str, list[dict]] | None = None) -> None:
        """Update the index-th row (0-based, in read_all order) of a config sheet that has
        no unique key (statutory tables). One atomic save. Refuses append-only sheets and
        Payroll_Records (use the dedicated services for those)."""
        headers = self._check_sheet(sheet)
        appends = appends or {}
        if sheet in APPEND_ONLY_SHEETS or sheet == "Payroll_Records":
            raise ImmutableRecord(f"{sheet} cannot be updated by position.")
        for col in changes:
            if col not in headers:
                raise ValueError(f"Unknown column {col!r} for sheet {sheet!r}")
        for a_sheet, rows in appends.items():
            a_headers = self._check_sheet(a_sheet)
            for row in rows:
                for col in row:
                    if col not in a_headers:
                        raise ValueError(f"Unknown column {col!r} for sheet {a_sheet!r}")
        self._check_not_locked()
        wb = load_workbook(self.path)
        try:
            ws = wb[sheet]
            seen = -1
            target = None
            for r in range(2, ws.max_row + 1):
                values = [ws.cell(row=r, column=c).value for c in range(1, len(headers) + 1)]
                if all(v is None or v == "" for v in values):
                    continue
                seen += 1
                if seen == index:
                    target = r
                    break
            if target is None:
                raise KeyError(f"No row {index} in {sheet!r}")
            for col, value in changes.items():
                ws.cell(row=target, column=headers.index(col) + 1).value = _plain(value)
            for a_sheet, rows in appends.items():
                a_headers = SHEETS[a_sheet]
                for row in rows:
                    wb[a_sheet].append([_plain(row.get(h)) for h in a_headers])
            self._save_atomic(wb)
        finally:
            wb.close()

    def update_and_append(self, sheet: str, key_col: str, key: Any, changes: dict,
                          appends: dict[str, list[dict]],
                          expected: dict | None = None) -> None:
        """Update one row and append rows to other sheets in ONE load and ONE atomic
        save. `expected` (column -> value) is compare-and-set: checked against the stored
        row inside the same load; a mismatch raises StaleWrite and writes nothing.
        Everything is validated (columns, immutability, lock) before saving, so
        a failure leaves the workbook unchanged."""
        headers = self._check_sheet(sheet)
        expected = expected or {}
        for col in (key_col, *changes, *expected):
            if col not in headers:
                raise ValueError(f"Unknown column {col!r} for sheet {sheet!r}")
        append_headers = {}
        for a_sheet, rows in appends.items():
            a_headers = self._check_sheet(a_sheet)
            for row in rows:
                for col in row:
                    if col not in a_headers:
                        raise ValueError(f"Unknown column {col!r} for sheet {a_sheet!r}")
            append_headers[a_sheet] = a_headers
        if sheet in APPEND_ONLY_SHEETS:  # reject before even opening the file
            self._check_update_allowed(sheet, None, changes)
        self._check_not_locked()
        wb = load_workbook(self.path)
        try:
            ws = wb[sheet]
            key_idx = headers.index(key_col) + 1
            target = None
            for r in range(2, ws.max_row + 1):
                if ws.cell(row=r, column=key_idx).value == key:
                    target = r
                    break
            if target is None:
                raise KeyError(f"No row in {sheet!r} where {key_col} = {key!r}")
            status_idx = headers.index("status") + 1 if "status" in headers else None
            stored_status = ws.cell(row=target, column=status_idx).value if status_idx else None
            for col, want in expected.items():
                got = ws.cell(row=target, column=headers.index(col) + 1).value
                if (got in (None, "") and want in (None, "")) or got == _plain(want):
                    continue
                raise StaleWrite(
                    f"{sheet} row changed since it was read (column {col}); reload and retry."
                )
            self._check_update_allowed(sheet, stored_status, changes)
            for col, value in changes.items():
                ws.cell(row=target, column=headers.index(col) + 1).value = _plain(value)
            for a_sheet, rows in appends.items():
                for row in rows:
                    wb[a_sheet].append([_plain(row.get(h)) for h in append_headers[a_sheet]])
            self._save_atomic(wb)
        finally:
            wb.close()

    def delete_row_and_append(self, sheet: str, key_col: str, key: Any,
                              appends: dict[str, list[dict]],
                              expected: dict | None = None) -> None:
        """Physically delete one DRAFT Payroll_Records row and append rows (the audit
        entry) in ONE load and ONE atomic save. Only a row whose stored status is DRAFT
        may be deleted; every other sheet (including the append-only Payroll_Adjustments
        and Audit_Logs) is refused. `expected` is compare-and-set as in update_and_append.
        Everything is validated before saving, so a failure leaves the workbook unchanged."""
        headers = self._check_sheet(sheet)
        expected = expected or {}
        if sheet != "Payroll_Records":
            raise ImmutableRecord(f"Rows of {sheet} cannot be deleted.")
        for col in (key_col, *expected):
            if col not in headers:
                raise ValueError(f"Unknown column {col!r} for sheet {sheet!r}")
        append_headers = {}
        for a_sheet, rows in appends.items():
            a_headers = self._check_sheet(a_sheet)
            for row in rows:
                for col in row:
                    if col not in a_headers:
                        raise ValueError(f"Unknown column {col!r} for sheet {a_sheet!r}")
            append_headers[a_sheet] = a_headers
        self._check_not_locked()
        wb = load_workbook(self.path)
        try:
            ws = wb[sheet]
            key_idx = headers.index(key_col) + 1
            target = None
            for r in range(2, ws.max_row + 1):
                if ws.cell(row=r, column=key_idx).value == key:
                    target = r
                    break
            if target is None:
                raise KeyError(f"No row in {sheet!r} where {key_col} = {key!r}")
            stored_status = ws.cell(row=target, column=headers.index("status") + 1).value
            for col, want in expected.items():
                got = ws.cell(row=target, column=headers.index(col) + 1).value
                if (got in (None, "") and want in (None, "")) or got == _plain(want):
                    continue
                raise StaleWrite(
                    f"{sheet} row changed since it was read (column {col}); reload and retry."
                )
            if str(stored_status or "").strip().upper() != "DRAFT":
                raise ImmutableRecord(
                    f"Payroll is {stored_status}; only DRAFT payroll can be deleted."
                )
            ws.delete_rows(target)
            for a_sheet, rows in appends.items():
                for row in rows:
                    wb[a_sheet].append([_plain(row.get(h)) for h in append_headers[a_sheet]])
            self._save_atomic(wb)
        finally:
            wb.close()

    # ---- backup --------------------------------------------------------
    def backup(self) -> Path:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{self.path.stem}_{stamp}"
        dest = self.backup_dir / f"{base}.xlsx"
        n = 0
        while dest.exists():
            n += 1
            dest = self.backup_dir / f"{base}_{n}.xlsx"
        shutil.copy2(self.path, dest)
        return dest
