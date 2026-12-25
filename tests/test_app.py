import csv
import os
import sqlite3
import sys
import tempfile
import tkinter as tk
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app


class SpendlyTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = mock.patch.object(app, "DB_NAME", os.path.join(self.folder.name, "test.db"))
        self.db.start()
        app.initialize_database()

    def tearDown(self):
        self.db.stop()
        self.folder.cleanup()

    def add(self, amount, category="Food", description="", day=None):
        with app.get_connection() as conn:
            conn.execute(
                "INSERT INTO expenses (amount, category, description, expense_date) VALUES (?, ?, ?, ?)",
                (amount, category, description, (day or date.today()).isoformat()),
            )


class LogicTest(SpendlyTest):
    def test_amounts(self):
        self.assertEqual(app.parse_amount(" 1,250.456 "), 1250.46)
        for bad in ("", "abc", "0", "-5", "nan", "inf", "-inf", "1e999", "0.001", None):
            self.assertIsNone(app.parse_amount(bad), bad)

    def test_money_keeps_paise(self):
        self.assertEqual(app.money(99.5), "₹99.50")
        self.assertEqual(app.money(1200), "₹1,200")
        self.assertEqual(app.money(-50), "-₹50")

    def test_dates(self):
        self.assertEqual(app.valid_date("2026-02-28"), date(2026, 2, 28))
        self.assertIsNone(app.valid_date("2026-02-30"))

    def test_budget_is_saved_once_per_month(self):
        app.save_budget("2026-12", 5000)
        with self.assertRaises(sqlite3.IntegrityError):
            app.save_budget("2026-12", 9000)
        self.assertEqual(app.get_budget("2026-12"), 5000)

    def test_csv_export_neutralises_formulas(self):
        self.add(10, description="=1+1")
        path = os.path.join(self.folder.name, "out.csv")
        app.write_csv(path, app.load_expenses())
        with open(path, encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(rows[0]["description"], "'=1+1")


class ScreenTest(SpendlyTest):
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        for name in ("showinfo", "showerror", "showwarning"):
            patcher = mock.patch.object(app.messagebox, name)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.root.destroy()
        super().tearDown()

    def widgets(self, kind, parent=None):
        found = []
        for child in (parent or self.root).winfo_children():
            if isinstance(child, kind):
                found.append(child)
            found += self.widgets(kind, child)
        return found

    def press(self, text):
        next(b for b in self.widgets(app.ttk.Button) if text in str(b["text"])).invoke()

    def test_every_page_opens_in_both_themes_empty_and_full(self):
        ui = app.SpendlyApp(self.root)
        for _ in range(2):
            for page in ("Overview", "Manage Expense", "Budget", "Expense History"):
                ui.show_page(page)
                self.root.update_idletasks()
                self.assertTrue(ui.content.winfo_children())
            ui.toggle_theme()
            self.add(250.5, description="Lunch")
            app.get_budget(ui.current_month) or app.save_budget(ui.current_month, 200)

    def entries(self, ui, tab):
        notebook = self.widgets(app.ttk.Notebook, ui.content)[0]
        frame = notebook.nametowidget(notebook.tabs()[tab])
        return [e for e in frame.winfo_children() if type(e) is app.ttk.Entry]

    def fill(self, entry, text):
        entry.delete(0, "end")
        entry.insert(0, text)

    def test_add_then_edit(self):
        ui = app.SpendlyApp(self.root)
        ui.show_page("Manage Expense")
        amount, description, _day = self.entries(ui, 0)
        self.fill(amount, "120.50")
        self.fill(description, "Bus pass")
        self.press("Save Expense")
        self.assertEqual(app.load_expenses()[0]["amount"], 120.5)

        self.fill(self.entries(ui, 1)[0], "99")
        self.press("Save Changes")
        self.assertEqual(app.load_expenses()[0]["amount"], 99)

    def test_edit_rejects_a_future_date_and_nan(self):
        self.add(50)
        ui = app.SpendlyApp(self.root)
        ui.show_page("Manage Expense")
        amount, _description, day = self.entries(ui, 1)
        self.fill(day, (date.today() + timedelta(days=3)).isoformat())
        self.press("Save Changes")
        self.fill(day, date.today().isoformat())
        self.fill(amount, "nan")
        self.press("Save Changes")
        self.assertEqual(self.showerror.call_count, 2)
        saved = app.load_expenses()[0]
        self.assertEqual((saved["amount"], saved["date"]), (50, date.today().isoformat()))

    def test_failed_export_shows_a_message(self):
        self.add(50)
        ui = app.SpendlyApp(self.root)
        ui.show_page("Expense History")
        with mock.patch.object(app.filedialog, "asksaveasfilename", return_value=self.folder.name):
            self.press("Export")
        self.showerror.assert_called_once()


if __name__ == "__main__":
    unittest.main()
