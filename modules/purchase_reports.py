# -*- coding: utf-8 -*-
"""
Factory v3 — Purchase Reports Module (v15.1 - Fixed os & Print)
"""
import os  # تم إضافة هذا السطر لحل خطأ name 'os' is not defined
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree
from printing.pdf_base import (
    build_document, get_company_info, get_letterhead, fmt_num, fmt_date
)


class PurchaseReportsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="📉 تقارير المشتريات", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_statement = tk.Frame(notebook, bg=c["bg"])
        tab_totals = tk.Frame(notebook, bg=c["bg"])
        tab_aging = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_statement, text="📄 كشف حساب مورد")
        notebook.add(tab_totals, text="📊 إجمالي الموردين")
        notebook.add(tab_aging, text="⏳ أعمار الديون")

        SupplierStatementTab(self.app, self.company_id, tab_statement).build()
        SuppliersTotalTab(self.app, self.company_id, tab_totals).build()
        SuppliersAgingTab(self.app, self.company_id, tab_aging).build()


# ============================================================
# 1. كشف حساب مورد
# ============================================================
class SupplierStatementTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()
        mode_frame = tk.Frame(self.parent, bg=c["bg"])
        mode_frame.pack(fill="x", padx=10, pady=(5, 0))

        tk.Label(mode_frame, text="طريقة الحساب:", bg=c["bg"], fg=c["primary"], font=("Arial", 10, "bold")).pack(side="right", padx=5)
        self.mode_var = tk.StringVar(value="docs")
        tk.Radiobutton(mode_frame, text="📄 مستندات (فواتير + سندات + مرتجعات)", variable=self.mode_var, value="docs", bg=c["bg"], command=self._on_mode_change).pack(side="right", padx=5)
        tk.Radiobutton(mode_frame, text="📒 قيود محاسبية (دقيق 100%)", variable=self.mode_var, value="journal", bg=c["bg"], command=self._on_mode_change).pack(side="right", padx=5)

        filter_frame = tk.LabelFrame(self.parent, text=" الفلاتر ", bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(value=(datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="المورد:", bg=c["bg"]).pack(side="right", padx=5)
        self.supplier_var = tk.StringVar(value="الكل")
        self.supplier_cb = ttk.Combobox(filter_frame, textvariable=self.supplier_var, values=[], state="readonly", width=25)
        self.supplier_cb.pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)

        cols = ("التاريخ", "اسم المورد", "النوع", "رقم المستند", "مدين", "دائن", "الرصيد")
        self.tree = make_tree(self.parent, cols, [100, 160, 120, 130, 110, 110, 120], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(self.parent, text="إجمالي المدين: 0.00 | إجمالي الدائن: 0.00 | الرصيد: 0.00", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"))
        self.summary_label.pack(pady=5)

        self._load_suppliers()
        self._refresh()

    def _on_mode_change(self):
        self._refresh()

    def _load_suppliers(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT name FROM partners WHERE company_id=? AND is_deleted=0 AND type IN ('supplier', 'both') ORDER BY name", (self.company_id,))
            suppliers = ["الكل"] + [r["name"] for r in cur.fetchall()]
            conn.close()
            self.supplier_cb["values"] = suppliers
        except Exception:
            self.supplier_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        self._rows_data = []
        try:
            if self.mode_var.get() == "journal":
                self._refresh_from_journal()
            else:
                self._refresh_from_documents()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _refresh_from_documents(self):
        conn = get_conn()
        cur = conn.cursor()
        supplier_id = None
        if self.supplier_var.get() != "الكل":
            cur.execute("SELECT id FROM partners WHERE name=? AND company_id=?", (self.supplier_var.get(), self.company_id))
            row = cur.fetchone()
            if row: supplier_id = row["id"]

        sql_inv = "SELECT pi.invoice_no AS doc_no, pi.invoice_date AS doc_date, 'فاتورة مشتريات' AS doc_type, 0 AS debit, pi.total_amount AS credit, COALESCE(p.name, '-') AS supplier_name FROM purchase_invoices pi LEFT JOIN partners p ON pi.partner_id = p.id WHERE pi.company_id=? AND pi.status='posted' AND pi.invoice_date BETWEEN ? AND ?"
        params_inv = [self.company_id, self.from_var.get(), self.to_var.get()]
        if supplier_id: sql_inv += " AND pi.partner_id=?"; params_inv.append(supplier_id)

        sql_pay = "SELECT sp.payment_no AS doc_no, sp.payment_date AS doc_date, 'سداد مورد' AS doc_type, sp.amount AS debit, 0 AS credit, COALESCE(p.name, '-') AS supplier_name FROM supplier_payments sp LEFT JOIN partners p ON sp.partner_id = p.id WHERE sp.company_id=? AND sp.status='posted' AND sp.payment_date BETWEEN ? AND ?"
        params_pay = [self.company_id, self.from_var.get(), self.to_var.get()]
        if supplier_id: sql_pay += " AND sp.partner_id=?"; params_pay.append(supplier_id)

        sql_ret = "SELECT pr.return_no AS doc_no, pr.return_date AS doc_date, 'مرتجع مشتريات' AS doc_type, pr.net_amount AS debit, 0 AS credit, COALESCE(p.name, '-') AS supplier_name FROM purchase_returns pr LEFT JOIN partners p ON pr.partner_id = p.id WHERE pr.company_id=? AND pr.status='posted' AND pr.return_date BETWEEN ? AND ?"
        params_ret = [self.company_id, self.from_var.get(), self.to_var.get()]
        if supplier_id: sql_ret += " AND pr.partner_id=?"; params_ret.append(supplier_id)

        combined_sql = f"SELECT * FROM ({sql_inv} UNION ALL {sql_pay} UNION ALL {sql_ret}) ORDER BY doc_date, doc_no"
        cur.execute(combined_sql, params_inv + params_pay + params_ret)
        rows = cur.fetchall()
        conn.close()

        total_debit = 0; total_credit = 0; balance = 0
        for row in rows:
            debit = float(row["debit"] or 0); credit = float(row["credit"] or 0)
            balance += credit - debit; total_debit += debit; total_credit += credit
            self.tree.insert("", "end", values=(row["doc_date"], row["supplier_name"], row["doc_type"], row["doc_no"], f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"))
            self._rows_data.append({"date": row["doc_date"], "supplier": row["supplier_name"], "type": row["doc_type"], "doc_no": row["doc_no"], "debit": debit, "credit": credit, "balance": balance})

        self.summary_label.config(text=f"📄 (مستندات) إجمالي المدين: {total_debit:,.2f} | إجمالي الدائن: {total_credit:,.2f} | الرصيد: {balance:,.2f}")

    def _refresh_from_journal(self):
        conn = get_conn()
        cur = conn.cursor()
        supplier_id = None
        if self.supplier_var.get() != "الكل":
            cur.execute("SELECT id FROM partners WHERE name=? AND company_id=?", (self.supplier_var.get(), self.company_id))
            row = cur.fetchone()
            if row: supplier_id = row["id"]

        sql = """
            SELECT je.entry_no AS doc_no, je.entry_date AS doc_date, je.source_type AS doc_type,
                   jl.debit AS debit, jl.credit AS credit, COALESCE(p.name, '-') AS supplier_name
            FROM journal_entries je
            JOIN journal_lines jl ON jl.entry_id = je.id
            JOIN chart_of_accounts coa ON jl.account_id = coa.id
            LEFT JOIN partners p ON jl.partner_id = p.id
            WHERE je.company_id = ? AND je.status = 'posted' AND coa.account_type = 'liability'
              AND jl.partner_id IS NOT NULL AND je.entry_date BETWEEN ? AND ?
        """
        params = [self.company_id, self.from_var.get(), self.to_var.get()]
        if supplier_id: sql += " AND jl.partner_id = ?"; params.append(supplier_id)
        sql += " ORDER BY je.entry_date, je.entry_no"

        cur.execute(sql, params)
        rows = cur.fetchall()
        conn.close()

        total_debit = 0; total_credit = 0; balance = 0
        for row in rows:
            debit = float(row["debit"] or 0); credit = float(row["credit"] or 0)
            balance += credit - debit; total_debit += debit; total_credit += credit
            src = row["doc_type"] or "manual"
            type_map = {"purchase_invoice": "فاتورة مشتريات", "supplier_payment": "سداد مورد", "purchase_return": "مرتجع مشتريات", "journal_entry": "قيد يومية", "manual": "يدوي"}
            doc_type = type_map.get(src, src)
            self.tree.insert("", "end", values=(row["doc_date"], row["supplier_name"], doc_type, row["doc_no"], f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"))
            self._rows_data.append({"date": row["doc_date"], "supplier": row["supplier_name"], "type": doc_type, "doc_no": row["doc_no"], "debit": debit, "credit": credit, "balance": balance})

        self.summary_label.config(text=f"📒 (قيود) إجمالي المدين: {total_debit:,.2f} | إجمالي الدائن: {total_credit:,.2f} | الرصيد: {balance:,.2f}")

    def _print_pdf(self):
        if not self._rows_data:
            return messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "purchase_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({"#": idx, "date": r["date"] or "-", "supplier": r["supplier"] or "-", "type": r["type"] or "-", "doc_no": r["doc_no"] or "-", "debit": fmt_num(r["debit"]) if r["debit"] else "-", "credit": fmt_num(r["credit"]) if r["credit"] else "-", "balance": fmt_num(r["balance"])})

            columns = [("#", "#", 6, "CENTER"), ("date", "التاريخ", 15, "CENTER"), ("supplier", "اسم المورد", 25, "RIGHT"), ("type", "النوع", 18, "CENTER"), ("doc_no", "رقم المستند", 20, "CENTER"), ("debit", "مدين", 15, "CENTER"), ("credit", "دائن", 15, "CENTER"), ("balance", "الرصيد", 18, "CENTER")]
            mode_label = "قيود محاسبية" if self.mode_var.get() == "journal" else "مستندات"
            total_debit = sum(r["debit"] for r in self._rows_data)
            total_credit = sum(r["credit"] for r in self._rows_data)
            balance = total_credit - total_debit

            pdf_path = build_document(
                company_info=company_info, doc_title=f"كشف حساب مورد ({mode_label})",
                doc_header_fields=[("المورد", self.supplier_var.get()), ("طريقة الحساب", mode_label), ("من تاريخ", self.from_var.get()), ("إلى تاريخ", self.to_var.get()), ("تاريخ الطباعة", datetime.now().strftime("%Y-%m-%d %H:%M"))],
                lines_data=lines_data, lines_columns=columns,
                totals_data=[("إجمالي المدين", total_debit, False), ("إجمالي الدائن", total_credit, False), ("الرصيد النهائي", balance, True)],
                signatures=["مدير المشتريات", "حسابات الموردين", "المدير المالي"],
                qr_data=f"SUP:{self.supplier_var.get()}|MODE:{mode_label}|BAL:{fmt_num(balance)}",
                orientation="landscape", letterhead=letterhead
            )
            if pdf_path: os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app)


# ============================================================
# 2. إجمالي الموردين
# ============================================================
class SuppliersTotalTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent; self.tree = None; self._rows_data = []

    def build(self):
        c = get_colors()
        mode_frame = tk.Frame(self.parent, bg=c["bg"])
        mode_frame.pack(fill="x", padx=10, pady=(5, 0))
        tk.Label(mode_frame, text="طريقة الحساب:", bg=c["bg"], fg=c["primary"], font=("Arial", 10, "bold")).pack(side="right", padx=5)
        self.mode_var = tk.StringVar(value="docs")
        tk.Radiobutton(mode_frame, text="📄 مستندات", variable=self.mode_var, value="docs", bg=c["bg"], command=self._on_mode_change).pack(side="right", padx=5)
        tk.Radiobutton(mode_frame, text="📒 قيود محاسبية", variable=self.mode_var, value="journal", bg=c["bg"], command=self._on_mode_change).pack(side="right", padx=5)

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)

        cols = ("#", "اسم المورد", "الهاتف", "إجمالي المشتريات", "إجمالي المرتجعات", "إجمالي المدفوع", "الرصيد المستحق")
        self.tree = make_tree(self.parent, cols, [40, 200, 100, 110, 110, 110, 110], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.total_label = tk.Label(self.parent, text="إجمالي المستحقات: 0.00", bg=c["bg"], fg=c["danger"], font=("Arial", 12, "bold"))
        self.total_label.pack(pady=5)
        self._refresh()

    def _on_mode_change(self): self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        self._rows_data = []
        try:
            if self.mode_var.get() == "journal": self._refresh_from_journal()
            else: self._refresh_from_documents()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _refresh_from_documents(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT p.id, p.name, p.phone,
                   COALESCE((SELECT SUM(pi.total_amount) FROM purchase_invoices pi WHERE pi.partner_id = p.id AND pi.company_id = p.company_id AND pi.status = 'posted'), 0) AS total_purchases,
                   COALESCE((SELECT SUM(pr.net_amount) FROM purchase_returns pr WHERE pr.partner_id = p.id AND pr.company_id = p.company_id AND pr.status = 'posted'), 0) AS total_returns,
                   COALESCE((SELECT SUM(sp.amount) FROM supplier_payments sp WHERE sp.partner_id = p.id AND sp.company_id = p.company_id AND sp.status = 'posted'), 0) AS total_paid,
                   (COALESCE((SELECT SUM(pi.total_amount) FROM purchase_invoices pi WHERE pi.partner_id = p.id AND pi.company_id = p.company_id AND pi.status = 'posted'), 0) - COALESCE((SELECT SUM(pr.net_amount) FROM purchase_returns pr WHERE pr.partner_id = p.id AND pr.company_id = p.company_id AND pr.status = 'posted'), 0) - COALESCE((SELECT SUM(sp.amount) FROM supplier_payments sp WHERE sp.partner_id = p.id AND sp.company_id = p.company_id AND sp.status = 'posted'), 0)) AS balance
            FROM partners p WHERE p.company_id = ? AND p.is_deleted = 0 AND p.type IN ('supplier', 'both') ORDER BY balance DESC
        """, (self.company_id,))
        total_balance = 0
        for idx, row in enumerate(cur.fetchall(), 1):
            balance = float(row["balance"] or 0)
            total_balance += balance
            self.tree.insert("", "end", values=(idx, row["name"], row["phone"] or "-", f"{float(row['total_purchases'] or 0):,.2f}", f"{float(row['total_returns'] or 0):,.2f}", f"{float(row['total_paid'] or 0):,.2f}", f"{balance:,.2f}"))
            self._rows_data.append({"name": row["name"], "phone": row["phone"] or "-", "purchases": float(row["total_purchases"] or 0), "returns": float(row["total_returns"] or 0), "paid": float(row["total_paid"] or 0), "balance": balance})
        conn.close()
        self.total_label.config(text=f"📄 (مستندات) إجمالي المستحقات: {total_balance:,.2f}")

    def _refresh_from_journal(self):
        conn = get_conn(); cur = conn.cursor()
        sql = """
            SELECT p.id, p.name, p.phone,
                   COALESCE(SUM(jl.debit), 0) AS total_purchases,
                   COALESCE(SUM(jl.credit), 0) AS total_paid,
                   COALESCE(SUM(jl.credit) - SUM(jl.debit), 0) AS balance
            FROM partners p
            LEFT JOIN journal_lines jl ON jl.partner_id = p.id
            LEFT JOIN journal_entries je ON jl.entry_id = je.id
            LEFT JOIN chart_of_accounts coa ON jl.account_id = coa.id
            WHERE p.company_id = ? AND p.is_deleted = 0 AND p.type IN ('supplier', 'both') AND je.status = 'posted' AND coa.account_type = 'liability'
            GROUP BY p.id ORDER BY balance DESC
        """
        cur.execute(sql, (self.company_id,))
        total_balance = 0
        for idx, row in enumerate(cur.fetchall(), 1):
            balance = float(row["balance"] or 0)
            total_balance += balance
            self.tree.insert("", "end", values=(idx, row["name"], row["phone"] or "-", f"{float(row['total_purchases'] or 0):,.2f}", "0.00", f"{float(row['total_paid'] or 0):,.2f}", f"{balance:,.2f}"))
            self._rows_data.append({"name": row["name"], "phone": row["phone"] or "-", "purchases": float(row["total_purchases"] or 0), "returns": 0.0, "paid": float(row["total_paid"] or 0), "balance": balance})
        conn.close()
        self.total_label.config(text=f"📒 (قيود) إجمالي المستحقات: {total_balance:,.2f}")

    def _print_pdf(self):
        if not self._rows_data: return messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "purchase_report", conn)
            conn.close()
            lines_data = [{"#": idx, "name": r["name"], "phone": r["phone"], "purchases": fmt_num(r["purchases"]), "returns": fmt_num(r["returns"]), "paid": fmt_num(r["paid"]), "balance": fmt_num(r["balance"])} for idx, r in enumerate(self._rows_data, 1)]
            columns = [("#", "#", 6, "CENTER"), ("name", "اسم المورد", 30, "RIGHT"), ("phone", "الهاتف", 15, "CENTER"), ("purchases", "إجمالي المشتريات", 18, "CENTER"), ("returns", "إجمالي المرتجعات", 18, "CENTER"), ("paid", "إجمالي المدفوع", 18, "CENTER"), ("balance", "الرصيد المستحق", 18, "CENTER")]
            total_balance = sum(r["balance"] for r in self._rows_data)
            mode_label = "قيود محاسبية" if self.mode_var.get() == "journal" else "مستندات"
            pdf_path = build_document(
                company_info=company_info, doc_title=f"إجمالي الموردين ({mode_label})",
                doc_header_fields=[("طريقة الحساب", mode_label), ("تاريخ الطباعة", datetime.now().strftime("%Y-%m-%d %H:%M"))],
                lines_data=lines_data, lines_columns=columns,
                totals_data=[("إجمالي المستحقات", total_balance, True)],
                signatures=["مدير المشتريات", "حسابات الموردين", "المدير المالي"],
                qr_data=f"TOTAL_SUPPLIERS|MODE:{mode_label}|BAL:{fmt_num(total_balance)}",
                orientation="landscape", letterhead=letterhead
            )
            if pdf_path: os.startfile(pdf_path)
        except Exception as e: messagebox.showerror("خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app)


# ============================================================
# 3. أعمار الديون
# ============================================================
class SuppliersAgingTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent; self.tree = None; self._rows_data = []

    def build(self):
        c = get_colors()
        info_frame = tk.Frame(self.parent, bg=c["bg"])
        info_frame.pack(fill="x", padx=10, pady=(5, 0))
        tk.Label(info_frame, text="ℹ️ هذا التقرير يعتمد على المستندات (تاريخ استحقاق الفواتير) ويخصم المرتجعات", bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)).pack(side="right", padx=5)

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)

        cols = ("#", "اسم المورد", "الرصيد", "0-30 يوم", "31-60 يوم", "61-90 يوم", "91-180 يوم", "+180 يوم")
        self.tree = make_tree(self.parent, cols, [40, 200, 100, 90, 90, 90, 90, 100], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.total_label = tk.Label(self.parent, text="إجمالي الديون: 0.00", bg=c["bg"], fg=c["danger"], font=("Arial", 12, "bold"))
        self.total_label.pack(pady=5)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        self._rows_data = []
        try:
            today = datetime.now().date()
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT p.id, p.name, pi.invoice_date, pi.due_date, (pi.total_amount - pi.paid_amount) AS remaining
                FROM partners p JOIN purchase_invoices pi ON pi.partner_id = p.id
                WHERE p.company_id = ? AND p.is_deleted = 0 AND p.type IN ('supplier', 'both') AND pi.status = 'posted' AND (pi.total_amount - pi.paid_amount) > 0.01
            """, (self.company_id,))
            invoices = cur.fetchall()

            cur.execute("""
                SELECT p.id, p.name, pr.return_date AS invoice_date, pr.return_date AS due_date, pr.net_amount AS remaining
                FROM partners p JOIN purchase_returns pr ON pr.partner_id = p.id
                WHERE p.company_id = ? AND p.is_deleted = 0 AND p.type IN ('supplier', 'both') AND pr.status = 'posted'
            """, (self.company_id,))
            returns = cur.fetchall()

            buckets = {}
            for row in invoices:
                due_str = row["due_date"] or row["invoice_date"]
                try: due = datetime.strptime(due_str, "%Y-%m-%d").date()
                except Exception: due = today
                days_overdue = (today - due).days; remaining = float(row["remaining"] or 0); sid = row["id"]
                if sid not in buckets: buckets[sid] = {"name": row["name"], "balance": 0, "b1": 0, "b2": 0, "b3": 0, "b4": 0, "b5": 0}
                buckets[sid]["balance"] += remaining
                if days_overdue <= 30: buckets[sid]["b1"] += remaining
                elif days_overdue <= 60: buckets[sid]["b2"] += remaining
                elif days_overdue <= 90: buckets[sid]["b3"] += remaining
                elif days_overdue <= 180: buckets[sid]["b4"] += remaining
                else: buckets[sid]["b5"] += remaining

            for row in returns:
                due_str = row["due_date"] or row["invoice_date"]
                try: due = datetime.strptime(due_str, "%Y-%m-%d").date()
                except Exception: due = today
                days_overdue = (today - due).days; remaining = float(row["remaining"] or 0); sid = row["id"]
                if sid not in buckets: buckets[sid] = {"name": row["name"], "balance": 0, "b1": 0, "b2": 0, "b3": 0, "b4": 0, "b5": 0}
                buckets[sid]["balance"] -= remaining
                if days_overdue <= 30: buckets[sid]["b1"] -= remaining
                elif days_overdue <= 60: buckets[sid]["b2"] -= remaining
                elif days_overdue <= 90: buckets[sid]["b3"] -= remaining
                elif days_overdue <= 180: buckets[sid]["b4"] -= remaining
                else: buckets[sid]["b5"] -= remaining

            conn.close()
            total_balance = 0
            for idx, (sid, b) in enumerate(sorted(buckets.items(), key=lambda x: -x[1]["balance"]), 1):
                total_balance += b["balance"]
                self.tree.insert("", "end", values=(idx, b["name"], f"{b['balance']:,.2f}", f"{b['b1']:,.2f}", f"{b['b2']:,.2f}", f"{b['b3']:,.2f}", f"{b['b4']:,.2f}", f"{b['b5']:,.2f}"))
                self._rows_data.append({"name": b["name"], "balance": b["balance"], "b1": b["b1"], "b2": b["b2"], "b3": b["b3"], "b4": b["b4"], "b5": b["b5"]})
            self.total_label.config(text=f"إجمالي الديون: {total_balance:,.2f}")
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data: return messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "purchase_report", conn)
            conn.close()
            lines_data = [{"#": idx, "name": r["name"], "balance": fmt_num(r["balance"]), "b1": fmt_num(r["b1"]), "b2": fmt_num(r["b2"]), "b3": fmt_num(r["b3"]), "b4": fmt_num(r["b4"]), "b5": fmt_num(r["b5"])} for idx, r in enumerate(self._rows_data, 1)]
            columns = [("#", "#", 6, "CENTER"), ("name", "اسم المورد", 30, "RIGHT"), ("balance", "الرصيد", 15, "CENTER"), ("b1", "0-30 يوم", 15, "CENTER"), ("b2", "31-60 يوم", 15, "CENTER"), ("b3", "61-90 يوم", 15, "CENTER"), ("b4", "91-180 يوم", 15, "CENTER"), ("b5", "+180 يوم", 15, "CENTER")]
            total_balance = sum(r["balance"] for r in self._rows_data)
            pdf_path = build_document(
                company_info=company_info, doc_title="أعمار ديون الموردين",
                doc_header_fields=[("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M"))],
                lines_data=lines_data, lines_columns=columns,
                totals_data=[("إجمالي الديون", total_balance, True)],
                signatures=["مدير المشتريات", "حسابات الموردين", "المدير المالي"],
                qr_data=f"AGING_SUP|TOTAL:{fmt_num(total_balance)}",
                orientation="landscape", letterhead=letterhead
            )
            if pdf_path: os.startfile(pdf_path)
        except Exception as e: messagebox.showerror("خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app)