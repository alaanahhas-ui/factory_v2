# -*- coding: utf-8 -*-
"""Inventory v2: Valuation, Aging, Reorder Alerts."""
from datetime import datetime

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


def _valuation(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT i.code, i.name, i.stock, i.cost,
                   (i.stock * i.cost) AS value
            FROM items i
            WHERE i.company_id=? AND i.is_deleted=0 AND i.is_active=1
              AND i.track_inventory=1
            ORDER BY (i.stock * i.cost) DESC
        """, (company_id,))
        rows = []
        total = 0.0
        for r in cur.fetchall():
            val = float(r["value"] or 0)
            total += val
            rows.append((r["code"], r["name"], f"{r['stock']:,.2f}",
                         f"{r['cost']:,.2f}", f"{val:,.2f}"))
    finally:
        conn.close()
    _build_tree(
        parent, "تقييم المخزون (Stock Valuation)",
        ("الكود", "الصنف", "الكمية", "التكلفة", "القيمة"),
        [100, 250, 100, 120, 150], rows,
        lambda: f"إجمالي قيمة المخزون: {total:,.2f}", company_id,
    )


def _reorder(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT i.code, i.name, i.stock, i.min_stock,
                   (i.min_stock - i.stock) AS shortfall
            FROM items i
            WHERE i.company_id=? AND i.is_deleted=0 AND i.is_active=1
              AND i.min_stock > 0 AND i.stock < i.min_stock
            ORDER BY shortfall DESC
        """, (company_id,))
        rows = [(r["code"], r["name"], f"{r['stock']:,.2f}",
                 f"{r['min_stock']:,.2f}", f"{r['shortfall']:,.2f}")
                for r in cur.fetchall()]
    finally:
        conn.close()
    _build_tree(
        parent, "تنبيهات الحد الأدنى (Reorder Alerts)",
        ("الكود", "الصنف", "المخزون", "الحد الأدنى", "النقص"),
        [100, 250, 100, 100, 100], rows,
        lambda: f"عدد الأصناف المحتاجة طلب: {len(rows)}", company_id,
    )


def _aging(parent, app, company_id):
    """Approximate age: oldest in-move date still in stock."""
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT i.code, i.name, i.stock,
                   MIN(sm.move_date) AS first_in
            FROM items i
            LEFT JOIN stock_moves sm
                ON sm.item_id = i.id AND sm.move_type='in'
            WHERE i.company_id=? AND i.is_deleted=0 AND i.is_active=1
              AND i.stock > 0
            GROUP BY i.id
            ORDER BY first_in ASC
        """, (company_id,))
        today = datetime.now().date()
        rows = []
        for r in cur.fetchall():
            age = 0
            if r["first_in"]:
                try:
                    f = datetime.strptime(r["first_in"], "%Y-%m-%d").date()
                    age = (today - f).days
                except Exception:
                    pass
            rows.append((r["code"], r["name"], f"{r['stock']:,.2f}",
                         r["first_in"] or "-", f"{age}"))
    finally:
        conn.close()
    _build_tree(
        parent, "تقرير أعمار المخزون (Stock Aging)",
        ("الكود", "الصنف", "المخزون", "أول استلام", "العمر (يوم)"),
        [100, 250, 100, 120, 100], rows, company_id=company_id,
    )


def build(parent, app, company_id):
    c = get_colors()
    nb = ttk.Notebook(parent); nb.pack(fill="both", expand=True)
    for title, fn in [
        ("💰 Valuation", lambda p: _valuation(p, app, company_id)),
        ("⏰ Aging", lambda p: _aging(p, app, company_id)),
        ("⚠️ Reorder", lambda p: _reorder(p, app, company_id)),
    ]:
        t = tk.Frame(nb, bg=c["bg"]); nb.add(t, text=title)
        try:
            fn(t)
        except Exception as e:
            tk.Label(t, text=f"خطأ: {e}", bg=c["bg"], fg="red").pack(pady=30)
