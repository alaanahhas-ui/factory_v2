# -*- coding: utf-8 -*-
"""Production v2: WIP, Cost Variance, BOM Cost Rollup."""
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


def _wip(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT po.order_no, po.order_date, i.code, i.name,
                   po.quantity, po.total_cost, po.status
            FROM production_orders po
            LEFT JOIN items i ON po.product_id = i.id
            WHERE po.company_id=? AND po.is_deleted=0
              AND po.status IN ('in_progress','confirmed')
            ORDER BY po.order_date DESC
        """, (company_id,))
        rows = [(r["order_no"], r["order_date"],
                 f"{r['code'] or ''} - {r['name'] or ''}",
                 f"{r['quantity'] or 0:,.2f}",
                 f"{r['total_cost'] or 0:,.2f}",
                 r["status"] or "-")
                for r in cur.fetchall()]
    finally:
        conn.close()
    total = sum(float(r[4].replace(",", "")) for r in rows) if rows else 0.0
    _build_tree(
        parent, "WIP — الإنتاج تحت التشغيل",
        ("رقم الأمر", "التاريخ", "المنتج", "الكمية", "التكلفة", "الحالة"),
        [120, 100, 250, 100, 120, 100], rows,
        lambda: f"إجمالي WIP: {total:,.2f}", company_id,
    )


def _cost_variance(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT po.order_no, po.quantity,
                   COALESCE(po.material_cost,0) AS mat,
                   COALESCE(po.labor_cost,0) AS lab,
                   COALESCE(po.total_cost,0) AS tot,
                   COALESCE(po.qty_produced,0) AS produced
            FROM production_orders po
            WHERE po.company_id=? AND po.is_deleted=0
              AND po.status IN ('in_progress','completed')
            ORDER BY po.order_date DESC
        """, (company_id,))
        rows = []
        for r in cur.fetchall():
            qty = float(r["quantity"] or 0)
            unit = float(r["tot"] or 0) / qty if qty > 0 else 0
            produced = float(r["produced"] or 0)
            variance = (produced - qty) * unit
            rows.append((r["order_no"], f"{qty:,.2f}", f"{produced:,.2f}",
                         f"{r['mat']:,.2f}", f"{r['lab']:,.2f}",
                         f"{r['tot']:,.2f}", f"{variance:,.2f}"))
    finally:
        conn.close()
    _build_tree(
        parent, "تحليل انحراف التكلفة (Cost Variance)",
        ("رقم الأمر", "المخطط", "الفعلي", "مواد", "عمالة", "الإجمالي", "الانحراف"),
        [120, 90, 90, 120, 120, 120, 120], rows, company_id=company_id,
    )


def _bom_cost(parent, app, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT b.id, b.code, i.code AS prod_code, i.name AS prod_name,
                   b.quantity,
                   COALESCE(SUM(bc.quantity * COALESCE(bc.unit_cost, 0)), 0) AS total
            FROM bom b
            LEFT JOIN items i ON b.product_id = i.id
            LEFT JOIN bom_components bc ON bc.bom_id = b.id
            WHERE b.company_id=? AND b.is_deleted=0
            GROUP BY b.id
            ORDER BY b.id DESC
        """, (company_id,))
        rows = []
        for r in cur.fetchall():
            qty = float(r["quantity"] or 1)
            total = float(r["total"] or 0)
            unit = total / qty if qty > 0 else 0
            rows.append((r["code"],
                         f"{r['prod_code'] or ''} - {r['prod_name'] or ''}",
                         f"{qty:,.2f}", f"{total:,.2f}", f"{unit:,.2f}"))
    finally:
        conn.close()
    _build_tree(
        parent, "تكلفة قوائم المواد (BOM Cost Rollup)",
        ("كود BOM", "المنتج", "الكمية", "التكلفة الكلية", "تكلفة الوحدة"),
        [100, 250, 100, 150, 150], rows, company_id=company_id,
    )


def build(parent, app, company_id):
    c = get_colors()
    nb = ttk.Notebook(parent); nb.pack(fill="both", expand=True)
    for title, fn in [
        ("📊 WIP", lambda p: _wip(p, app, company_id)),
        ("📈 Variance", lambda p: _cost_variance(p, app, company_id)),
        ("💰 BOM Cost", lambda p: _bom_cost(p, app, company_id)),
    ]:
        t = tk.Frame(nb, bg=c["bg"]); nb.add(t, text=title)
        try:
            fn(t)
        except Exception as e:
            tk.Label(t, text=f"خطأ: {e}", bg=c["bg"], fg="red").pack(pady=30)
