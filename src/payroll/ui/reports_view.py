"""Read-only reports: payroll summary and statutory contributions (EE and ER separate)."""
import tkinter as tk
from tkinter import ttk

from payroll.ui.common import fmt_money, friendly_error

STAT_COLS = ("employee_id", "sss_ee", "sss_er", "sss_ec", "philhealth_ee", "philhealth_er",
             "pagibig_ee", "pagibig_er")


def summary_lines(summary) -> list[tuple]:
    """Rows for the summary table, then one totals row (original, adjustments, effective)."""
    rows = [(r.employee_id, r.status, fmt_money(r.original_net_pay), fmt_money(r.adjustment_total),
             fmt_money(r.effective_net_pay)) for r in summary.rows]
    rows.append(("TOTAL", "", fmt_money(summary.original_total), fmt_money(summary.adjustment_total),
                 fmt_money(summary.grand_total)))
    return rows


def statutory_lines(report: list[dict]) -> list[tuple]:
    """The service returns employees then a TOTAL sentinel row; keep it as the last line."""
    return [tuple(r["employee_id"] if c == "employee_id" else fmt_money(r.get(c)) for c in STAT_COLS)
            for r in report]


class ReportsView(ttk.Frame):
    def __init__(self, app, services) -> None:
        super().__init__(app.content)
        self.services = services
        self.key = tk.StringVar()
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=4)
        ttk.Label(bar, text="Period (e.g. 2026-12-A) or month (2026-12)").pack(side="left")
        ttk.Entry(bar, textvariable=self.key, width=14).pack(side="left", padx=6)
        ttk.Button(bar, text="Payroll summary", command=self._summary).pack(side="left")
        ttk.Button(bar, text="Statutory report", command=self._statutory).pack(side="left", padx=6)
        self.msg = ttk.Label(self, text="Draft and reviewed payroll is not included.")
        self.msg.pack(anchor="w")
        self.tree = ttk.Treeview(self, show="headings", height=20)
        self.tree.pack(fill="both", expand=True)

    def _show(self, cols, rows) -> None:
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = cols
        for c in cols:
            self.tree.heading(c, text=c.replace("_", " ").title())
            self.tree.column(c, width=110, anchor="w")
        for r in rows:
            self.tree.insert("", "end", values=r)

    def _summary(self) -> None:
        try:
            s = self.services.reports().payroll_summary(self.key.get().strip())
        except Exception as exc:
            self.msg.config(text=friendly_error(exc))
            return
        self.msg.config(text="Overlapping adjustments: see the adjustment screen." if s.warnings else "")
        self._show(("employee", "status", "original net", "adjustments", "effective net"), summary_lines(s))

    def _statutory(self) -> None:
        try:
            rep = self.services.reports().statutory_report(self.key.get().strip())
        except Exception as exc:
            self.msg.config(text=friendly_error(exc))
            return
        self.msg.config(text="")
        self._show(STAT_COLS, statutory_lines(rep))
