# -*- coding: utf-8 -*-
"""Accounting v2: Cash Flow, VAT Return, WHT, AR Aging, AP Aging."""
from datetime import datetime, timedelta

import tkinter as tk
from tkinter import ttk, messagebox

from core.db import get_conn
from core.ui_helpers import get_colors, make_tree, make_button

from . import print_tree


def _build_tree(parent, title, cols, widths, rows, summary_fn=None, company_id=1):
    c = get_colors()
    tk.Label(
        parent, text=title,
        bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold"),
    ).pack(pady=(8, 4))
    f = tk.Frame(parent, bg=c["bg"])
    f.pack(fill="both", expand=True, padx=10, pady=6)
    tree = make_tree(f, cols, widths, 20)
    tree.pack(fill="both", expand=True, side="right")
    for r in rows:
        tree.insert("", "end", values=r)
    if summary_fn:
        tk.Label(
            parent, text=summary_fn(),
            bg=c["bg"], fg=c["primary"], font=("Arial", 10, "bold"),
        ).pack(pady=4)
    make_button(
        parent, "🖨️ طباعة",
        lambda: print_tree(tree, title, company_id), "info",
    ).pack(pady=4)
    return tree


# ── 1. Cash Flow ──
def _report_cash_flow(parent, app, company_id):
    frm = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
    to = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT r.receipt_no, r.receipt_date, b.name AS account,
                   r.amount, COALESCE(r.description,'') AS descr
            FROM cash_receipts r
            LEFT JOIN banks b ON r.bank_id = b.id
            WHERE r.company_id=? AND r.status='posted' AND r.is_deleted=0
              AND r.receipt_date BETWEEN ? AND ?
            UNION ALL
            SELECT c.collection_no, c.collection_date, b.name,
                   c.amount, 'تحصيل عميل'
            FROM collections c
            LEFT JOIN banks b ON c.bank_id = b.id
            WHERE c.company_id=? AND c.status='posted' AND c.is_deleted=0
              AND c.collection_date BETWEEN ? AND ?
        """, (company_id, frm, to, company_id, frm, to))
        inflows = cur.fetchall()

        cur.execute("""
            SELECT p.payment_no, p.payment_date, b.name AS account,
                   p.amount, COALESCE(p.description,'') AS descr
            FROM cash_payments p
            LEFT JOIN banks b ON p.bank_id = b.id
            WHERE p.company_id=? AND p.status='posted' AND p.is_deleted=0
              AND p.payment_date BETWEEN ? AND ?
            UNION ALL
            SELECT sp.payment_no, sp.payment_date, b.name,
                   sp.amount, 'سداد مورد'
            FROM supplier_payments sp
            LEFT JOIN banks b ON sp.bank_id = b.id
            WHERE sp.company_id=? AND sp.status='posted' AND sp.is_deleted=0
              AND sp.payment_date BETWEEN ? AND ?
        """, (company_id, frm, to, company_id, frm, to))
        outflows = cur.fetchall()
    finally:
        conn.close()

    rows = []
    tin = tout = 0.0
    for r in inflows:
        amt = float(r["amount"] or 0)
        tin += amt
        rows.append(("⬇️ داخل", r["receipt_date"], r["receipt_no"],
                     r["account"] or "-", f"{amt:,.2f}", r["descr"]))
    for r in outflows:
        amt = float(r["amount"] or 0)
        tout += amt
        rows.append(("⬆️ خارج", r["payment_date"], r["payment_no"],
                     r["account"] or "-", f"{amt:,.2f}", r["descr"]))
    rows.sort(key=lambda x: x[1] or "", reverse=True)

    _build_tree(
        parent,
        f"قائمة التدفقات النقدية ({frm} → {to})",
        ("الاتجاه", "التاريخ", "المرجع", "الحساب", "المبلغ", "البيان"),
        [80, 100, 120, 180, 120, 260],
        rows,
        lambda: f"تدفق داخل: {tin:,.2f}  |  تدفق خارج: {tout:,.2f}  |  صافي: {tin - tout:,.2f}",
        company_id,
    )


# ── 2. VAT Return ──
def _report_vat_return(parent, app, company_id):
    frm = datetime.now().replace(day=1).strftime("%Y-%m-%d")
    to = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT COALESCE(SUM(sil.tax_amount), 0) AS vat
            FROM sales_invoice_lines sil
            JOIN sales_invoices si ON sil.invoice_id = si.id
            WHERE si.company_id=? AND si.status='posted' AND si.is_deleted=0
              AND si.invoice_date BETWEEN ? AND ?
        """, (company_id, frm, to))
        out_vat = float(cur.fetchone()["vat"] or 0)

        cur.execute("""
            SELECT COALESCE(SUM(pil.tax_amount), 0) AS vat
            FROM purchase_invoice_lines pil
            JOIN purchase_invoices pi ON pil.invoice_id = pi.id
            WHERE pi.company_id=? AND pi.status='posted' AND pi.is_deleted=0
              AND pi.invoice_date BETWEEN ? AND ?
        """, (company_id, frm, to))
        in_vat = float(cur.fetchone()["vat"] or 0)
    finally:
        conn.close()

    net = out_vat - in_vat
    net_label = "الصافي المستحق للمصلحة" if net >= 0 else "الصافي المسترد من المصلحة"
    rows = [
        ("ضريبة مخرجات (Sales VAT)", f"{out_vat:,.2f}"),
        ("ضريبة مدخلات (Purchase VAT)", f"{in_vat:,.2f}"),
        (net_label, f"{abs(net):,.2f}"),
    ]
    _build_tree(
        parent,
        f"إقرار ضريبة القيمة المضافة ({frm} → {to})",
        ("البند", "المبلغ"),
        [400, 200],
        rows,
        company_id=company_id,
    )


# ── 3. WHT ──
def _report_wht(parent, app, company_id):
    frm = datetime.now().replace(month=1, day=1).strftime("%Y-%m-%d")
    to = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT p.name AS supplier, pi.invoice_no, pi.invoice_date,
                   pi.untaxed_amount, pi.tax_amount
            FROM purchase_invoices pi
            LEFT JOIN partners p ON pi.partner_id = p.id
            WHERE pi.company_id=? AND pi.status='posted' AND pi.is_deleted=0
              AND pi.invoice_date BETWEEN ? AND ?
              AND COALESCE(pi.tax_amount,0) > 0
            ORDER BY pi.invoice_date DESC
        """, (company_id, frm, to))
        rows = [
            (r["supplier"] or "-", r["invoice_no"], r["invoice_date"],
             f"{r['untaxed_amount'] or 0:,.2f}",
             f"{r['tax_amount'] or 0:,.2f}")
            for r in cur.fetchall()
        ]
    finally:
        conn.close()
    total = sum(float(r[4].replace(",", "")) for r in rows) if rows else 0.0
    _build_tree(
        parent,
        f"تقرير ضريبة الاستقطاع (WHT) — {frm} → {to}",
        ("المورد", "رقم الفاتورة", "التاريخ", "الأساس", "الضريبة"),
        [200, 120, 100, 120, 120],
        rows,
        lambda: f"إجمالي الاستقطاع: {total:,.2f}",
        company_id,
    )


# ── 4/5. AR/AP Aging ──
def _report_aging(parent, app, company_id, partner_type="customer"):
    if partner_type == "customer":
        table = "sales_invoices"; due_col = "remaining_amount"
        label = "عميل"; title = "تقرير أعمار ديون العملاء (AR Aging)"
    else:
        table = "purchase_invoices"; due_col = "residual_amount"
        label = "مورد"; title = "تقرير أعمار ديون الموردين (AP Aging)"

    today = datetime.now().date()
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute(f"""
            SELECT p.name AS partner, i.invoice_no, i.invoice_date,
                   i.{due_col} AS due_amt
            FROM {table} i
            LEFT JOIN partners p ON i.partner_id = p.id
            WHERE i.company_id=? AND i.status='posted' AND i.is_deleted=0
              AND i.payment_state IN ('not_paid','partial')
              AND i.{due_col} > 0.01
            ORDER BY i.invoice_date
        """, (company_id,))
        rows = []
        buckets = {"0-30": 0.0, "31-60": 0.0, "61-90": 0.0, "90+": 0.0}
        for r in cur.fetchall():
            try:
                dt = datetime.strptime(r["invoice_date"], "%Y-%m-%d").date()
                age = (today - dt).days
            except Exception:
                age = 0
            if age <= 30:
                bk = "0-30"
            elif age <= 60:
                bk = "31-60"
            elif age <= 90:
                bk = "61-90"
            else:
                bk = "90+"
            amt = float(r["due_amt"] or 0)
            buckets[bk] += amt
            rows.append((r["partner"] or "-", r["invoice_no"], r["invoice_date"],
                         f"{age}", bk, f"{amt:,.2f}"))
    finally:
        conn.close()

    summary = "  |  ".join(f"{k}: {v:,.2f}" for k, v in buckets.items())
    _build_tree(
        parent, title,
        (label, "رقم الفاتورة", "التاريخ", "العمر (يوم)", "الفئة", "المتبقي"),
        [200, 120, 100, 100, 80, 120],
        rows, lambda: summary, company_id,
    )


def build(parent, app, company_id):
    c = get_colors()
    nb = ttk.Notebook(parent); nb.pack(fill="both", expand=True)
    tabs = [
        ("💵 Cash Flow", lambda p: _report_cash_flow(p, app, company_id)),
        ("🧾 VAT Return", lambda p: _report_vat_return(p, app, company_id)),
        ("📋 WHT", lambda p: _report_wht(p, app, company_id)),
        ("⏰ AR Aging", lambda p: _report_aging(p, app, company_id, "customer")),
        ("⏰ AP Aging", lambda p: _report_aging(p, app, company_id, "supplier")),
    ]
    for title, fn in tabs:
        t = tk.Frame(nb, bg=c["bg"]); nb.add(t, text=title)
        try:
            fn(t)
        except Exception as e:
            tk.Label(t, text=f"خطأ: {e}", bg=c["bg"], fg="red").pack(pady=30)
