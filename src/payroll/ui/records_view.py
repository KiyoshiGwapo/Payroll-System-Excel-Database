"""Home screen: payroll records with filters and status badges."""
import tkinter as tk
from tkinter import ttk

from payroll.ui.actions import actions_for_status
from payroll.ui.common import fmt_money
from payroll.ui.status_badge import badge_style, badge_text


def filter_records(records: list[dict], period_id: str = "", status: str = "",
                   employee: str = "") -> list[dict]:
    """Filter by period, status and employee (id or name part). Blank = no filter."""
    emp = employee.strip().casefold()
    out = []
    for r in records:
        if period_id and r["period_id"] != period_id:
            continue
        if status and str(r["status"]).strip().upper() != status.strip().upper():
            continue
        if emp and emp not in str(r["employee_id"]).casefold():
            continue
        out.append(r)
    return sorted(out, key=lambda r: (str(r["period_id"]), str(r["employee_id"])), reverse=True)


def delete_allowed(status, role: str | None = None) -> bool:
    return "delete" in actions_for_status(status, role)


class RecordsView(ttk.Frame):
    """RecordsView(app, services): list with filters. `app` supplies open_payroll(id) and
    new_payroll(); `services` is the signed-in SecuredServices."""

    COLUMNS = ("status", "payroll_id", "employee", "period_id", "net_pay")

    def __init__(self, app, services) -> None:
        super().__init__(app.content)
        self.app, self.services = app, services
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        self.period_var, self.status_var, self.emp_var = tk.StringVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(bar, text="Period").pack(side="left")
        ttk.Entry(bar, textvariable=self.period_var, width=10).pack(side="left", padx=(2, 8))
        ttk.Label(bar, text="Status").pack(side="left")
        ttk.Combobox(bar, textvariable=self.status_var, width=11, state="readonly",
                     values=["", "DRAFT", "REVIEWED", "FINALIZED", "ADJUSTED"]).pack(side="left", padx=(2, 8))
        ttk.Label(bar, text="Employee").pack(side="left")
        ttk.Entry(bar, textvariable=self.emp_var, width=14).pack(side="left", padx=(2, 8))
        ttk.Button(bar, text="Filter", command=self.refresh).pack(side="left")
        if services.can("edit_draft"):
            ttk.Button(bar, text="New Payroll", command=app.show_select).pack(side="right")
        self.tree = ttk.Treeview(self, columns=self.COLUMNS, show="headings", height=18)
        for c, w in zip(self.COLUMNS, (110, 190, 130, 90, 110)):
            self.tree.heading(c, text=c.replace("_", " ").title())
            self.tree.column(c, width=w, anchor="e" if c == "net_pay" else "w")
        for status in ("DRAFT", "REVIEWED", "FINALIZED", "ADJUSTED"):
            self.tree.tag_configure(status, foreground=badge_style(status).color)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self._open)
        ttk.Button(self, text="Open selected", command=self._open).pack(anchor="e", pady=6)
        self.refresh()

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        names = {e["employee_id"]: f"{e['employee_id']} {e['last_name'] or ''}".strip()
                 for e in self.services.employees()}
        rows = filter_records(self.services.payroll_records(), self.period_var.get(),
                              self.status_var.get(), self.emp_var.get())
        for r in rows:
            st = str(r["status"]).strip().upper()
            self.tree.insert("", "end", iid=r["payroll_id"], tags=(st,), values=(
                badge_text(st), r["payroll_id"], names.get(r["employee_id"], r["employee_id"]),
                r["period_id"], fmt_money(r["net_pay"])))

    def _open(self, _event=None) -> None:
        sel = self.tree.selection()
        if sel:
            self.app.show_review(sel[0])
