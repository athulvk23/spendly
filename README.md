# Spendly

A desktop app for students to track spending, set a monthly budget and see where the money goes. Everything stays on your computer.

![Spendly overview](photos/overview.png)

## What it does

- **Overview:** totals, budget progress, six-month trend, spending by category and short insights.
- **Manage expenses:** add, edit and delete, with checks for bad amounts and future dates.
- **Budget:** one limit per month. It locks after saving to prevent accidental changes.
- **History:** filter by month or category, search, and export to CSV.
- **Dark and light themes.**

| Add an expense | History |
|---|---|
| ![Add an expense](photos/manage.png) | ![History](photos/history.png) |

The photos use made-up data.

## Run it

You need Python 3.10 or newer with Tkinter, which is included in the Windows installer. There is nothing else to install.

```sh
python app.py
```

Your records are kept in `expenses.db` next to the app. Set `SPENDLY_DB` to use a different file.

## Tests

```sh
python -m unittest discover -s tests
```

## AI used

I built this project with AI help: Google Antigravity while creating it, and Claude Code (Anthropic) to review it, fix bugs, write tests and prepare this README.
