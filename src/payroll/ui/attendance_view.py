"""Attendance screen: manual entry (with review/edit) and the import wizard entry point."""
import tkinter as tk
from tkinter import messagebox, ttk

from payroll.domain.period_calc import Period
from payroll.services.attendance_service import ATTENDANCE_FIELDS
from payroll.ui.common import ATTENDANCE_LABELS, friendly_error, parse_attendance
from payroll.ui.import_wizard import ImportWizard


class AttendanceView(ttk.Frame):
    def __init__(self, app, services, employee_id: str, period: Period) -> None:
        super().__init__(app.content)
        self.app, self.services, self.employee_id, self.period = app, services, employee_id, period
        ttk.Label(self, text=f"Attendance: {employee_id}, {period.period_id} "
                             f"({period.start} to {period.end})",
                  font=("Segoe UI", 13, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        self.vars = {f: tk.StringVar() for f in ATTENDANCE_FIELDS}
        existing = services.attendance(employee_id, period.period_id)
        for n, f in enumerate(ATTENDANCE_FIELDS):
            ttk.Label(self, text=ATTENDANCE_LABELS[f]).grid(row=1 + n // 2, column=(n % 2) * 2, sticky="w", padx=4, pady=3)
            ttk.Entry(self, textvariable=self.vars[f], width=10).grid(row=1 + n // 2, column=(n % 2) * 2 + 1, padx=4)
            if existing is not None:
                self.vars[f].set(str(getattr(existing, f)))
        self.note = ttk.Label(self, text="Existing attendance loaded. Saving replaces it while payroll is still a draft."
                              if existing else "No attendance saved yet for this period.", wraplength=520)
        self.note.grid(row=8, column=0, columnspan=4, sticky="w", pady=6)
        bar = ttk.Frame(self)
        bar.grid(row=9, column=0, columnspan=4, sticky="w")
        ttk.Button(bar, text="Save attendance", command=self._save).pack(side="left")
        ttk.Button(bar, text="Import from Excel...", command=self._import).pack(side="left", padx=6)
        if services.can("edit_draft"):
            ttk.Button(bar, text="Create / open payroll draft", command=self._payroll).pack(side="left")

    def _save(self) -> bool:
        current = next((r for r in self.services.payroll_records()
                        if r["employee_id"] == self.employee_id and r["period_id"] == self.period.period_id), None)
        if current and str(current["status"]).strip().upper() != "DRAFT":
            messagebox.showinfo("Attendance", "Payroll for this period is no longer a draft. "
                                "An approver must Return it to Draft before attendance can change.")
            return False
        try:
            self.services.save_attendance(self.employee_id, self.period, parse_attendance(
                {f: v.get() for f, v in self.vars.items()}))
        except Exception as exc:
            messagebox.showerror("Attendance", friendly_error(exc))
            return False
        self.note.config(text="Attendance saved. Payroll has not been calculated yet.")
        return True

    def _import(self) -> None:
        ImportWizard(self, self.services, self.period,
                     on_done=lambda: self.app.show_attendance(self.employee_id, self.period))

    def _payroll(self) -> None:
        existing = next((r for r in self.services.payroll_records()
                         if r["employee_id"] == self.employee_id and r["period_id"] == self.period.period_id), None)
        status = str(existing["status"]).strip().upper() if existing else ""
        if existing and status not in ("DRAFT",):
            self.app.show_review(existing["payroll_id"])  # nothing was edited here
            return
        if not self._save():
            return
        if existing:  # draft already exists: attendance changed, so recalculate it
            try:
                self.services.recalculate(existing["payroll_id"])
            except Exception as exc:
                messagebox.showerror("Payroll", friendly_error(exc))
                return
            self.app.show_review(existing["payroll_id"])
            return
        try:
            pid = self.services.create_payroll(self.employee_id, self.period)
        except Exception as exc:
            messagebox.showerror("Payroll", friendly_error(exc))
            return
        self.app.show_review(pid)
