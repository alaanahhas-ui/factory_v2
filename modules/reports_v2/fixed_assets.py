# -*- coding: utf-8 -*-
"""Fixed Assets v2: 12M Depreciation Forecast, Disposal Log."""
import tkinter as tk
from tkinter import ttk

from core.db import get_conn
from core.ui_helpers import get_colors, make_tree, make_button

from . import print_tree


def _build_tree(parent, title, cols, widths, rows, summary_fn=None, company_id=1):
    c = get_colors()
    tk.Label(parent, text=title, bg=c["bg"], fg=c["primary"],
             font=("Arial", 13, "bold")).pack(pady=(8, 4))
    f = tk.Frame(parent, bg=c["bg"])
    f.pack(fill="both", expand=True, padx=10, pady=6)
    tree = make_tree(f, cols, widths, 20)
    tree.pack(fill="both", expand=True, side="right")
    for r in rows:
        tree.insert("", "end", values=r)
    if summary_fn:
        tk.Label(parent, text=summary_fn(), bg=c["bg"], fg=c["primary"],
                 font=("Arial", 10, "bold")).pack(pady=4)
    make_button(parent, "🖨️ طباعة",
                lambda: print_tree(tree, title, company_id), "info").pack(pady=4)
    return tree


def _forecast(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT code, name, purchase_value, salvage_value,
                   useful_life_months, total_depreciated,
                   current_book_value
            FROM fixed_assets
            WHERE company_id=? AND state='open' AND is_deleted=0
        """, (company_id,))
        rows = []
        total_12 = 0.0
        for r in cur.fetchall():
            life = int(r["useful_life_months"] or 60)
            if life <= 0:
                continue
            monthly = (float(r["purchase_value"] or 0)
                       - float(r["salvage_value"] or 0)) / life
            dep_to_date = float(r["total_depreciated"] or 0)
            book = float(r["current_book_value"] or 0)
            depreciable = float(r["purchase_value"] or 0) - float(r["salvage_value"] or 0)
            remaining = max(0, depreciable - dep_to_date)
            year_amt = min(monthly * 12, remaining)
            total_12 += year_amt
            rows.append((r["code"], r["name"], f"{monthly:,.2f}",
                         f"{year_amt:,.2f}", f"{book:,.2f}",
                         f"{remaining:,.2f}"))
    finally:
        conn.close()
    _build_tree(
        parent, "توقع الإهلاك — 12 شهراً قادمة",
        ("الكود", "الأصل", "شهري", "سنوي", "القيمة الدفترية", "المتبقي للإهلاك"),
        [100, 220, 100, 100, 130, 130], rows,
        lambda: f"إجمالي الإهلاك المتوقع: {total_12:,.2f}", company_id,
    )


def _disposals(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT ad.disposal_date, fa.code, fa.name, ad.disposal_type,
                   ad.sale_amount, ad.gain_loss, ad.journal_entry_id
            FROM asset_disposal ad
            JOIN fixed_assets fa ON ad.asset_id = fa.id
            WHERE ad.company_id=?
            ORDER BY ad.disposal_date DESC
        """, (company_id,))
        rows = []
        for r in cur.fetchall():
            gl = float(r["gain_loss"] or 0)
            gl_txt = f"+{gl:,.2f}" if gl > 0 else f"{gl:,.2f}"
            rows.append((r["disposal_date"], r["code"], r["name"],
                         r["disposal_type"] or "-",
                         f"{r['sale_amount'] or 0:,.2f}", gl_txt,
                         "✅" if r["journal_entry_id"] else "⏳"))
    finally:
        conn.close()
    _build_tree(
        parent, "سجل التخلص من الأصول",
        ("التاريخ", "الكود", "الأصل", "النوع", "مبلغ البيع", "الربح/الخسارة", "مُرحّل"),
        [100, 100, 220, 100, 120, 120, 80], rows, company_id=company_id,
    )


def build(parent, app, company_id):
    c = get_colors()
    nb = ttk.Notebook(parent); nb.pack(fill="both", expand=True)
    for title, fn in [
        ("📅 12M Forecast", lambda p: _forecast(p, app, company_id)),
        ("🗑️ Disposals", lambda p: _disposals(p, app, company_id)),
    ]:
        t = tk.Frame(nb, bg=c["bg"]); nb.add(t, text=title)
        try:
            fn(t)
        except Exception as e:
            tk.Label(t, text=f"خطأ: {e}", bg=c["bg"], fg="red").pack(pady=30)
