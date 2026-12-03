"""Attendance import wizard: select file, preview, map columns, validate, confirm.

ImportWizardModel holds the logic and talks only to attendance import functions. It never
touches PayrollService: an import never triggers payroll calculation.
"""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from payroll.domain.period_calc import Period
from payroll.services.attendance_service import ATTENDANCE_FIELDS
from payroll.ui.common import ATTENDANCE_LABELS, friendly_error

MAPPABLE = ("employee_id", *ATTENDANCE_FIELDS)
STEPS = ("Select file", "Preview", "Map columns", "Validation results", "Confirm")


def guess_mapping(headers: list[str]) -> dict[str, str]:
    """Pre-fill the mapping when a header equals a field name or its label."""
    mapping: dict[str, str] = {}
    lookup = {str(h).strip().casefold(): h for h in headers if h is not None}
    for f in MAPPABLE:
        label = "employee id" if f == "employee_id" else ATTENDANCE_LABELS[f].casefold()
        extra = ("emp no", "emp id", "employee no", "employee number") if f == "employee_id" else ()
        for cand in (f, f.replace("_", " "), label, *extra):
            if cand in lookup:
                mapping[f] = lookup[cand]
                break
    return mapping


class ImportWizardModel:
    def __init__(self, services, period: Period) -> None:
        self.services, self.period = services, period
        self.file: Path | None = None
        self.preview = None
        self.mapping: dict[str, str] = {}
        self.report = None
        self.import_id: str | None = None

    def choose_file(self, file: Path) -> None:
        self.preview = self.services.import_preview(Path(file))
        self.file = Path(file)
        self.mapping = guess_mapping(self.preview.headers)
        self.report = None

    def set_mapping(self, mapping: dict[str, str]) -> None:
        self.mapping = {k: v for k, v in mapping.items() if v}
        self.report = None

    def validate(self):
        if self.file is None:
            raise ValueError("Choose a file first.")
        self.report = self.services.import_validate(self.file, self.mapping, self.period)
        return self.report

    @property
    def confirm_enabled(self) -> bool:
        r = self.report
        return bool(r and not r.errors and r.accepted and not self.import_id)

    def confirm(self) -> str:
        if not self.confirm_enabled:
            raise ValueError("Fix every error and validate again before confirming.")
        self.import_id = self.services.import_confirm(self.report)
        return self.import_id


class ImportWizard(tk.Toplevel):
    def __init__(self, parent, services, period: Period, on_done=None) -> None:
        super().__init__(parent)
        self.title("Import attendance from Excel")
        self.model = ImportWizardModel(services, period)
        self.on_done = on_done
        self.combos: dict[str, ttk.Combobox] = {}
        self.geometry("760x520")
        self.step = ttk.Label(self, text=STEPS[0], font=("Segoe UI", 12, "bold"))
        self.step.pack(anchor="w", padx=10, pady=6)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=10)
        self.status = ttk.Label(self, text="", wraplength=700)
        self.status.pack(anchor="w", padx=10)
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=10, pady=8)
        ttk.Button(bar, text="1. Choose file...", command=self._choose).pack(side="left")
        ttk.Button(bar, text="3. Check file", command=self._validate).pack(side="left", padx=6)
        self.confirm_btn = ttk.Button(bar, text="Confirm import", command=self._confirm, state="disabled")
        self.confirm_btn.pack(side="left")
        ttk.Button(bar, text="Close", command=self.destroy).pack(side="right")

    def _clear(self) -> None:
        for w in self.body.winfo_children():
            w.destroy()

    def _choose(self) -> None:
        path = filedialog.askopenfilename(parent=self, filetypes=[("Excel workbook", "*.xlsx")])
        if not path:
            return
        try:
            self.model.choose_file(Path(path))
        except Exception as exc:  # shown to the user, nothing changed
            self.status.config(text=friendly_error(exc))
            return
        self._show_preview_and_mapping()

    def _show_preview_and_mapping(self) -> None:
        self._clear()
        self.step.config(text=f"{STEPS[1]} and {STEPS[2].lower()}")
        pv = self.model.preview
        tree = ttk.Treeview(self.body, columns=list(range(len(pv.headers))), show="headings", height=6)
        for i, h in enumerate(pv.headers):
            tree.heading(i, text=str(h))
            tree.column(i, width=90)
        for row in pv.rows:
            tree.insert("", "end", values=row)
        tree.pack(fill="x")
        grid = ttk.Frame(self.body)
        grid.pack(fill="x", pady=8)
        options = [""] + [str(h) for h in pv.headers if h is not None]
        self.combos = {}
        for n, f in enumerate(MAPPABLE):
            ttk.Label(grid, text="Employee ID *" if f == "employee_id" else ATTENDANCE_LABELS[f]).grid(
                row=n // 3, column=(n % 3) * 2, sticky="w", padx=4, pady=2)
            cb = ttk.Combobox(grid, values=options, width=14, state="readonly")
            cb.set(self.model.mapping.get(f, ""))
            cb.grid(row=n // 3, column=(n % 3) * 2 + 1, padx=4)
            self.combos[f] = cb

    def _validate(self) -> None:
        if self.model.file is None:
            self.status.config(text="Choose a file first.")
            return
        self.model.set_mapping({f: cb.get() for f, cb in self.combos.items()})
        try:
            report = self.model.validate()
        except Exception as exc:
            self.status.config(text=friendly_error(exc))
            return
        self._clear()
        self.step.config(text=STEPS[3])
        cols = ("row", "employee", "field", "problem")
        tree = ttk.Treeview(self.body, columns=cols, show="headings", height=12)
        for c, w in zip(cols, (50, 110, 130, 420)):
            tree.heading(c, text=c.title())
            tree.column(c, width=w)
        for e in report.errors:
            tree.insert("", "end", values=(e.row, e.employee_id, e.field, e.problem))
        tree.pack(fill="both", expand=True)
        for w in report.warnings:
            ttk.Label(self.body, text="Warning: " + w, foreground="#B45309").pack(anchor="w")
        self.status.config(text=(f"{report.rows_ok} rows are ready to import." if not report.errors
                                 else f"{len(report.errors)} problem(s) found. Fix the file and check again."))
        self.confirm_btn.config(state="normal" if self.model.confirm_enabled else "disabled")

    def _confirm(self) -> None:
        if not messagebox.askyesno("Confirm import", "Write these attendance rows to the database?", parent=self):
            return
        try:
            import_id = self.model.confirm()
        except Exception as exc:
            self.status.config(text=friendly_error(exc))
            return
        self.confirm_btn.config(state="disabled")
        self.step.config(text=STEPS[4])
        self.status.config(text=f"Import {import_id} saved. Payroll was not calculated.")
        if self.on_done:
            self.on_done()
