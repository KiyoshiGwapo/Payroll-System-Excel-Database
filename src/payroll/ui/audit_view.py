"""Audit trail viewer: HR_APPROVER and ADMIN only (checked in the service layer)."""
from tkinter import ttk

from payroll.services.access import PermissionDenied


def filter_audit(rows: list[dict], text: str = "", action: str = "") -> list[dict]:
    t = text.strip().casefold()
    out = []
    for r in rows:
        if action and r["action"] != action:
            continue
        if t and t not in " ".join(str(r[k] or "") for k in
                                   ("user_id", "entity_id", "employee_id", "details")).casefold():
            continue
        out.append(r)
    return list(reversed(out))  # newest first


class AuditModel:
    def __init__(self, services) -> None:
        if not services.can("view_audit"):
            raise PermissionDenied("Only an approver or administrator can view the audit trail.")
        self.services = services

    def rows(self, text: str = "", action: str = "") -> list[dict]:
        return filter_audit(self.services.audit_log(), text, action)


class AuditView(ttk.Frame):
    COLS = ("timestamp", "user_id", "action", "entity_id", "employee_id", "previous_status", "new_status", "details")

    def __init__(self, app, services) -> None:
        super().__init__(app.content)
        self.model = AuditModel(services)
        import tkinter as tk
        self.text, self.action = tk.StringVar(), tk.StringVar()
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=4)
        ttk.Label(bar, text="Search").pack(side="left")
        ttk.Entry(bar, textvariable=self.text, width=22).pack(side="left", padx=4)
        ttk.Label(bar, text="Action").pack(side="left")
        ttk.Combobox(bar, textvariable=self.action, width=16, state="readonly",
                     values=["", "STATUS_CHANGE", "ADJUSTMENT", "IMPORT", "CONFIG_CHANGE", "DELETE_DRAFT"]).pack(side="left", padx=4)
        ttk.Button(bar, text="Filter", command=self.refresh).pack(side="left")
        self.tree = ttk.Treeview(self, columns=self.COLS, show="headings", height=20)
        for c in self.COLS:
            self.tree.heading(c, text=c.replace("_", " ").title())
            self.tree.column(c, width=300 if c == "details" else 100)
        self.tree.pack(fill="both", expand=True)
        self.refresh()

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for r in self.model.rows(self.text.get(), self.action.get()):
            self.tree.insert("", "end", values=[r[c] if r[c] is not None else "" for c in self.COLS])
