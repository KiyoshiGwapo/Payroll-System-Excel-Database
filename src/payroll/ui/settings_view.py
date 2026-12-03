"""Settings: configuration rows with a "verified" checkbox, and user management (admin)."""
import tkinter as tk
from tkinter import messagebox, ttk

from payroll.domain.tables import row_is_verified
from payroll.services.config_service import CONFIG_SHEETS, ROLES
from payroll.ui.common import friendly_error


def describe_row(sheet: str, row: dict) -> str:
    """One readable line per config row (no personal data in config sheets)."""
    skip = {"_index", "verified_by", "verified_at"}
    return "  ".join(f"{k}={'' if v is None else v}" for k, v in row.items() if k not in skip)


class SettingsView(ttk.Frame):
    def __init__(self, app, services) -> None:
        super().__init__(app.content)
        self.app, self.services = app, services
        ttk.Label(self, text="Settings", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(self, text="Tick a row only after checking it against the official source. "
                             "Payroll cannot be finalized while required tables are unverified.",
                  wraplength=760).pack(anchor="w", pady=4)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self.tabs: dict[str, ttk.Frame] = {}
        for sheet in CONFIG_SHEETS:
            self._build_sheet(sheet)
        self._build_users()

    def _build_sheet(self, sheet: str) -> None:
        outer = ttk.Frame(self.nb)
        self.nb.add(outer, text=sheet.replace("_", " "))
        canvas = tk.Canvas(outer, height=380, highlightthickness=0)
        bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda _e, c=canvas: c.configure(scrollregion=c.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.vars: dict = getattr(self, "vars", {})
        for row in self.services.config_rows(sheet):
            i = row["_index"]
            var = tk.BooleanVar(value=row_is_verified(row))
            self.vars[(sheet, i)] = var
            if "verified_by" in row:
                who = f" (by {row['verified_by']})" if row_is_verified(row) else ""
                ttk.Checkbutton(inner, text="verified" + who, variable=var,
                                command=lambda s=sheet, n=i: self._toggle(s, n)).grid(row=i, column=0, sticky="w")
            ttk.Label(inner, text=describe_row(sheet, row), wraplength=640).grid(row=i, column=1, sticky="w")

    def _toggle(self, sheet: str, index: int) -> None:
        var = self.vars[(sheet, index)]
        try:
            self.services.set_verified(sheet, index, var.get())
        except Exception as exc:
            var.set(not var.get())
            messagebox.showerror("Settings", friendly_error(exc))

    def _build_users(self) -> None:
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Users")
        self.user, self.full, self.role = tk.StringVar(), tk.StringVar(), tk.StringVar(value="HR_STAFF")
        for r, (label, w) in enumerate((("Username", ttk.Entry(f, textvariable=self.user)),
                                        ("Full name", ttk.Entry(f, textvariable=self.full)),
                                        ("Role", ttk.Combobox(f, textvariable=self.role, values=ROLES, state="readonly")))):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=6, pady=4)
            w.grid(row=r, column=1, sticky="w")
        ttk.Button(f, text="Add user", command=self._add_user).grid(row=3, column=1, sticky="w", pady=6)
        self.user_msg = ttk.Label(f, text="")
        self.user_msg.grid(row=4, column=0, columnspan=2, sticky="w", padx=6)

    def _add_user(self) -> None:
        try:
            uid = self.services.add_user(self.user.get(), self.full.get(), self.role.get())
        except Exception as exc:
            self.user_msg.config(text=friendly_error(exc))
            return
        self.user_msg.config(text=f"User {uid} added.")
        self.user.set("")
        self.full.set("")
