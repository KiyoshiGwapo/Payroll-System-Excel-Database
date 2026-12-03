"""Colors, fonts and ttk styles for the whole app. Every screen inherits these."""
from tkinter import ttk

BG = "#F0FBFC"          # window background
SURFACE = "#FFFFFF"     # tables, entries
HEADER = "#A5F3FC"          # top bar (light aqua)
HEADER_FG = "#0E4F5C"
PRIMARY = "#0891B2"
PRIMARY_DARK = "#0E7490"
TEXT = "#134E4A"
MUTED = "#64748B"
BORDER = "#B6E6EC"
ROW_ALT = "#ECFEFF"
SELECT = "#CFFAFE"
DANGER = "#B91C1C"

FONT = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
FONT_TITLE = ("Segoe UI", 15, "bold")

# Nav button -> (colored icon, accent color shown on its tab)
NAV = {
    "Payroll Records": ("\U0001F4CB", "#22D3EE"),
    "New Payroll": ("➕", "#16A34A"),
    "Reports": ("\U0001F4CA", "#F472B6"),
    "Audit Trail": ("\U0001F50D", "#D97706"),
    "Settings": ("⚙️", "#94A3B8"),
    "Sign out": ("\U0001F6AA", "#DC2626"),
}


def nav_text(name: str) -> str:
    return f"{NAV[name][0]}  {name}"


def apply_theme(root) -> None:
    root.configure(bg=BG)
    root.option_add("*Font", FONT)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, font=FONT, bordercolor=BORDER,
                 focuscolor=PRIMARY)
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("TLabelframe", background=BG, bordercolor=BORDER)
    st.configure("TLabelframe.Label", background=BG, foreground=PRIMARY_DARK, font=FONT_BOLD)
    st.configure("TCheckbutton", background=BG)
    st.configure("TRadiobutton", background=BG)

    st.configure("TButton", background=PRIMARY, foreground="white", font=FONT_BOLD,
                 padding=(12, 6), borderwidth=0, relief="flat")
    st.map("TButton",
           background=[("disabled", "#CBD5E1"), ("pressed", "#155E75"), ("active", PRIMARY_DARK)],
           foreground=[("disabled", "#94A3B8")])

    st.configure("Nav.TFrame", background=HEADER)
    st.configure("Nav.TLabel", background=HEADER, foreground=HEADER_FG, font=FONT_BOLD)
    st.configure("Nav.TButton", background=HEADER, foreground=HEADER_FG, padding=(12, 8))
    st.map("Nav.TButton", background=[("active", "#67E8F9"), ("pressed", "#22D3EE")])
    for name, (_icon, color) in NAV.items():
        style = "Nav" + "".join(c for c in name if c.isalpha()) + ".TButton"
        st.configure(style, background=HEADER, foreground=HEADER_FG, padding=(12, 8))
        st.map(style, background=[("active", color), ("pressed", color)], foreground=[("active", "#083344")])

    st.configure("TEntry", fieldbackground=SURFACE, padding=4)
    st.configure("TCombobox", fieldbackground=SURFACE, padding=4)
    st.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, rowheight=26,
                 bordercolor=BORDER)
    st.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", TEXT)])
    st.configure("Treeview.Heading", background=PRIMARY, foreground="white", font=FONT_BOLD,
                 padding=6, relief="flat")
    st.map("Treeview.Heading", background=[("active", PRIMARY_DARK)])
    st.configure("TNotebook", background=BG)
    st.configure("TNotebook.Tab", padding=(12, 6), background="#CFFAFE")
    st.map("TNotebook.Tab", background=[("selected", PRIMARY)], foreground=[("selected", "white")])


def nav_style(name: str) -> str:
    return "Nav" + "".join(c for c in name if c.isalpha()) + ".TButton"
