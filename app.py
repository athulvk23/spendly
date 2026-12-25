import os
import sys
import csv
import math
import sqlite3
import contextlib
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import date, datetime, timedelta

# Enable High DPI awareness on Windows if available
try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Keep the database beside the script so the app always finds the same records.
# SPENDLY_DB points the app at another file, for example a demo or test database.
DB_NAME = os.environ.get("SPENDLY_DB") or os.path.join(BASE_DIR, "expenses.db")
# These values are shared by the add/edit forms and category summaries.
CATEGORIES = [
    "Food", "Transport", "Education", "Shopping",
    "Entertainment", "Bills", "Health", "Other"
]


# ----------------------------- DATABASE -----------------------------

@contextlib.contextmanager
def get_connection():
    conn = sqlite3.connect(DB_NAME)
    try:
        # The connection context commits successful work and rolls back errors.
        with conn:
            yield conn
    finally:
        # Close even when a query or transaction raises an exception.
        conn.close()


def initialize_database():
    with get_connection() as conn:
        # IF NOT EXISTS lets startup safely reuse an existing user's database.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                description TEXT,
                expense_date TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS budgets (
                -- One budget per month; the primary key prevents overwriting it.
                month TEXT PRIMARY KEY,
                amount REAL NOT NULL
            )
        """)


def load_expenses():
    with get_connection() as conn:
        # Newest transactions appear first throughout the app.
        rows = conn.execute("""
            SELECT id, amount, category, description, expense_date
            FROM expenses
            ORDER BY expense_date DESC, id DESC
        """).fetchall()
    return [
        {
            "id": row[0],
            "amount": float(row[1]),
            "category": row[2],
            "description": row[3] or "",
            "date": row[4],
            # Dates use ISO format, so their first seven characters are YYYY-MM.
            "month": row[4][:7] if len(row[4]) >= 7 else ""
        }
        for row in rows
    ]


def get_budget(month):
    with get_connection() as conn:
        # Bind the month as a parameter rather than building SQL from user input.
        row = conn.execute(
            "SELECT amount FROM budgets WHERE month = ?", (month,)
        ).fetchone()
    return float(row[0]) if row else 0.0


def get_all_budget_months():
    with get_connection() as conn:
        rows = conn.execute("SELECT month FROM budgets").fetchall()
    return [row[0] for row in rows]


def save_budget(month, amount):
    # INSERT only: a saved monthly budget cannot be overwritten.
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO budgets (month, amount) VALUES (?, ?)",
            (month, amount)
        )


def money(amount):
    try:
        # Show paise only when there are any, so ₹99.50 is never shown as ₹100.
        value = round(float(amount), 2)
        text = f"{abs(value):,.0f}" if value.is_integer() else f"{abs(value):,.2f}"
        return f"{'-' if value < 0 else ''}₹{text}"
    except (ValueError, TypeError, OverflowError):
        return "₹0"


def month_name(month):
    try:
        return datetime.strptime(month + "-01", "%Y-%m-%d").strftime("%B %Y")
    except Exception:
        return month


def parse_amount(value):
    """Return a positive amount rounded to paise, or None. Rejects text such as nan and inf."""
    try:
        amount = round(float(value.strip().replace(",", "")), 2)
    except (ValueError, AttributeError, OverflowError):
        return None
    return amount if math.isfinite(amount) and amount > 0 else None


def write_csv(path, rows):
    # utf-8-sig helps spreadsheet programs display the currency/text correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "date", "category", "description", "amount"])
        for e in rows:
            description = e["description"]
            # A leading quote stops spreadsheets from running a description as a formula.
            if description[:1] in ("=", "+", "-", "@"):
                description = "'" + description
            writer.writerow([e["id"], e["date"], e["category"], description, e["amount"]])


def valid_date(value):
    try:
        # A None result gives forms one consistent way to reject invalid dates.
        parsed = datetime.strptime(value.strip(), "%Y-%m-%d").date()
        return parsed
    except (ValueError, AttributeError):
        return None


# ----------------------------- APPLICATION -----------------------------

class SpendlyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Spendly | Student Finance")
        self.root.geometry("1280x820")
        self.root.minsize(1000, 680)

        self.today = date.today()
        self.current_month = self.today.strftime("%Y-%m")
        self.dark_mode = True
        self.active_page = "Overview"
        self.selected_edit_id = None
        self.selected_delete_id = None

        # Prepare persistent storage before building screens that read from it.
        initialize_database()
        self.setup_styles()
        self.build_shell()
        self.show_page("Overview")

    # ----------------------------- THEME -----------------------------

    def colors(self):
        # Widgets read the active palette when each page is constructed.
        if self.dark_mode:
            return {
                "bg": "#0b1120", "sidebar": "#111827", "card": "#172033",
                "card2": "#1f2937", "text": "#e5e7eb", "heading": "#f8fafc",
                "muted": "#94a3b8", "border": "#29364b",
                "accent": "#3b82f6", "accent_hover": "#2563eb",
                "input": "#1f2937", "success": "#22c55e",
                "warning": "#f59e0b", "danger": "#ef4444",
                "chart": "#60a5fa"
            }
        return {
            "bg": "#f3f6fb", "sidebar": "#ffffff", "card": "#ffffff",
            "card2": "#f8fafc", "text": "#1f2937", "heading": "#111827",
            "muted": "#64748b", "border": "#dbe3ef",
            "accent": "#2563eb", "accent_hover": "#1d4ed8",
            "input": "#ffffff", "success": "#16a34a",
            "warning": "#d97706", "danger": "#dc2626",
            "chart": "#2563eb"
        }

    def setup_styles(self):
        c = self.colors()
        self.root.configure(bg=c["bg"])
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background=c["bg"])
        style.configure("Card.TFrame", background=c["card"])
        style.configure("TLabel", background=c["bg"], foreground=c["text"])
        style.configure("Card.TLabel", background=c["card"], foreground=c["text"])
        style.configure("Muted.TLabel", background=c["bg"], foreground=c["muted"])
        style.configure("CardMuted.TLabel", background=c["card"], foreground=c["muted"])
        style.configure("Title.TLabel", background=c["bg"], foreground=c["heading"],
                        font=("Segoe UI", 23, "bold"))
        style.configure("CardTitle.TLabel", background=c["card"], foreground=c["heading"],
                        font=("Segoe UI", 11, "bold"))
        style.configure("Metric.TLabel", background=c["card"], foreground=c["accent"],
                        font=("Segoe UI", 21, "bold"))
        style.configure("TButton", padding=(12, 8), background=c["card2"], foreground=c["text"])
        style.map("TButton", background=[("active", c["border"])])
        style.configure("Accent.TButton", background=c["accent"], foreground="#ffffff",
                        borderwidth=0, padding=(13, 9), font=("Segoe UI", 10, "bold"))
        style.map("Accent.TButton",
                  background=[("active", c["accent_hover"]), ("disabled", c["border"])],
                  foreground=[("disabled", c["muted"])])
        style.configure("Nav.TButton", background=c["sidebar"], foreground=c["text"],
                        anchor="w", padding=(15, 12), borderwidth=0)
        style.map("Nav.TButton", background=[("active", c["card2"])])
        style.configure("TEntry", fieldbackground=c["input"], foreground=c["text"],
                        padding=8)
        style.configure("TCombobox", fieldbackground=c["input"], foreground=c["text"],
                        background=c["card2"], arrowcolor=c["text"], padding=7)
        # Read-only boxes ignore the settings above, which made dark mode unreadable.
        style.map("TCombobox", fieldbackground=[("readonly", c["input"])],
                  foreground=[("readonly", c["text"])],
                  selectbackground=[("readonly", c["input"])],
                  selectforeground=[("readonly", c["text"])],
                  background=[("active", c["border"])])
        for option, value in (("background", c["input"]), ("foreground", c["text"]),
                              ("selectBackground", c["accent"]), ("selectForeground", "#ffffff")):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)
        for name in ("TEntry", "TCombobox", "TNotebook", "TNotebook.Tab", "Treeview",
                     "Treeview.Heading", "TButton"):
            style.configure(name, bordercolor=c["border"], lightcolor=c["border"],
                            darkcolor=c["border"])
        style.configure("Vertical.TScrollbar", background=c["card2"], troughcolor=c["bg"],
                        bordercolor=c["bg"], arrowcolor=c["muted"])
        style.map("Vertical.TScrollbar", background=[("active", c["border"]), ("disabled", c["bg"])])
        style.configure("Treeview", background=c["card"], fieldbackground=c["card"],
                        foreground=c["text"], rowheight=30, bordercolor=c["border"])
        style.configure("Treeview.Heading", background=c["card2"], foreground=c["heading"],
                        font=("Segoe UI", 9, "bold"), padding=8)
        style.map("Treeview", background=[("selected", c["accent"])],
                  foreground=[("selected", "#ffffff")])
        style.configure("TNotebook", background=c["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 9), background=c["card2"],
                        foreground=c["text"])
        style.map("TNotebook.Tab", background=[("selected", c["card"])])
        style.configure("Horizontal.TProgressbar", troughcolor=c["card2"],
                        background=c["accent"], bordercolor=c["border"])

    def refresh_theme(self):
        # Rebuild widgets so their explicit Tk colors match the selected theme.
        self.setup_styles()
        self.root.configure(bg=self.colors()["bg"])
        self.build_shell()
        self.show_page(self.active_page)

    # ----------------------------- MAIN LAYOUT -----------------------------

    def build_shell(self):
        c = self.colors()
        # Recreate the shell after theme changes instead of retaining old widgets.
        for widget in self.root.winfo_children():
            widget.destroy()

        self.shell = tk.Frame(self.root, bg=c["bg"])
        self.shell.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(self.shell, bg=c["sidebar"], width=235,
                                highlightthickness=1, highlightbackground=c["border"])
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=c["sidebar"])
        brand.pack(fill="x", padx=20, pady=(25, 5))
        tk.Label(brand, text="💳 Spendly", bg=c["sidebar"], fg=c["heading"],
                 font=("Segoe UI", 19, "bold")).pack(anchor="w")
        tk.Label(brand, text="P E R S O N A L   F I N A N C E",
                 bg=c["sidebar"], fg=c["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(4, 12))
        tk.Label(self.sidebar, text="A clearer picture of where your money goes.",
                 bg=c["sidebar"], fg=c["muted"], wraplength=190,
                 justify="left", font=("Segoe UI", 9)).pack(anchor="w", padx=20, pady=(0, 25))

        tk.Label(self.sidebar, text="NAVIGATION", bg=c["sidebar"], fg=c["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=20, pady=(0, 8))

        for name, symbol in [
            ("Overview", "▦"), ("Manage Expense", "＋"),
            ("Budget", "◷"), ("Expense History", "▤")
        ]:
            ttk.Button(
                self.sidebar, text=f"  {symbol}    {name}", style="Nav.TButton",
                # Bind this iteration's page name into the button callback.
                command=lambda p=name: self.show_page(p)
            ).pack(fill="x", padx=12, pady=2)

        bottom = tk.Frame(self.sidebar, bg=c["sidebar"])
        bottom.pack(side="bottom", fill="x", padx=18, pady=20)
        ttk.Button(
            bottom, text=("☀️  Light mode" if self.dark_mode else "☾  Dark mode"),
            command=self.toggle_theme
        ).pack(fill="x", pady=(0, 12))
        tk.Label(bottom, text="Python · Tkinter · SQLite",
                 bg=c["sidebar"], fg=c["muted"], font=("Segoe UI", 8)).pack(anchor="w")
        tk.Label(bottom, text=self.today.strftime("%d %B %Y"),
                 bg=c["sidebar"], fg=c["muted"], font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 0))

        self.main = tk.Frame(self.shell, bg=c["bg"])
        self.main.pack(side="left", fill="both", expand=True)
        # The page sits in a canvas so it can scroll when it is taller than the window.
        scrollbar = ttk.Scrollbar(self.main, orient="vertical")
        scrollbar.pack(side="right", fill="y")
        self.page_canvas = canvas = tk.Canvas(self.main, bg=c["bg"], highlightthickness=0,
                                              yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(30, 14), pady=25)
        scrollbar.configure(command=canvas.yview)
        self.content = tk.Frame(canvas, bg=c["bg"])
        window = canvas.create_window(0, 0, anchor="nw", window=self.content)

        def fit(_event=None):
            height = max(self.content.winfo_reqheight(), canvas.winfo_height())
            canvas.itemconfigure(window, width=canvas.winfo_width(), height=height)
            canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), height))

        canvas.bind("<Configure>", fit)
        self.content.bind("<Configure>", fit)
        self.root.bind("<MouseWheel>", self.scroll_page)

    def scroll_page(self, event):
        # Lists and drop-downs use the wheel themselves.
        if not isinstance(event.widget, str) and event.widget.winfo_class() not in ("Treeview", "TCombobox"):
            self.page_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.refresh_theme()

    def clear_content(self):
        for widget in self.content.winfo_children():
            widget.destroy()

    def show_page(self, page):
        # Only one page is displayed at a time; remember it for theme refreshes.
        self.active_page = page
        self.today = date.today()
        self.current_month = self.today.strftime("%Y-%m")
        self.clear_content()
        self.page_canvas.yview_moveto(0)
        if page == "Overview":
            self.page_overview()
        elif page == "Manage Expense":
            self.page_manage()
        elif page == "Budget":
            self.page_budget()
        elif page == "Expense History":
            self.page_history()

    # ----------------------------- UI HELPERS -----------------------------

    def page_heading(self, kicker, title, subtitle):
        c = self.colors()
        tk.Label(self.content, text=kicker.upper(), bg=c["bg"], fg=c["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 5))
        tk.Label(self.content, text=title, bg=c["bg"], fg=c["heading"],
                 font=("Segoe UI", 25, "bold")).pack(anchor="w")
        tk.Label(self.content, text=subtitle, bg=c["bg"], fg=c["muted"],
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(5, 18))

    def card(self, parent, title=None):
        c = self.colors()
        frame = tk.Frame(parent, bg=c["card"], highlightthickness=1,
                         highlightbackground=c["border"])
        if title:
            tk.Label(frame, text=title, bg=c["card"], fg=c["heading"],
                     font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=16, pady=(14, 8))
        return frame

    def metric_card(self, parent, label, value, note=None):
        c = self.colors()
        frame = self.card(parent)
        tk.Label(frame, text=label, bg=c["card"], fg=c["muted"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(14, 5))
        tk.Label(frame, text=value, bg=c["card"], fg=c["accent"],
                 font=("Segoe UI", 21, "bold")).pack(anchor="w", padx=16)
        if note:
            tk.Label(frame, text=note, bg=c["card"], fg=c["muted"],
                     font=("Segoe UI", 8)).pack(anchor="w", padx=16, pady=(4, 13))
        else:
            tk.Frame(frame, bg=c["card"], height=13).pack()
        return frame

    def message(self, parent, text, color=None):
        c = self.colors()
        tk.Label(parent, text=text, bg=c["card"], fg=color or c["muted"],
                 font=("Segoe UI", 9), wraplength=600, justify="left").pack(
                     anchor="w", padx=16, pady=12
                 )

    def all_expenses(self):
        return load_expenses()

    def chart_canvas(self, parent, height, draw):
        """Add a canvas that is redrawn whenever its width changes, so nothing is cut off."""
        canvas = tk.Canvas(parent, height=height, width=200, bg=self.colors()["card"],
                           highlightthickness=0)
        canvas.pack(fill="x", padx=14, pady=(0, 14))

        def redraw(event):
            canvas.delete("all")
            draw(canvas, event.width)

        canvas.bind("<Configure>", redraw)

    def draw_bar_chart(self, parent, values, height=190):
        c = self.colors()
        items = list(values.items())
        row_h = 28

        def draw(canvas, width):
            if not items:
                canvas.create_text(4, 20, anchor="w", text="No data available yet",
                                   fill=c["muted"], font=("Segoe UI", 10))
                return
            # Scale each bar against the largest value so categories are comparable.
            max_value = max(values.values()) or 1
            left, right = 95, max(width - 80, 105)
            for i, (label, value) in enumerate(items):
                y = 6 + i * row_h
                canvas.create_text(4, y + 8, anchor="w", text=str(label)[:15],
                                   fill=c["text"], font=("Segoe UI", 8))
                canvas.create_rectangle(left, y, right, y + 16, fill=c["card2"], outline="")
                canvas.create_rectangle(left, y, max(left + 2, left + (right - left) * value / max_value),
                                        y + 16, fill=c["chart"], outline="")
                canvas.create_text(width - 4, y + 8, anchor="e", text=money(value),
                                   fill=c["text"], font=("Segoe UI", 8, "bold"))

        self.chart_canvas(parent, max(height, len(items) * row_h + 8), draw)

    def draw_line_chart(self, parent, values, height=190):
        c = self.colors()
        items = list(values.items())

        def draw(canvas, width):
            if not items:
                canvas.create_text(4, 20, anchor="w", text="Add expenses to see your trend",
                                   fill=c["muted"], font=("Segoe UI", 10))
                return
            # Convert monthly totals to canvas coordinates, keeping the values ordered.
            max_value = max(values.values()) or 1
            left, right, top, bottom = 35, width - 35, 28, height - 30
            points = []
            for i, (month, value) in enumerate(items):
                x = (left + right) / 2 if len(items) == 1 else left + i * (right - left) / (len(items) - 1)
                y = bottom - (value / max_value) * (bottom - top)
                points.append((x, y))
                canvas.create_text(x, bottom + 18, text=month, fill=c["muted"], font=("Segoe UI", 8))
                canvas.create_text(x, y - 14, text=money(round(value)), fill=c["text"], font=("Segoe UI", 8))
            if len(points) > 1:
                # Straight segments, so the line really passes through every month.
                canvas.create_line(*points, fill=c["chart"], width=3)
            for x, y in points:
                canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=c["chart"], outline="")

        self.chart_canvas(parent, height, draw)

    def progress_bar(self, parent, fraction):
        # Clamp the visual indicator even when spending exceeds the budget.
        bar = ttk.Progressbar(parent, maximum=100, value=max(0, min(100, fraction * 100)),
                              style="Horizontal.TProgressbar")
        bar.pack(fill="x", padx=16, pady=(5, 12))
        return bar

    # ----------------------------- OVERVIEW -----------------------------

    def page_overview(self):
        c = self.colors()
        expenses = self.all_expenses()
        current = [e for e in expenses if e["month"] == self.current_month]
        # The previous month is found by stepping back from the first of this one,
        # which also handles January changing to December of the previous year.
        previous_month = (date(self.today.year, self.today.month, 1) -
                          timedelta(days=1)).strftime("%Y-%m")
        previous = [e for e in expenses if e["month"] == previous_month]

        total = sum(e["amount"] for e in expenses)
        current_total = sum(e["amount"] for e in current)
        highest = max((e["amount"] for e in expenses), default=0)
        
        valid_dates = [valid_date(e["date"]) for e in expenses if valid_date(e["date"])]
        if valid_dates:
            first = min(valid_dates)
            # Include both endpoint days so a same-day record uses one day.
            days = max((self.today - first).days + 1, 1)
            daily_avg = total / days
        else:
            daily_avg = 0

        hero = tk.Frame(self.content, bg=c["card"], highlightthickness=1,
                        highlightbackground=c["border"])
        hero.pack(fill="x", pady=(0, 18))
        tk.Label(hero, text="YOUR FINANCIAL DASHBOARD", bg=c["card"],
                 fg=c["accent"], font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=22, pady=(18, 5))
        tk.Label(hero, text="Welcome back 👋", bg=c["card"], fg=c["heading"],
                 font=("Segoe UI", 25, "bold")).pack(anchor="w", padx=22)
        tk.Label(hero, text=f"See your spending at a glance and make more confident money decisions throughout {month_name(self.current_month)}.",
                 bg=c["card"], fg=c["muted"], font=("Segoe UI", 10),
                 wraplength=850, justify="left").pack(anchor="w", padx=22, pady=(5, 18))

        metrics = tk.Frame(self.content, bg=c["bg"])
        metrics.pack(fill="x")
        metric_data = [
            ("Total Spending", money(total), "All recorded expenses"),
            ("This Month", money(current_total), month_name(self.current_month)),
            ("Transactions", str(len(expenses)), "All transactions"),
            ("Daily Average", money(daily_avg), "Since first recorded expense")
        ]
        for i, (label, value, note) in enumerate(metric_data):
            metrics.columnconfigure(i, weight=1)
            self.metric_card(metrics, label, value, note).grid(
                row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0)
            )

        budget = get_budget(self.current_month)
        budget_card = self.card(self.content, "Monthly Budget")
        budget_card.pack(fill="x", pady=18)
        if budget:
            # A positive stored budget enables the progress and status messages.
            remaining = budget - current_total
            row = tk.Frame(budget_card, bg=c["card"])
            row.pack(fill="x", padx=16, pady=(4, 0))
            for label, value in [
                ("Budget", money(budget)), ("Spent", money(current_total)),
                ("Remaining", money(remaining))
            ]:
                part = tk.Frame(row, bg=c["card"])
                part.pack(side="left", expand=True, fill="x")
                tk.Label(part, text=label, bg=c["card"], fg=c["muted"],
                         font=("Segoe UI", 9)).pack(anchor="w")
                tk.Label(part, text=value, bg=c["card"], fg=c["heading"],
                         font=("Segoe UI", 15, "bold")).pack(anchor="w", pady=(3, 0))
            self.progress_bar(budget_card, current_total / budget)
            if current_total > budget:
                self.message(budget_card, f"Budget exceeded by {money(current_total - budget)}.", c["danger"])
            elif current_total >= budget * .8:
                self.message(budget_card, "You have used at least 80% of your budget.", c["warning"])
            else:
                self.message(budget_card, "You are within your budget.", c["success"])
        else:
            self.message(budget_card, "Set a monthly budget in the Budget section.")

        charts = tk.Frame(self.content, bg=c["bg"])
        charts.pack(fill="x")
        charts.columnconfigure(0, weight=1)
        charts.columnconfigure(1, weight=1)
        monthly = {}
        for e in expenses:
            # Accumulate one total per month for the spending trend chart.
            monthly[e["month"]] = monthly.get(e["month"], 0) + e["amount"]
        # Keep the chart compact by showing only the latest six months.
        monthly = dict(sorted(monthly.items())[-6:])
        trend_card = self.card(charts, "Monthly Spending Trend")
        trend_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.draw_line_chart(trend_card, monthly)
        category_totals = {}
        for e in current:
            # The category chart on the overview focuses on this month only.
            category_totals[e["category"]] = category_totals.get(e["category"], 0) + e["amount"]
        category_card = self.card(charts, "Spending by Category")
        category_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.draw_bar_chart(category_card, dict(sorted(category_totals.items(), key=lambda x: x[1], reverse=True)))

        lower = tk.Frame(self.content, bg=c["bg"])
        lower.pack(fill="both", expand=True, pady=18)
        lower.columnconfigure(0, weight=3)
        lower.columnconfigure(1, weight=2)
        recent_card = self.card(lower, "Recent Transactions")
        recent_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        recent_rows = expenses[:5]
        if recent_rows:
            self.make_tree(recent_card, ("Date", "Category", "Description", "Amount"),
                           [[e["date"], e["category"], e["description"], money(e["amount"])] for e in recent_rows],
                           height=5)
        else:
            self.message(recent_card, "Your latest expenses will appear here after you add one.")
        summary = self.card(lower, "Quick Summary")
        summary.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        if budget:
            usage = current_total / budget * 100
            tk.Label(summary, text=f"Budget used this month: {usage:.0f}%",
                     bg=c["card"], fg=c["heading"], font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
            self.progress_bar(summary, usage / 100)
            self.message(summary, f"{money(max(budget-current_total, 0))} left in your monthly budget" if current_total <= budget else f"You are {money(current_total-budget)} over budget.")
        else:
            self.message(summary, "Set a monthly budget to see your budget usage here.")
        if current:
            # Avoid dividing by zero by calculating the average only when records exist.
            self.message(summary, f"Expenses this month: {len(current)}")
            self.message(summary, f"Average transaction: {money(current_total / len(current))}")

        insight = self.card(self.content, "Smart Spending Insights")
        insight.pack(fill="x", pady=(0, 12))
        if current:
            top_category, top_amount = max(category_totals.items(), key=lambda x: x[1])
            share = top_amount / current_total * 100 if current_total else 0
            self.message(insight, f"Your highest spending category is {top_category}: {money(top_amount)} ({share:.1f}% of this month's spending).")
            prev_total = sum(e["amount"] for e in previous)
            if prev_total:
                change = current_total - prev_total
                pct = abs(change) / prev_total * 100
                if change > 0:
                    self.message(insight, f"Spending is {pct:.1f}% higher than {month_name(previous_month)}.", c["warning"])
                elif change < 0:
                    self.message(insight, f"Spending is {pct:.1f}% lower than {month_name(previous_month)}.", c["success"])
                else:
                    self.message(insight, "Spending matches the previous month.")
            if budget and current_total > budget:
                self.message(insight, "Review your expenses: you exceeded your budget.", c["warning"])
            elif budget and current_total >= budget * .8:
                self.message(insight, "You are approaching your budget limit.", c["warning"])
            elif budget:
                self.message(insight, f"You are within budget. {money(budget - current_total)} is left this month.", c["success"])
        else:
            self.message(insight, "Add expenses to see personalized insights.")
        self.message(insight, f"Largest recorded expense: {money(highest)}")

    # ----------------------------- TREEVIEW HELPER -----------------------------

    def make_tree(self, parent, columns, rows, height=8):
        c = self.colors()
        wrap = tk.Frame(parent, bg=c["card"])
        wrap.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        tree = ttk.Treeview(wrap, columns=columns, show="headings", height=height)
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=130, anchor="w")
        tree.column(columns[-1], anchor="e", width=110)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for row in rows:
            tree.insert("", "end", values=row)
        return tree

    # ----------------------------- MANAGE EXPENSE -----------------------------

    def page_manage(self):
        c = self.colors()
        self.page_heading("Keep your records up to date", "Manage expenses",
                          "Add a transaction, make corrections, or remove an expense you no longer need.")
        notebook = ttk.Notebook(self.content)
        notebook.pack(fill="both", expand=True)

        add_frame = tk.Frame(notebook, bg=c["card"])
        edit_frame = tk.Frame(notebook, bg=c["card"])
        delete_frame = tk.Frame(notebook, bg=c["card"])
        notebook.add(add_frame, text="＋  Add")
        notebook.add(edit_frame, text="✎  Edit")
        notebook.add(delete_frame, text="▣  Delete")

        self.build_add_form(add_frame)
        self.build_edit_form(edit_frame)
        self.build_delete_form(delete_frame)

    def form_label(self, parent, text, row):
        c = self.colors()
        tk.Label(parent, text=text, bg=c["card"], fg=c["text"],
                 font=("Segoe UI", 9, "bold")).grid(row=row, column=0, sticky="w",
                                                    padx=22, pady=(12, 5))

    def build_add_form(self, parent):
        c = self.colors()
        tk.Label(parent, text="Add a new expense", bg=c["card"], fg=c["heading"],
                 font=("Segoe UI", 17, "bold")).grid(row=0, column=0, sticky="w",
                                                    padx=22, pady=(22, 4), columnspan=2)
        tk.Label(parent, text="Record what you spent, where it belongs, and when it happened.",
                 bg=c["card"], fg=c["muted"]).grid(row=1, column=0, sticky="w",
                                                  padx=22, pady=(0, 12), columnspan=2)
        parent.columnconfigure(1, weight=1)
        self.form_label(parent, "Amount (₹)", 2)
        amount = ttk.Entry(parent)
        amount.grid(row=3, column=0, sticky="ew", padx=22, columnspan=2, ipady=5)
        amount.insert(0, "")
        self.form_label(parent, "Category", 4)
        category = ttk.Combobox(parent, values=CATEGORIES, state="readonly")
        category.current(0)
        category.grid(row=5, column=0, sticky="ew", padx=22, columnspan=2, ipady=4)
        self.form_label(parent, "Description", 6)
        description = ttk.Entry(parent)
        description.grid(row=7, column=0, sticky="ew", padx=22, columnspan=2, ipady=5)
        self.form_label(parent, "Expense date (YYYY-MM-DD)", 8)
        expense_date = ttk.Entry(parent)
        expense_date.insert(0, self.today.isoformat())
        expense_date.grid(row=9, column=0, sticky="ew", padx=22, columnspan=2, ipady=5)

        def save():
            # Validate before opening a transaction so invalid form input is never saved.
            value = parse_amount(amount.get())
            if value is None:
                messagebox.showerror("Invalid amount", "Enter an amount greater than ₹0.")
                return
            parsed = valid_date(expense_date.get())
            if not parsed:
                messagebox.showerror("Invalid date", "Enter the date in YYYY-MM-DD format.")
                return
            if parsed > self.today:
                messagebox.showerror("Invalid date", "Expense date cannot be in the future.")
                return
            # Parameterized SQL safely stores text and numeric values as data.
            with get_connection() as conn:
                conn.execute("""
                    INSERT INTO expenses (amount, category, description, expense_date)
                    VALUES (?, ?, ?, ?)
                """, (value, category.get(), description.get().strip(), parsed.isoformat()))
            messagebox.showinfo("Spendly", "Expense saved successfully!")
            self.show_page("Manage Expense")

        ttk.Button(parent, text="Save Expense", style="Accent.TButton",
                   command=save).grid(row=10, column=0, sticky="ew",
                                      padx=22, pady=22, columnspan=2)

    def expense_display(self, e):
        return f"ID {e['id']} | {e['date']} | {e['category']} | {money(e['amount'])}"

    def build_edit_form(self, parent):
        c = self.colors()
        tk.Label(parent, text="Edit an existing expense", bg=c["card"], fg=c["heading"],
                 font=("Segoe UI", 17, "bold")).grid(row=0, column=0, sticky="w",
                                                    padx=22, pady=(22, 12), columnspan=2)
        expenses = self.all_expenses()
        if not expenses:
            tk.Label(parent, text="There are no expenses to edit yet. Add an expense first.",
                     bg=c["card"], fg=c["muted"]).grid(row=1, column=0, padx=22, pady=15, sticky="w")
            return
        parent.columnconfigure(1, weight=1)
        self.form_label(parent, "Select expense", 1)
        choices = [self.expense_display(e) for e in expenses]
        selected = ttk.Combobox(parent, values=choices, state="readonly")
        selected.current(0)
        selected.grid(row=2, column=0, columnspan=2, sticky="ew", padx=22, ipady=4)

        fields = {}
        for label, row in [("Amount (₹)", 3), ("Category", 5),
                           ("Description", 7), ("Date (YYYY-MM-DD)", 9)]:
            self.form_label(parent, label, row)
            if label == "Category":
                widget = ttk.Combobox(parent, values=CATEGORIES, state="readonly")
            else:
                widget = ttk.Entry(parent)
            widget.grid(row=row+1, column=0, columnspan=2, sticky="ew", padx=22, ipady=5)
            fields[label] = widget

        def load_selected(_event=None):
            index = selected.current()
            if index < 0 or index >= len(expenses):
                return
            # Copy the selected database row into the editable form fields.
            e = expenses[index]
            fields["Amount (₹)"].delete(0, "end")
            fields["Amount (₹)"].insert(0, str(e["amount"]))
            fields["Category"].set(e["category"])
            fields["Description"].delete(0, "end")
            fields["Description"].insert(0, e["description"])
            fields["Date (YYYY-MM-DD)"].delete(0, "end")
            fields["Date (YYYY-MM-DD)"].insert(0, e["date"])

        selected.bind("<<ComboboxSelected>>", load_selected)
        load_selected()

        def update():
            index = selected.current()
            if index < 0 or index >= len(expenses):
                messagebox.showwarning("Selection required", "Please select an expense to edit.")
                return
            e = expenses[index]
            value = parse_amount(fields["Amount (₹)"].get())
            if value is None:
                messagebox.showerror("Invalid amount", "Enter an amount greater than ₹0.")
                return
            parsed = valid_date(fields["Date (YYYY-MM-DD)"].get())
            if not parsed:
                messagebox.showerror("Invalid date", "Enter the date in YYYY-MM-DD format.")
                return
            if parsed > self.today:
                messagebox.showerror("Invalid date", "Expense date cannot be in the future.")
                return
            # Update by the row's stable ID, not its visible list position.
            with get_connection() as conn:
                conn.execute("""
                    UPDATE expenses
                    SET amount=?, category=?, description=?, expense_date=?
                    WHERE id=?
                """, (value, fields["Category"].get(),
                      fields["Description"].get().strip(), parsed.isoformat(), e["id"]))
            messagebox.showinfo("Spendly", "Expense updated successfully!")
            self.show_page("Manage Expense")

        ttk.Button(parent, text="Save Changes", style="Accent.TButton",
                   command=update).grid(row=11, column=0, columnspan=2,
                                        sticky="ew", padx=22, pady=22)

    def build_delete_form(self, parent):
        c = self.colors()
        tk.Label(parent, text="Delete an expense", bg=c["card"], fg=c["heading"],
                 font=("Segoe UI", 17, "bold")).pack(anchor="w", padx=22, pady=(22, 12))
        expenses = self.all_expenses()
        if not expenses:
            tk.Label(parent, text="There are no expenses to delete.",
                     bg=c["card"], fg=c["muted"]).pack(anchor="w", padx=22, pady=12)
            return
        selected = ttk.Combobox(parent, values=[self.expense_display(e) for e in expenses],
                                state="readonly", width=70)
        selected.current(0)
        selected.pack(fill="x", padx=22, pady=8)
        warning = tk.Label(parent, text="", bg=c["card"], fg=c["danger"],
                           font=("Segoe UI", 10, "bold"))
        warning.pack(anchor="w", padx=22, pady=10)

        def update_warning(_event=None):
            warning.config(text="Selected: " + selected.get() + ". This action cannot be undone.")
        selected.bind("<<ComboboxSelected>>", update_warning)
        update_warning()
        confirmed = tk.BooleanVar(value=False)
        tk.Checkbutton(parent, text="I confirm that I want to delete this expense.",
                       variable=confirmed, bg=c["card"], fg=c["text"],
                       activebackground=c["card"], selectcolor=c["card2"]).pack(
                           anchor="w", padx=22, pady=10
                       )

        def delete():
            # Require both the checkbox and the confirmation dialog before deletion.
            if not confirmed.get():
                messagebox.showwarning("Confirmation required", "Please check the confirmation box before deleting.")
                return
            index = selected.current()
            if index < 0 or index >= len(expenses):
                messagebox.showwarning("Selection required", "Please select an expense to delete.")
                return
            e = expenses[index]
            if not messagebox.askyesno("Confirm deletion",
                                       f"Delete expense ID {e['id']}? This cannot be undone."):
                return
            with get_connection() as conn:
                conn.execute("DELETE FROM expenses WHERE id=?", (e["id"],))
            messagebox.showinfo("Spendly", "Expense deleted successfully.")
            self.show_page("Manage Expense")

        ttk.Button(parent, text="Delete Expense", style="Accent.TButton",
                   command=delete).pack(fill="x", padx=22, pady=15)

    # ----------------------------- BUDGET -----------------------------

    def page_budget(self):
        c = self.colors()
        self.page_heading("Plan with confidence", "Monthly budget",
                          "Choose a month, set a spending limit, and keep track of your progress.")
        expenses = self.all_expenses()
        budget_months = get_all_budget_months()
        # Include months with expenses, saved budgets, and the current month.
        months = sorted({e["month"] for e in expenses} | set(budget_months) | {self.current_month}, reverse=True)
        month_var = tk.StringVar(value=self.current_month)

        selector = tk.Frame(self.content, bg=c["bg"])
        selector.pack(fill="x", pady=(0, 15))
        tk.Label(selector, text="Budget month", bg=c["bg"], fg=c["text"],
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 10))
        month_box = ttk.Combobox(selector, textvariable=month_var,
                                 values=months, state="readonly", width=15)
        month_box.pack(side="left")

        panel = tk.Frame(self.content, bg=c["bg"])
        panel.pack(fill="both", expand=True)

        def render(_event=None):
            for child in panel.winfo_children():
                child.destroy()
            month = month_var.get()
            saved = get_budget(month)
            # Re-read expenses for the selected month so totals match the selector.
            month_expenses = [e for e in self.all_expenses() if e["month"] == month]
            spent = sum(e["amount"] for e in month_expenses)
            remaining = saved - spent

            cards = tk.Frame(panel, bg=c["bg"])
            cards.pack(fill="x")
            for i, (label, value) in enumerate([
                ("Monthly limit", money(saved) if saved else "Not set"),
                ("Spent so far", money(spent)),
                ("Available", money(remaining) if saved else "—")
            ]):
                cards.columnconfigure(i, weight=1)
                self.metric_card(cards, label, value).grid(row=0, column=i, sticky="nsew",
                                                           padx=(0 if i == 0 else 8, 0))

            if saved:
                progress = self.card(panel, "Budget Progress")
                progress.pack(fill="x", pady=18)
                usage = spent / saved
                tk.Label(progress, text=f"{usage:.1%} of your monthly budget used",
                         bg=c["card"], fg=c["text"]).pack(anchor="w", padx=16, pady=(8, 0))
                self.progress_bar(progress, usage)
                if spent > saved:
                    self.message(progress, f"You are {money(spent-saved)} over budget. Review recent transactions to find opportunities to save.", c["danger"])
                elif usage >= .8:
                    self.message(progress, f"You have used {usage:.0%} of your budget. There is {money(remaining)} left.", c["warning"])
                else:
                    self.message(progress, f"You're within budget, with {money(remaining)} remaining.", c["success"])
                self.message(progress, "Budgets are locked after saving, so you can review your limit without accidentally changing it.")
            else:
                setup = self.card(panel, "Set your monthly limit")
                setup.pack(fill="x", pady=18)
                self.message(setup, f"No budget has been set for {month_name(month)} yet.")
                tk.Label(setup, text="Monthly budget (₹)", bg=c["card"], fg=c["text"],
                         font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(5, 4))
                amount_entry = ttk.Entry(setup)
                amount_entry.pack(fill="x", padx=16, pady=(0, 10))
                confirm = tk.BooleanVar(value=False)
                tk.Checkbutton(setup, text="I checked the month and amount. I understand this budget cannot be changed later.",
                               variable=confirm, bg=c["card"], fg=c["text"],
                               activebackground=c["card"], selectcolor=c["card2"],
                               wraplength=700, justify="left").pack(anchor="w", padx=16, pady=5)

                def save():
                    amount = parse_amount(amount_entry.get())
                    if amount is None:
                        messagebox.showerror("Invalid budget", "Enter a valid amount greater than ₹0.")
                        return
                    if not confirm.get():
                        messagebox.showwarning("Confirmation required", "Please confirm that you understand the budget cannot be changed.")
                        return
                    try:
                        # The database primary key enforces one immutable budget per month.
                        save_budget(month, amount)
                    except sqlite3.IntegrityError:
                        messagebox.showerror("Budget exists", "A budget already exists for this month and cannot be changed.")
                        return
                    messagebox.showinfo("Spendly", "Budget saved successfully.")
                    render()

                ttk.Button(setup, text="Save Budget", style="Accent.TButton",
                           command=save).pack(fill="x", padx=16, pady=16)

            breakdown = self.card(panel, "Spending Breakdown")
            breakdown.pack(fill="x")
            totals = {}
            for e in month_expenses:
                totals[e["category"]] = totals.get(e["category"], 0) + e["amount"]
            if totals:
                self.draw_bar_chart(breakdown, dict(sorted(totals.items(), key=lambda x: x[1], reverse=True)))
            else:
                self.message(breakdown, "Your category breakdown will appear after you add expenses for this month.")

        month_box.bind("<<ComboboxSelected>>", render)
        render()

    # ----------------------------- EXPENSE HISTORY -----------------------------

    def page_history(self):
        c = self.colors()
        self.page_heading("Every transaction, in one place", "Expense history",
                          "Filter, search, and export your spending records.")
        expenses = self.all_expenses()
        if not expenses:
            empty = self.card(self.content)
            empty.pack(fill="x")
            self.message(empty, "No expenses recorded yet. Add your first transaction in Manage Expense.")
            ttk.Button(self.content, text="Go to Manage Expense",
                       style="Accent.TButton",
                       command=lambda: self.show_page("Manage Expense")).pack(anchor="w", pady=12)
            return

        available_months = sorted({e["month"] for e in expenses}, reverse=True)
        if not available_months:
            available_months = [self.current_month]
        controls = tk.Frame(self.content, bg=c["bg"])
        controls.pack(fill="x", pady=(0, 14))
        month_var = tk.StringVar(value=self.current_month if self.current_month in available_months else available_months[0])
        category_var = tk.StringVar(value="All categories")
        search_var = tk.StringVar()

        def add_filter(label, variable, values=None, width=18):
            group = tk.Frame(controls, bg=c["bg"])
            group.pack(side="left", padx=(0, 14))
            tk.Label(group, text=label, bg=c["bg"], fg=c["text"],
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 5))
            if values is not None:
                widget = ttk.Combobox(group, textvariable=variable, values=values,
                                      state="readonly", width=width)
            else:
                widget = ttk.Entry(group, textvariable=variable, width=width)
            widget.pack()
            return widget

        month_box = add_filter("Month", month_var, available_months)
        category_box = add_filter("Category", category_var, ["All categories"] + sorted({e["category"] for e in expenses}))
        search_box = add_filter("Search description", search_var, None, 27)

        summary = tk.Frame(self.content, bg=c["bg"])
        summary.pack(fill="x", pady=(0, 14))
        for i in range(3):
            summary.columnconfigure(i, weight=1)
        table_holder = self.card(self.content, "Transactions")
        table_holder.pack(fill="both", expand=True)
        tree_holder = tk.Frame(table_holder, bg=c["card"])
        tree_holder.pack(fill="both", expand=True, padx=12, pady=12)

        self.history_tree = ttk.Treeview(tree_holder,
            columns=("ID", "Date", "Category", "Description", "Amount"),
            show="headings", height=12)
        for col, width in [("ID", 55), ("Date", 110), ("Category", 120),
                           ("Description", 300), ("Amount", 120)]:
            self.history_tree.heading(col, text=col)
            self.history_tree.column(col, width=width, anchor="e" if col == "Amount" else "w")
        self.history_tree.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(tree_holder, orient="vertical", command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")

        self.history_summary_labels = []
        for i in range(3):
            card = self.metric_card(summary, "", "")
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            self.history_summary_labels.append(card)

        def refresh(*_):
            # Apply month, category, then description filters to the full record list.
            filtered = [e for e in self.all_expenses() if e["month"] == month_var.get()]
            if category_var.get() != "All categories":
                filtered = [e for e in filtered if e["category"] == category_var.get()]
            needle = search_var.get().strip().lower()
            if needle:
                filtered = [e for e in filtered if needle in e["description"].lower()]
            total = sum(e["amount"] for e in filtered)
            vals = [
                ("Filtered total", money(total), ""),
                ("Transactions", str(len(filtered)), ""),
                ("Average transaction", money(total / len(filtered)) if filtered else money(0), "")
            ]
            for card, (label, value, _) in zip(self.history_summary_labels, vals):
                for child in card.winfo_children():
                    child.destroy()
                tk.Label(card, text=label, bg=c["card"], fg=c["muted"],
                         font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(14, 5))
                tk.Label(card, text=value, bg=c["card"], fg=c["accent"],
                         font=("Segoe UI", 20, "bold")).pack(anchor="w", padx=16, pady=(0, 14))
            for item in self.history_tree.get_children():
                self.history_tree.delete(item)
            for e in filtered:
                self.history_tree.insert("", "end", values=(
                    e["id"], e["date"], e["category"], e["description"], money(e["amount"])
                ))
            self.filtered_history = filtered

        actions = tk.Frame(self.content, bg=c["bg"])
        actions.pack(fill="x", pady=14)

        def export_csv():
            rows = getattr(self, "filtered_history", [])
            if not rows:
                messagebox.showinfo("Export", "There are no matching transactions to export.")
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
                initialfile=f"spendly_expenses_{month_var.get()}.csv"
            )
            if not path:
                return
            try:
                write_csv(path, rows)
            except OSError as error:
                messagebox.showerror("Export failed", f"Could not save the file. Close it if it is open elsewhere.\n\n{error}")
                return
            messagebox.showinfo("Export", "Filtered transactions exported successfully.")

        ttk.Button(actions, text="Export filtered transactions (CSV)",
                   style="Accent.TButton", command=export_csv).pack(side="left")

        # Compact category and largest-transaction summaries.
        lower = tk.Frame(self.content, bg=c["bg"])
        lower.pack(fill="x", pady=(0, 10))
        lower.columnconfigure(0, weight=1)
        lower.columnconfigure(1, weight=1)
        category_card = self.card(lower, "Category Breakdown")
        category_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        largest_card = self.card(lower, "Largest Transactions")
        largest_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        def update_lower(*_):
            for child in category_card.winfo_children()[1:]:
                child.destroy()
            for child in largest_card.winfo_children()[1:]:
                child.destroy()
            rows = getattr(self, "filtered_history", [])
            totals = {}
            # Recompute the breakdown and largest entries from the filtered rows only.
            for e in rows:
                totals[e["category"]] = totals.get(e["category"], 0) + e["amount"]
            if totals:
                self.draw_bar_chart(category_card, dict(sorted(totals.items(), key=lambda x: x[1], reverse=True)), height=150)
            else:
                self.message(category_card, "No matching category data.")
            biggest = sorted(rows, key=lambda e: e["amount"], reverse=True)[:5]
            if biggest:
                self.make_tree(largest_card, ("Date", "Category", "Amount"),
                               [[e["date"], e["category"], money(e["amount"])] for e in biggest], height=5)
            else:
                self.message(largest_card, "No matching transactions.")

        # Refresh the lower summaries whenever a filter changes.
        def refresh_all(*args):
            refresh(*args)
            update_lower()

        for widget in (month_box, category_box):
            widget.bind("<<ComboboxSelected>>", refresh_all)
        search_var.trace_add("write", lambda *_: refresh_all())
        refresh_all()


if __name__ == "__main__":
    root = tk.Tk()
    app = SpendlyApp(root)
    root.mainloop()
