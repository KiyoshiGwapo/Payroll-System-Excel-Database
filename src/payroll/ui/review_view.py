"""Earnings and deductions review, calculation and workflow buttons (DESIGN.md screens 6-7)."""
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from payroll.ui.actions import actions_for_status, finalize_confirmation
from payroll.ui.common import fmt_money, friendly_error, parse_decimal
from payroll.ui.status_badge import badge_style, badge_text

EARNINGS = (("basic_salary", "Basic salary"), ("ot_pay", "Overtime"), ("nd_pay", "Night differential"),
            ("holiday_pay", "Holiday pay"), ("rest_day_pay", "Rest day pay"),
            ("other_earnings", "Other earnings"), ("gross_salary", "GROSS SALARY"))
DEDUCTIONS = (("sss_ee", "SSS (employee)"), ("philhealth_ee", "PhilHealth (employee)"),
              ("pagibig_ee", "Pag-IBIG (employee)"), ("withholding_tax", "Withholding tax"),
              ("late_deduction", "Late"), ("undertime_deduction", "Undertime"),
              ("absence_deduction", "Absences"), ("other_deductions", "Other deductions"),
              ("total_deductions", "TOTAL DEDUCTIONS"))
EMPLOYER = (("sss_er", "SSS (employer)"), ("sss_ec", "SSS EC"),
            ("philhealth_er", "PhilHealth (employer)"), ("pagibig_er", "Pag-IBIG (employer)"))


class ReviewView(ttk.Frame):
    def __init__(self, app, services, payroll_id: str) -> None:
        super().__init__(app.content)
        self.app, self.services, self.payroll_id = app, services, payroll_id
        self.row = next(r for r in services.payroll_records() if r["payroll_id"] == payroll_id)
        st = str(self.row["status"]).strip().upper()
        self.status = st
        head = ttk.Frame(self)
        head.pack(fill="x")
        ttk.Label(head, text=f"{self.row['employee_id']}  |  {self.row['period_id']}",
                  font=("Segoe UI", 13, "bold")).pack(side="left")
        tk.Label(head, text=" " + badge_text(st) + " ", fg="white", bg=badge_style(st).color).pack(side="left", padx=10)
        cols = ttk.Frame(self)
        cols.pack(fill="x", pady=8)
        self.other = {}
        for c, (title, fields) in enumerate((("Earnings", EARNINGS), ("Deductions", DEDUCTIONS),
                                             ("Employer shares (not on payslip)", EMPLOYER))):
            f = ttk.LabelFrame(cols, text=title)
            f.grid(row=0, column=c, sticky="n", padx=6)
            for r, (key, label) in enumerate(fields):
                ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=4)
                ttk.Label(f, text=fmt_money(self.row[key]), anchor="e", width=12).grid(row=r, column=1, padx=4)
        ttk.Label(self, text=f"NET TAKE-HOME PAY:  PHP {fmt_money(self.row['net_pay'])}",
                  font=("Segoe UI", 12, "bold")).pack(anchor="w")
        acts = actions_for_status(st, services.role)
        if st == "DRAFT" and ("edit_other_items" in acts):
            e = ttk.LabelFrame(self, text="Other earnings and deductions (draft only)")
            e.pack(fill="x", pady=8)
            self.oe, self.od = tk.StringVar(value=fmt_money(self.row["other_earnings"]).replace(",", "")), \
                tk.StringVar(value=fmt_money(self.row["other_deductions"]).replace(",", ""))
            ttk.Label(e, text="Other earnings").grid(row=0, column=0, padx=4)
            ttk.Entry(e, textvariable=self.oe, width=12).grid(row=0, column=1)
            ttk.Label(e, text="Other deductions").grid(row=0, column=2, padx=4)
            ttk.Entry(e, textvariable=self.od, width=12).grid(row=0, column=3)
            ttk.Button(e, text="Save and recalculate", command=self._set_other).grid(row=0, column=4, padx=8)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=10)
        labels = {
            "edit_attendance": ("Edit attendance", self._attendance), "recalculate": ("Recalculate", self._recalc),
            "mark_reviewed": ("Mark as Reviewed", lambda: self._do(self.services.review)),
            "delete": ("Delete draft", self._delete), "return_to_draft": ("Return to Draft", self._return),
            "finalize": ("Finalize...", self._finalize), "print": ("Payslip (PDF)", self._payslip),
            "export": ("Export payslip", self._payslip), "add_adjustment": ("Add Adjustment", self._adjust),
            "view_adjustments": ("Adjustment history", self._adjust),
        }
        shown = set()
        for a in acts:
            if a in labels and labels[a][0] not in shown and a != "edit_other_items":
                shown.add(labels[a][0])
                ttk.Button(bar, text=labels[a][0], command=labels[a][1]).pack(side="left", padx=3)
        if "view" in acts or st == "DRAFT":
            ttk.Button(bar, text="Payslip preview", command=self._payslip).pack(side="left", padx=3) \
                if "Payslip (PDF)" not in shown else None
        ttk.Button(bar, text="Back to list", command=app.show_records).pack(side="right")

    def _reload(self) -> None:
        self.app.show_review(self.payroll_id)

    def _do(self, fn, *args) -> None:
        try:
            fn(self.payroll_id, *args)
        except Exception as exc:
            messagebox.showerror("Payroll", friendly_error(exc))
            return
        self._reload()

    def _attendance(self) -> None:
        from payroll.services.payroll_service import period_from_id
        self.app.show_attendance(self.row["employee_id"], period_from_id(self.row["period_id"]))

    def _recalc(self) -> None:
        self._do(self.services.recalculate)

    def _set_other(self) -> None:
        try:
            oe = parse_decimal(self.oe.get(), "Other earnings")
            od = parse_decimal(self.od.get(), "Other deductions")
        except ValueError as exc:
            messagebox.showerror("Payroll", str(exc))
            return
        self._do(self.services.set_other_items, oe, od)

    def _delete(self) -> None:
        if messagebox.askyesno("Delete draft", "Delete this draft? The deletion is recorded in the audit trail."):
            try:
                self.services.delete_draft(self.payroll_id)
            except Exception as exc:
                messagebox.showerror("Payroll", friendly_error(exc))
                return
            self.app.show_records()

    def _return(self) -> None:
        note = simpledialog.askstring("Return to Draft", "Optional note:", parent=self)
        if note is None:
            return
        self._do(self.services.return_to_draft, note)

    def _finalize(self) -> None:
        if messagebox.askyesno("Finalize", finalize_confirmation(self.row["employee_id"], self.row["period_id"])):
            self._do(self.services.finalize)

    def _payslip(self) -> None:
        self.app.show_payslip(self.payroll_id)

    def _adjust(self) -> None:
        self.app.show_adjustments(self.payroll_id)
