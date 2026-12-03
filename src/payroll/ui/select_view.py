"""Select employee and period (DESIGN.md screen 2)."""
import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

from payroll.domain.period_calc import Period, monthly_period, semi_monthly_periods
from payroll.ui.common import friendly_error


def available_periods(schedule: str, year: int, month: int) -> list[Period]:
    """Semi-monthly offers two cutoffs, monthly offers one."""
    s = str(schedule or "").strip().upper()
    if not isinstance(year, int) or not isinstance(month, int) or not 1 <= month <= 12 \
            or not 1900 <= year <= 9999:
        raise ValueError("Enter a valid year and month.")
    if s == "SEMI_MONTHLY":
        return list(semi_monthly_periods(year, month))
    if s == "MONTHLY":
        return [monthly_period(year, month)]
    raise ValueError("Pay schedule must be SEMI_MONTHLY or MONTHLY.")


def existing_payroll_warning(employee_id: str, period: Period, records: list[dict]) -> str | None:
    for r in records:
        if r["employee_id"] == employee_id and r["period_id"] == period.period_id:
            return (f"Payroll already exists for this employee and period "
                    f"(status {str(r['status']).title()}). Open it from the records list instead.")
    return None


def search_employees(employees: list[dict], text: str) -> list[dict]:
    t = text.strip().casefold()
    active = [e for e in employees if str(e["is_active"]).strip().lower() not in ("false", "0", "no")]
    if not t:
        return active
    return [e for e in active if t in f"{e['employee_id']} {e['last_name']} {e['first_name']}".casefold()]


class SelectView(ttk.Frame):
    def __init__(self, app, services) -> None:
        super().__init__(app.content)
        self.app, self.services = app, services
        self.periods: list[Period] = []
        self.search = tk.StringVar()
        today = date.today()
        self.year, self.month = tk.StringVar(value=str(today.year)), tk.StringVar(value=str(today.month))
        ttk.Label(self, text="Select employee and period", font=("Segoe UI", 13, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        ttk.Label(self, text="Search employee").grid(row=1, column=0, sticky="w")
        e = ttk.Entry(self, textvariable=self.search, width=24)
        e.grid(row=1, column=1, sticky="w")
        self.search.trace_add("write", lambda *_: self._fill())
        self.emp_list = tk.Listbox(self, height=8, width=48, exportselection=False)
        self.emp_list.grid(row=2, column=0, columnspan=3, sticky="w", pady=6)
        self.emp_list.bind("<<ListboxSelect>>", lambda _e: self._pick())
        ttk.Label(self, text="Year").grid(row=3, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.year, width=8).grid(row=3, column=1, sticky="w")
        ttk.Label(self, text="Month (1-12)").grid(row=4, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.month, width=8).grid(row=4, column=1, sticky="w")
        ttk.Button(self, text="Show periods", command=self._pick).grid(row=4, column=2, sticky="w")
        self.period_box = ttk.Combobox(self, state="readonly", width=44)
        self.period_box.grid(row=5, column=0, columnspan=3, sticky="w", pady=6)
        self.period_box.bind("<<ComboboxSelected>>", lambda _e: self._warn())
        self.warning = ttk.Label(self, foreground="#B45309", wraplength=480)
        self.warning.grid(row=6, column=0, columnspan=4, sticky="w")
        ttk.Button(self, text="Continue to attendance", command=self._go).grid(
            row=7, column=0, sticky="w", pady=10)
        self.employees = services.employees()
        self._fill()

    def _fill(self) -> None:
        self.shown = search_employees(self.employees, self.search.get())
        self.emp_list.delete(0, "end")
        for e in self.shown:
            self.emp_list.insert("end", f"{e['employee_id']}  {e['last_name']}, {e['first_name']}  ({e['pay_schedule']})")

    def _employee(self) -> dict | None:
        sel = self.emp_list.curselection()
        return self.shown[sel[0]] if sel else None

    def _pick(self) -> None:
        emp = self._employee()
        if not emp:
            return
        try:
            self.periods = available_periods(emp["pay_schedule"], int(self.year.get()), int(self.month.get()))
        except ValueError as exc:
            self.warning.config(text=friendly_error(exc))
            return
        self.period_box["values"] = [f"{p.period_id}  ({p.start} to {p.end})" for p in self.periods]
        self.period_box.current(0)
        self._warn()

    def _warn(self) -> None:
        emp, i = self._employee(), self.period_box.current()
        if emp and i >= 0:
            self.warning.config(text=existing_payroll_warning(
                emp["employee_id"], self.periods[i], self.services.payroll_records()) or "")

    def _go(self) -> None:
        emp, i = self._employee(), self.period_box.current()
        if not emp or i < 0:
            messagebox.showinfo("Select", "Pick an employee and a period first.")
            return
        self.app.show_attendance(emp["employee_id"], self.periods[i])
