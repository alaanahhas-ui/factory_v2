# -*- coding: utf-8 -*-
"""Purchases v2: By Supplier, GRNI."""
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


def _by_supplier(parent, app, company_id):
    frm = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
    to = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT p.name AS sup, COUNT(pi.id) AS cnt,
                   COALESCE(SUM(pi.total_amount),0) AS total,
                   COALESCE(SUM(pi.paid_amount),0) AS paid
            FROM purchase_invoices pi
            LEFT JOIN partners p ON pi.partner_id = p.id
            WHERE pi.company_id=? AND pi.status='posted' AND pi.is_deleted=0
              AND pi.invoice_date BETWEEN ? AND ?
            GROUP BY pi.partner_id
            ORDER BY total DESC
        """, (company_id, frm, to))
        rows = [(r["sup"] or "-", r["cnt"],
                 f"{r['total']:,.2f}", f"{r['paid']:,.2f}")
                for r in cur.fetchall()]
    finally:
        conn.close()
    _build_tree(
        parent, f"المشتريات حسب المورد ({frm} → {to})",
        ("المورد", "عدد الفواتير", "الإجمالي", "المدفوع"),
        [200, 100, 150, 150], rows, company_id=company_id,
    )


def _grni(parent, app, company_id):
    """GRNI — Receipts posted but no invoice yet."""
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT pr.receipt_no, pr.receipt_date, p.name AS supplier,
                   COALESCE(SUM(prl.quantity * prl.unit_cost),0) AS total
            FROM purchase_receipts pr
            LEFT JOIN partners p ON pr.partner_id = p.id
            LEFT JOIN purchase_receipt_lines prl ON prl.receipt_id = pr.id
            WHERE pr.company_id=? AND pr.status='posted' AND pr.is_deleted=0
              AND pr.id NOT IN (
                  SELECT receipt_id FROM purchase_invoices
                  WHERE receipt_id IS NOT NULL AND is_deleted=0
                    AND status='posted'
              )
            GROUP BY pr.id
            ORDER BY pr.receipt_date DESC
        """, (company_id,))
        rows = [(r["receipt_no"], r["receipt_date"],
                 r["supplier"] or "-", f"{r['total']:,.2f}")
                for r in cur.fetchall()]
    finally:
        conn.close()
    total = sum(float(r[3].replace(",", "")) for r in rows) if rows else 0.0
    _build_tree(
        parent, "GRNI — استلامات بدون فواتير",
        ("رقم الاستلام", "التاريخ", "المورد", "القيمة"),
        [150, 120, 200, 150], rows,
        lambda: f"إجمالي GRNI: {total:,.2f}", company_id,
    )


def build(parent, app, company_id):
    c = get_colors()
    nb = ttk.Notebook(parent); nb.pack(fill="both", expand=True)
    for title, fn in [
        ("🏭 By Supplier", lambda p: _by_supplier(p, app, company_id)),
        ("📥 GRNI", lambda p: _grni(p, app, company_id)),
    ]:
        t = tk.Frame(nb, bg=c["bg"]); nb.add(t, text=title)
        try:
            fn(t)
        except Exception as e:
            tk.Label(t, text=f"خطأ: {e}", bg=c["bg"], fg="red").pack(pady=30)
