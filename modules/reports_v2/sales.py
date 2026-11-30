# -*- coding: utf-8 -*-
"""Sales v2: By Salesperson, Commission, Margin."""
from datetime import datetime, timedelta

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


def _by_salesperson(parent, app, company_id):
    frm = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
    to = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT p.name AS rep, COUNT(si.id) AS cnt,
                   COALESCE(SUM(si.total_after_tax),0) AS total,
                   COALESCE(SUM(si.paid_amount),0) AS paid
            FROM sales_invoices si
            LEFT JOIN partners p ON si.sales_rep_id = p.id
            WHERE si.company_id=? AND si.status='posted' AND si.is_deleted=0
              AND si.invoice_date BETWEEN ? AND ?
            GROUP BY si.sales_rep_id
            ORDER BY total DESC
        """, (company_id, frm, to))
        rows = [(r["rep"] or "-", r["cnt"],
                 f"{r['total']:,.2f}", f"{r['paid']:,.2f}")
                for r in cur.fetchall()]
    finally:
        conn.close()
    _build_tree(
        parent, f"المبيعات حسب المندوب ({frm} → {to})",
        ("المندوب", "عدد الفواتير", "إجمالي المبيعات", "المدفوع"),
        [200, 100, 150, 150], rows, company_id=company_id,
    )


def _commission(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT p.name AS rep, p.commission_type, p.commission_rate,
                   COALESCE(SUM(si.total_after_tax),0) AS total
            FROM sales_invoices si
            JOIN partners p ON si.sales_rep_id = p.id
            WHERE si.company_id=? AND si.status='posted' AND si.is_deleted=0
            GROUP BY si.sales_rep_id
        """, (company_id,))
        raw = cur.fetchall()
    finally:
        conn.close()

    rows = []
    for r in raw:
        total = float(r["total"] or 0)
        ct = r["commission_type"] or "none"
        rate = float(r["commission_rate"] or 0)
        if ct == "percentage":
            comm = total * rate / 100.0
        else:
            comm = 0.0
        rows.append((r["rep"] or "-", ct, f"{rate}", f"{total:,.2f}", f"{comm:,.2f}"))
    _build_tree(
        parent, "تقرير عمولات المندوبين",
        ("المندوب", "النوع", "النسبة/القيمة", "المبيعات", "العمولة"),
        [180, 100, 100, 150, 120], rows, company_id=company_id,
    )


def _margin(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT i.code, i.name,
                   COALESCE(SUM(sil.quantity),0) AS qty,
                   COALESCE(SUM(sil.total_amount),0) AS revenue,
                   COALESCE(SUM(sil.quantity * sil.cost_price),0) AS cost
            FROM sales_invoice_lines sil
            JOIN sales_invoices si ON sil.invoice_id = si.id
            JOIN items i ON sil.item_id = i.id
            WHERE si.company_id=? AND si.status='posted' AND si.is_deleted=0
            GROUP BY sil.item_id
            ORDER BY (COALESCE(SUM(sil.total_amount),0)
                      - COALESCE(SUM(sil.quantity * sil.cost_price),0)) DESC
        """, (company_id,))
        rows = []
        for r in cur.fetchall():
            revenue = float(r["revenue"] or 0)
            cost = float(r["cost"] or 0)
            profit = revenue - cost
            pct = (profit / revenue * 100) if revenue > 0 else 0
            rows.append((r["code"], r["name"], f"{r['qty']:,.2f}",
                         f"{revenue:,.2f}", f"{cost:,.2f}",
                         f"{profit:,.2f}", f"{pct:.1f}%"))
    finally:
        conn.close()
    _build_tree(
        parent, "تحليل هامش الربح للأصناف",
        ("الكود", "الصنف", "الكمية", "الإيراد", "التكلفة", "الربح", "الهامش %"),
        [100, 200, 100, 120, 120, 120, 90], rows, company_id=company_id,
    )


def build(parent, app, company_id):
    c = get_colors()
    nb = ttk.Notebook(parent); nb.pack(fill="both", expand=True)
    for title, fn in [
        ("👤 By Salesperson", lambda p: _by_salesperson(p, app, company_id)),
        ("💰 Commission", lambda p: _commission(p, app, company_id)),
        ("📊 Margin", lambda p: _margin(p, app, company_id)),
    ]:
        t = tk.Frame(nb, bg=c["bg"]); nb.add(t, text=title)
        try:
            fn(t)
        except Exception as e:
            tk.Label(t, text=f"خطأ: {e}", bg=c["bg"], fg="red").pack(pady=30)
