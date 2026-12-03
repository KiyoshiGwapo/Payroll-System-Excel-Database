"""Adjustments for FINALIZED/ADJUSTED payroll: preview, add, history (DESIGN.md screen 9)."""
import tkinter as tk
from decimal import Decimal
from tkinter import messagebox, ttk

from payroll.domain.money import money
from payroll.services.adjustment_service import ADJUSTABLE_FIELDS
from payroll.services.report_service import COMPONENT_FIELDS
from payroll.ui.common import fmt_money, friendly_error, parse_decimal

OVERLAP_WARNING = ("Both net pay and one of its components are adjusted for this payroll. "
                   "Reports use the net pay adjustment alone, so the component adjustments "
                   "will not be added again. Check that this is what you intend.")


class AdjustmentModel:
    """Logic for the adjustment form, separate from the window so it can be tested."""

    def __init__(self, services, payroll_id: str) -> None:
        self.services, self.payroll_id = services, payroll_id

    def history(self) -> list[dict]:
        return self.services.adjustments(self.payroll_id)

    def preview(self, field_name: str, amount_text: str) -> dict:
        if field_name not in ADJUSTABLE_FIELDS:
            raise ValueError("Pick a field to adjust.")
        amount = parse_decimal(amount_text, "Adjustment amount", allow_blank_zero=False)
        if amount == 0:
            raise ValueError("Adjustment amount cannot be zero.")
        before = self.services.effective_value(self.payroll_id, field_name)
        used = {a["field_name"] for a in self.history()} | {field_name}
        overlap = "net_pay" in used and bool(used & COMPONENT_FIELDS)
        return {
            "before": before, "after": money(before + amount), "amount": amount,
            "net_pay_impact": money(amount * ADJUSTABLE_FIELDS[field_name]),
            "warning": OVERLAP_WARNING if overlap else None,
        }

    def submit(self, field_name: str, amount_text: str, reason: str, description: str) -> str:
        if not str(reason or "").strip():
            raise ValueError("A reason is required.")
        amount = parse_decimal(amount_text, "Adjustment amount", allow_blank_zero=False)
        return self.services.add_adjustment(self.payroll_id, field_name, amount, reason, description)


class AdjustmentView(ttk.Frame):
    def __init__(self, app, services, payroll_id: str) -> None:
        super().__init__(app.content)
        self.app, self.payroll_id = app, payroll_id
        self.model = AdjustmentModel(services, payroll_id)
        ttk.Label(self, text="Adjustments", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        hist = ttk.Treeview(self, columns=("id", "field", "amount", "impact", "reason", "by"), show="headings", height=6)
        for c, w in zip(("id", "field", "amount", "impact", "reason", "by"), (90, 130, 90, 90, 220, 90)):
            hist.heading(c, text=c.title())
            hist.column(c, width=w)
        for a in self.model.history():
            hist.insert("", "end", values=(a["adjustment_id"], a["field_name"], fmt_money(a["adjustment_amount"]),
                                           fmt_money(a["net_pay_impact"]), a["reason"], a["adjusted_by"]))
        hist.pack(fill="x", pady=6)
        if not services.can("adjust"):
            ttk.Label(self, text="Only an approver can add adjustments.").pack(anchor="w")
        else:
            form = ttk.LabelFrame(self, text="Add adjustment")
            form.pack(fill="x", pady=6)
            self.field, self.amount = tk.StringVar(), tk.StringVar()
            self.reason, self.desc = tk.StringVar(), tk.StringVar()
            for r, (label, widget) in enumerate((
                ("Field", ttk.Combobox(form, textvariable=self.field, state="readonly", width=22,
                                       values=sorted(ADJUSTABLE_FIELDS))),
                ("Amount (+ or -)", ttk.Entry(form, textvariable=self.amount, width=14)),
                ("Reason (required)", ttk.Entry(form, textvariable=self.reason, width=44)),
                ("Description", ttk.Entry(form, textvariable=self.desc, width=44)),
            )):
                ttk.Label(form, text=label).grid(row=r, column=0, sticky="w", padx=4, pady=2)
                widget.grid(row=r, column=1, sticky="w")
            self.out = ttk.Label(form, text="", wraplength=520)
            self.out.grid(row=4, column=0, columnspan=2, sticky="w", padx=4)
            bar = ttk.Frame(form)
            bar.grid(row=5, column=0, columnspan=2, sticky="w", pady=4)
            ttk.Button(bar, text="Preview", command=self._preview).pack(side="left")
            ttk.Button(bar, text="Save adjustment", command=self._save).pack(side="left", padx=6)
        ttk.Button(self, text="Back", command=lambda: app.show_review(payroll_id)).pack(anchor="e", pady=6)

    def _preview(self) -> bool:
        try:
            p = self.model.preview(self.field.get(), self.amount.get())
        except Exception as exc:
            self.out.config(text=friendly_error(exc))
            return False
        text = (f"Before: {fmt_money(p['before'])}   After: {fmt_money(p['after'])}   "
                f"Net pay impact: {fmt_money(p['net_pay_impact'])}")
        self.out.config(text=text + ("\n" + p["warning"] if p["warning"] else ""))
        return True

    def _save(self) -> None:
        if not self._preview():
            return
        if not messagebox.askyesno("Add adjustment", "Save this adjustment? It cannot be removed later."):
            return
        try:
            self.model.submit(self.field.get(), self.amount.get(), self.reason.get(), self.desc.get())
        except Exception as exc:
            messagebox.showerror("Adjustment", friendly_error(exc))
            return
        self.app.show_adjustments(self.payroll_id)
