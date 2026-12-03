"""App shell: sign-in, navigation and screen switching."""
import tkinter as tk
from tkinter import messagebox, ttk

from payroll import config
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.access import LoginError, open_session
from payroll.ui.adjustment_view import AdjustmentView
from payroll.ui.attendance_view import AttendanceView
from payroll.ui.audit_view import AuditView
from payroll.ui.payslip_view import PayslipView
from payroll.ui.records_view import RecordsView
from payroll.ui.reports_view import ReportsView
from payroll.ui.review_view import ReviewView
from payroll.ui.select_view import SelectView
from payroll.ui.settings_view import SettingsView
from payroll.ui.common import friendly_error
from payroll.ui.theme import (FONT_TITLE, DANGER, PRIMARY_DARK, apply_theme,
                              nav_style, nav_text)


class App(tk.Tk):
    def __init__(self, repo: ExcelRepository, fixed_user: str | None = None,
                 demo: bool = False) -> None:
        """Identity is the Windows username (decision D8): `fixed_user`, no typing allowed.
        Only a demo workbook (`demo=True`) shows a username box, so nobody can sign in
        as someone else on a real database."""
        super().__init__()
        self.fixed_user, self.demo = fixed_user, demo
        self.title("HR Payroll")
        self.geometry("980x640")
        self.repo = repo
        self.services = None
        apply_theme(self)
        self.nav = ttk.Frame(self, style="Nav.TFrame")
        self.nav.pack(fill="x")
        self.content = ttk.Frame(self)
        self.content.pack(fill="both", expand=True, padx=8, pady=4)
        self.current: ttk.Frame | None = None
        self._sign_in_screen()
        if fixed_user and not demo:
            self.username.set(fixed_user)
            self._login()

    # ---- sign in -------------------------------------------------------
    def _sign_in_screen(self) -> None:
        self._swap(None)
        f = ttk.Frame(self.content)
        ttk.Label(f, text="HR Payroll - sign in", font=FONT_TITLE, foreground=PRIMARY_DARK).grid(row=0, column=0, columnspan=2, pady=8)
        ttk.Label(f, text="Username").grid(row=1, column=0, padx=4)
        self.username = tk.StringVar()
        entry = ttk.Entry(f, textvariable=self.username, width=22)
        if not self.demo:
            entry.state(["disabled"])  # real data: identity comes from Windows, not typing
        entry.grid(row=1, column=1)
        entry.bind("<Return>", lambda _e: self._login())
        ttk.Button(f, text="Sign in", command=self._login).grid(row=2, column=1, sticky="w", pady=8)
        self.login_msg = ttk.Label(f, text="", foreground=DANGER, wraplength=420)
        self.login_msg.grid(row=3, column=0, columnspan=2)
        f.pack(pady=60)
        entry.focus_set()
        self.current = f

    def _login(self) -> None:
        try:
            self.services = open_session(self.repo, self.username.get())
        except LoginError as exc:
            self.login_msg.config(text=str(exc))
            return
        except Exception as exc:
            self.login_msg.config(text=friendly_error(exc))
            return
        self._build_nav()
        self.show_records()

    def _build_nav(self) -> None:
        for w in self.nav.winfo_children():
            w.destroy()
        s = self.services
        ttk.Label(self.nav, text=f"👤  {s.user} ({s.role})", style="Nav.TLabel", padding=(8, 0)).pack(side="right")
        ttk.Button(self.nav, text=nav_text("Payroll Records"), style=nav_style("Payroll Records"), command=self.show_records).pack(side="left", padx=2)
        if s.can("edit_draft"):
            ttk.Button(self.nav, text=nav_text("New Payroll"), style=nav_style("New Payroll"), command=self.show_select).pack(side="left", padx=2)
        ttk.Button(self.nav, text=nav_text("Reports"), style=nav_style("Reports"), command=self.show_reports).pack(side="left", padx=2)
        if s.can("view_audit"):
            ttk.Button(self.nav, text=nav_text("Audit Trail"), style=nav_style("Audit Trail"), command=self.show_audit).pack(side="left", padx=2)
        if s.can("manage_settings"):
            ttk.Button(self.nav, text=nav_text("Settings"), style=nav_style("Settings"), command=self.show_settings).pack(side="left", padx=2)
        ttk.Button(self.nav, text=nav_text("Sign out"), style=nav_style("Sign out"), command=self._sign_out).pack(side="right", padx=2)

    def _sign_out(self) -> None:
        if self.fixed_user and not self.demo:
            self.destroy()  # the identity cannot change inside one session
            return
        self.services = None
        for w in self.nav.winfo_children():
            w.destroy()
        self._sign_in_screen()

    # ---- screens -------------------------------------------------------
    def _swap(self, frame: ttk.Frame | None) -> None:
        if self.current is not None:
            self.current.destroy()
        self.current = frame
        if frame is not None:
            frame.pack(fill="both", expand=True)

    def _show(self, factory) -> None:
        try:
            self._swap(factory())
        except Exception as exc:
            messagebox.showerror("HR Payroll", friendly_error(exc))

    def show_records(self) -> None:
        self._show(lambda: RecordsView(self, self.services))

    def show_select(self) -> None:
        self._show(lambda: SelectView(self, self.services))

    def show_attendance(self, employee_id, period) -> None:
        self._show(lambda: AttendanceView(self, self.services, employee_id, period))

    def show_review(self, payroll_id: str) -> None:
        self._show(lambda: ReviewView(self, self.services, payroll_id))

    def show_payslip(self, payroll_id: str) -> None:
        self._show(lambda: PayslipView(self, self.services, payroll_id, config.EXPORT_DIR))

    def show_adjustments(self, payroll_id: str) -> None:
        self._show(lambda: AdjustmentView(self, self.services, payroll_id))

    def show_reports(self) -> None:
        self._show(lambda: ReportsView(self, self.services))

    def show_audit(self) -> None:
        self._show(lambda: AuditView(self, self.services))

    def show_settings(self) -> None:
        self._show(lambda: SettingsView(self, self.services))
