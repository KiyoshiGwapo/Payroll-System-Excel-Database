"""Payslip screen: save the PDF to exports/ and open it for viewing or printing."""
import os
from pathlib import Path
from tkinter import messagebox, ttk

from payroll.ui.common import friendly_error


def export_payslip(services, payroll_id: str, out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    return services.render_payslip(payroll_id, out_dir)


class PayslipView(ttk.Frame):
    def __init__(self, app, services, payroll_id: str, out_dir: Path) -> None:
        super().__init__(app.content)
        self.app, self.services, self.payroll_id, self.out_dir = app, services, payroll_id, out_dir
        status = next(r["status"] for r in services.payroll_records() if r["payroll_id"] == payroll_id)
        ttk.Label(self, text="Payslip", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        note = ("Final payslip." if str(status).upper() in ("FINALIZED", "ADJUSTED")
                else "This payroll is not final yet, so the PDF is marked NOT FINAL.")
        ttk.Label(self, text=note, wraplength=520).pack(anchor="w", pady=6)
        self.msg = ttk.Label(self, text="", wraplength=520)
        self.msg.pack(anchor="w", pady=6)
        bar = ttk.Frame(self)
        bar.pack(anchor="w")
        ttk.Button(bar, text="Save PDF and open", command=self._make).pack(side="left")
        ttk.Button(bar, text="Back", command=lambda: app.show_review(payroll_id)).pack(side="left", padx=6)

    def _make(self) -> None:
        try:
            path = export_payslip(self.services, self.payroll_id, self.out_dir)
        except Exception as exc:
            messagebox.showerror("Payslip", friendly_error(exc))
            return
        self.msg.config(text=f"Saved: {path}")
        try:
            os.startfile(path)  # type: ignore[attr-defined]  # Windows only; open for print
        except (AttributeError, OSError):
            pass
