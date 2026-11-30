# -*- coding: utf-8 -*-
"""
Factory v3 — Sales Reports Module (v3.0 - Dual Mode)
======================================================
- كشف حساب عميل (مستندات / قيود)
- إجمالي العملاء (مستندات / قيود)
- أعمار الديون (مستندات فقط)
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree
from printing.pdf_base import (
    build_document, get_company_info, get_letterhead, fmt_num, fmt_date
)
from printing.report_base import export_tree_to_excel


class SalesReportsModule:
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
        tk.Label(
            header, text="📈 تقارير المبيعات",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_statement = tk.Frame(notebook, bg=c["bg"])
        tab_totals = tk.Frame(notebook, bg=c["bg"])
        tab_aging = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_statement, text="📄 كشف حساب عميل")
        notebook.add(tab_totals, text="📊 إجمالي العملاء")
        notebook.add(tab_aging, text="⏳ أعمار الديون")

        CustomerStatementTab(self.app, self.company_id, tab_statement).build()
        CustomersTotalTab(self.app, self.company_id, tab_totals).build()
        CustomersAgingTab(self.app, self.company_id, tab_aging).build()


# ============================================================
# 1. كشف حساب عميل (مستندات / قيود)
# ============================================================
class CustomerStatementTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # شريط طريقة الحساب
        mode_frame = tk.Frame(self.parent, bg=c["bg"])
        mode_frame.pack(fill="x", padx=10, pady=(5, 0))

        tk.Label(
            mode_frame, text="طريقة الحساب:",
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 10, "bold")
        ).pack(side="right", padx=5)

        self.mode_var = tk.StringVar(value="docs")
        tk.Radiobutton(
            mode_frame, text="📄 مستندات (فواتير + سندات)",
            variable=self.mode_var, value="docs",
            bg=c["bg"], command=self._on_mode_change
        ).pack(side="right", padx=5)

        tk.Radiobutton(
            mode_frame, text="📒 قيود محاسبية (دقيق 100%)",
            variable=self.mode_var, value="journal",
            bg=c["bg"], command=self._on_mode_change
        ).pack(side="right", padx=5)

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=(datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="العميل:", bg=c["bg"]).pack(side="right", padx=5)
        self.customer_var = tk.StringVar(value="الكل")
        self.customer_cb = ttk.Combobox(
            filter_frame, textvariable=self.customer_var,
            values=[], state="readonly", width=25
        )
        self.customer_cb.pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("التاريخ", "اسم العميل", "النوع", "رقم المستند",
                "مدين", "دائن", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [100, 160, 120, 130, 110, 110, 120], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent,
            text="إجمالي المدين: 0.00 | إجمالي الدائن: 0.00 | الرصيد: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._load_customers()
        self._refresh()

    def _on_mode_change(self):
        """عند تغيير طريقة الحساب"""
        self._refresh()

    def _load_customers(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT name FROM partners
                WHERE company_id=? AND is_deleted=0
                  AND type IN ('customer', 'both')
                ORDER BY name
            """, (self.company_id,))
            customers = ["الكل"] + [r["name"] for r in cur.fetchall()]
            conn.close()
            self.customer_cb["values"] = customers
        except Exception:
            self.customer_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            if self.mode_var.get() == "journal":
                self._refresh_from_journal()
            else:
                self._refresh_from_documents()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _refresh_from_documents(self):
        """الطريقة الحالية: من المستندات"""
        conn = get_conn()
        cur = conn.cursor()

        customer_id = None
        if self.customer_var.get() != "الكل":
            cur.execute(
                "SELECT id FROM partners WHERE name=? AND company_id=?",
                (self.customer_var.get(), self.company_id)
            )
            row = cur.fetchone()
            if row:
                customer_id = row["id"]

        sql_inv = """
            SELECT si.invoice_no AS doc_no,
                   si.invoice_date AS doc_date,
                   'فاتورة مبيعات' AS doc_type,
                   si.total_after_tax AS debit,
                   0 AS credit,
                   COALESCE(p.name, '-') AS customer_name
            FROM sales_invoices si
            LEFT JOIN partners p ON si.partner_id = p.id
            WHERE si.company_id=? AND si.status='posted'
              AND si.invoice_date BETWEEN ? AND ?
        """
        params_inv = [self.company_id, self.from_var.get(), self.to_var.get()]
        if customer_id:
            sql_inv += " AND si.partner_id=?"
            params_inv.append(customer_id)

        sql_pay = """
            SELECT c.collection_no AS doc_no,
                   c.collection_date AS doc_date,
                   'تحصيل' AS doc_type,
                   0 AS debit,
                   c.amount AS credit,
                   COALESCE(p.name, '-') AS customer_name
            FROM collections c
            LEFT JOIN partners p ON c.partner_id = p.id
            WHERE c.company_id=? AND c.status='posted'
              AND c.collection_date BETWEEN ? AND ?
        """
        params_pay = [self.company_id, self.from_var.get(), self.to_var.get()]
        if customer_id:
            sql_pay += " AND c.partner_id=?"
            params_pay.append(customer_id)

        # [SALES_RETURNS_IN_STATEMENT] إضافة المرتجعات
        sql_ret = """
            SELECT sr.return_no AS doc_no,
                   sr.return_date AS doc_date,
                   'مرتجع مبيعات' AS doc_type,
                   0 AS debit,
                   sr.total_amount AS credit,
                   COALESCE(p.name, '-') AS customer_name
            FROM sales_returns sr
            LEFT JOIN partners p ON sr.partner_id = p.id
            WHERE sr.company_id=? AND sr.status='posted'
              AND sr.return_date BETWEEN ? AND ?
        """
        params_ret = [self.company_id, self.from_var.get(), self.to_var.get()]
        if customer_id:
            sql_ret += " AND sr.partner_id=?"
            params_ret.append(customer_id)

        combined_sql = f"""
            SELECT * FROM (
                {sql_inv}
                UNION ALL
                {sql_pay}
                UNION ALL
                {sql_ret}
            )
            ORDER BY doc_date, doc_no
        """
        cur.execute(combined_sql, params_inv + params_pay + params_ret)
        rows = cur.fetchall()
        conn.close()

        total_debit = 0
        total_credit = 0
        balance = 0

        for row in rows:
            debit = float(row["debit"] or 0)
            credit = float(row["credit"] or 0)
            balance += debit - credit
            total_debit += debit
            total_credit += credit

            self.tree.insert("", "end", values=(
                row["doc_date"], row["customer_name"], row["doc_type"],
                row["doc_no"], f"{debit:,.2f}",
                f"{credit:,.2f}", f"{balance:,.2f}"
            ))

            self._rows_data.append({
                "date": row["doc_date"],
                "customer": row["customer_name"],
                "type": row["doc_type"],
                "doc_no": row["doc_no"],
                "debit": debit,
                "credit": credit,
                "balance": balance,
            })

        self.summary_label.config(
            text=f"إجمالي المدين: {total_debit:,.2f} | "
                 f"إجمالي الدائن: {total_credit:,.2f} | "
                 f"الرصيد: {balance:,.2f}"
        )

    def _refresh_from_journal(self):
        """الطريقة الجديدة: من القيود المحاسبية"""
        conn = get_conn()
        cur = conn.cursor()

        # جلب حساب العملاء (AR - Accounts Receivable)
        # عادةً يكون في account_mapping تحت مفتاح "ar" أو "accounts_receivable"
        # أو نستخدم أي حساب من نوع asset
        customer_id = None
        if self.customer_var.get() != "الكل":
            cur.execute(
                "SELECT id FROM partners WHERE name=? AND company_id=?",
                (self.customer_var.get(), self.company_id)
            )
            row = cur.fetchone()
            if row:
                customer_id = row["id"]

        # جلب القيود من journal_entries + journal_lines
        # نبحث عن القيود التي تحتوي على partner_id (للعميل المحدد)
        # ونستخدم account_type = 'asset' (حساب العملاء)
        sql = """
            SELECT je.entry_no AS doc_no,
                   je.entry_date AS doc_date,
                   je.source_type AS doc_type,
                   jl.debit AS debit,
                   jl.credit AS credit,
                   COALESCE(p.name, '-') AS customer_name
            FROM journal_entries je
            JOIN journal_lines jl ON jl.entry_id = je.id
            JOIN chart_of_accounts coa ON jl.account_id = coa.id
            LEFT JOIN partners p ON jl.partner_id = p.id
            WHERE je.company_id = ?
              AND je.status = 'posted'
              AND coa.account_type = 'asset'
              AND je.entry_date BETWEEN ? AND ?
        """
        params = [self.company_id, self.from_var.get(), self.to_var.get()]

        if customer_id:
            sql += " AND jl.partner_id = ?"
            params.append(customer_id)

        sql += " ORDER BY je.entry_date, je.entry_no"

        cur.execute(sql, params)
        rows = cur.fetchall()
        conn.close()

        total_debit = 0
        total_credit = 0
        balance = 0

        for row in rows:
            debit = float(row["debit"] or 0)
            credit = float(row["credit"] or 0)
            balance += debit - credit
            total_debit += debit
            total_credit += credit

            # تحويل source_type إلى اسم مقروء
            src = row["doc_type"] or "manual"
            type_map = {
                "sales_invoice": "فاتورة مبيعات",
                "collection": "تحصيل",
                "journal_entry": "قيد يومية",
                "manual": "يدوي",
            }
            doc_type = type_map.get(src, src)

            self.tree.insert("", "end", values=(
                row["doc_date"], row["customer_name"], doc_type,
                row["doc_no"], f"{debit:,.2f}",
                f"{credit:,.2f}", f"{balance:,.2f}"
            ))

            self._rows_data.append({
                "date": row["doc_date"],
                "customer": row["customer_name"],
                "type": doc_type,
                "doc_no": row["doc_no"],
                "debit": debit,
                "credit": credit,
                "balance": balance,
            })

        self.summary_label.config(
            text=f"📒 (قيود) إجمالي المدين: {total_debit:,.2f} | "
                 f"إجمالي الدائن: {total_credit:,.2f} | "
                 f"الرصيد: {balance:,.2f}"
        )

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "sales_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"] or "-",
                    "customer": r["customer"] or "-",
                    "type": r["type"] or "-",
                    "doc_no": r["doc_no"] or "-",
                    "debit": fmt_num(r["debit"]) if r["debit"] else "-",
                    "credit": fmt_num(r["credit"]) if r["credit"] else "-",
                    "balance": fmt_num(r["balance"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("customer", "اسم العميل", 25, "RIGHT"),
                ("type", "النوع", 18, "CENTER"),
                ("doc_no", "رقم المستند", 20, "CENTER"),
                ("debit", "مدين", 15, "CENTER"),
                ("credit", "دائن", 15, "CENTER"),
                ("balance", "الرصيد", 18, "CENTER"),
            ]

            mode_label = "قيود محاسبية" if self.mode_var.get() == "journal" else "مستندات"
            customer_label = self.customer_var.get()
            header_fields = [
                ("العميل", customer_label),
                ("طريقة الحساب", mode_label),
                ("من تاريخ", self.from_var.get()),
                ("إلى تاريخ", self.to_var.get()),
                ("تاريخ الطباعة", datetime.now().strftime("%Y-%m-%d %H:%M")),
            ]

            total_debit = sum(r["debit"] for r in self._rows_data)
            total_credit = sum(r["credit"] for r in self._rows_data)
            balance = total_debit - total_credit

            totals_data = [
                ("إجمالي المدين", total_debit, False),
                ("إجمالي الدائن", total_credit, False),
                ("الرصيد النهائي", balance, True),
            ]

            signatures = [
                "مدير المبيعات",
                "حسابات العملاء",
                "المدير المالي",
            ]

            qr_data = (
                f"CUST:{customer_label}"
                f"|MODE:{mode_label}"
                f"|FROM:{self.from_var.get()}"
                f"|TO:{self.to_var.get()}"
                f"|BAL:{fmt_num(balance)}"
            )

            pdf_path = build_document(
                company_info=company_info,
                doc_title=f"كشف حساب عميل ({mode_label})",
                doc_header_fields=header_fields,
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app
            )

    def _export_excel(self):
        export_tree_to_excel(self.tree, "كشف حساب عميل", "customer_statement")
# ============================================================
# 2. إجمالي العملاء (مستندات / قيود)
# ============================================================
class CustomersTotalTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # شريط طريقة الحساب
        mode_frame = tk.Frame(self.parent, bg=c["bg"])
        mode_frame.pack(fill="x", padx=10, pady=(5, 0))

        tk.Label(
            mode_frame, text="طريقة الحساب:",
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 10, "bold")
        ).pack(side="right", padx=5)

        self.mode_var = tk.StringVar(value="docs")
        tk.Radiobutton(
            mode_frame, text="📄 مستندات (فواتير + سندات)",
            variable=self.mode_var, value="docs",
            bg=c["bg"], command=self._on_mode_change
        ).pack(side="right", padx=5)

        tk.Radiobutton(
            mode_frame, text="📒 قيود محاسبية (دقيق 100%)",
            variable=self.mode_var, value="journal",
            bg=c["bg"], command=self._on_mode_change
        ).pack(side="right", padx=5)

        # شريط الأدوات
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)
        make_button(toolbar, "📊 Excel", self._export_excel, "info").pack(side="left", padx=4)

        cols = ("#", "اسم العميل", "الهاتف", "إجمالي المبيعات", "إجمالي المرتجعات", 
                "إجمالي المحصل", "الرصيد المستحق")
        self.tree = make_tree(
            self.parent, cols, [40, 200, 100, 120, 120, 120, 120], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.total_label = tk.Label(
            self.parent, text="إجمالي المستحقات: 0.00",
            bg=c["bg"], fg=c["danger"], font=("Arial", 12, "bold")
        )
        self.total_label.pack(pady=5)

        self._refresh()

    def _on_mode_change(self):
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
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
        cur.execute("""
            SELECT p.id, p.name, p.phone,
                   COALESCE((SELECT SUM(si.total_after_tax) FROM sales_invoices si
                             WHERE si.partner_id = p.id AND si.company_id = p.company_id
                               AND si.status = 'posted'), 0) AS total_sales,
                   COALESCE((SELECT SUM(sr.total_amount) FROM sales_returns sr
                             WHERE sr.partner_id = p.id AND sr.company_id = p.company_id
                               AND sr.status = 'posted'), 0) AS total_returns,
                   COALESCE((SELECT SUM(c.amount) FROM collections c
                             WHERE c.partner_id = p.id AND c.company_id = p.company_id
                               AND c.status = 'posted'), 0) AS total_collected,
                   COALESCE((SELECT SUM(si.total_after_tax) FROM sales_invoices si
                             WHERE si.partner_id = p.id AND si.company_id = p.company_id
                               AND si.status = 'posted'), 0)
                   -
                   COALESCE((SELECT SUM(sr.total_amount) FROM sales_returns sr
                             WHERE sr.partner_id = p.id AND sr.company_id = p.company_id
                               AND sr.status = 'posted'), 0)
                   -
                   COALESCE((SELECT SUM(c.amount) FROM collections c
                             WHERE c.partner_id = p.id AND c.company_id = p.company_id
                               AND c.status = 'posted'), 0) AS balance
            FROM partners p
            WHERE p.company_id = ? AND p.is_deleted = 0 AND p.type IN ('customer', 'both')
            ORDER BY balance DESC
        """, (self.company_id,))

        total_balance = 0
        for idx, row in enumerate(cur.fetchall(), 1):
            balance = float(row["balance"] or 0)
            total_balance += balance
            self.tree.insert("", "end", values=(
                idx, row["name"], row["phone"] or "-",
                f"{float(row['total_sales'] or 0):,.2f}",
                f"{float(row['total_returns'] or 0):,.2f}",
                f"{float(row['total_collected'] or 0):,.2f}",
                f"{balance:,.2f}"
            ))
            self._rows_data.append({
                "name": row["name"], "phone": row["phone"] or "-",
                "sales": float(row["total_sales"] or 0),
                "returns": float(row["total_returns"] or 0),
                "collected": float(row["total_collected"] or 0),
                "balance": balance,
            })
        conn.close()

        self.total_label.config(
            text=f"📄 (مستندات) إجمالي المستحقات: {total_balance:,.2f}"
        )

    def _refresh_from_journal(self):
        conn = get_conn()
        cur = conn.cursor()
        sql = """
            SELECT p.id, p.name, p.phone,
                   COALESCE(SUM(jl.debit), 0) AS total_sales,
                   COALESCE(SUM(jl.credit), 0) AS total_collected,
                   COALESCE(SUM(jl.debit) - SUM(jl.credit), 0) AS balance
            FROM partners p
            LEFT JOIN journal_lines jl ON jl.partner_id = p.id
            LEFT JOIN journal_entries je ON jl.entry_id = je.id
            LEFT JOIN chart_of_accounts coa ON jl.account_id = coa.id
            WHERE p.company_id = ? AND p.is_deleted = 0 AND p.type IN ('customer', 'both')
              AND je.status = 'posted' AND coa.account_type = 'asset'
            GROUP BY p.id
            ORDER BY balance DESC
        """
        cur.execute(sql, (self.company_id,))

        total_balance = 0
        for idx, row in enumerate(cur.fetchall(), 1):
            balance = float(row["balance"] or 0)
            total_balance += balance
            # في طريقة القيود، لا يوجد عمود مرتجعات منفصل، نضعه 0.00
            self.tree.insert("", "end", values=(
                idx, row["name"], row["phone"] or "-",
                f"{float(row['total_sales'] or 0):,.2f}",
                f"{0.0:,.2f}", # إجمالي المرتجعات
                f"{float(row['total_collected'] or 0):,.2f}",
                f"{balance:,.2f}"
            ))
            self._rows_data.append({
                "name": row["name"], "phone": row["phone"] or "-",
                "sales": float(row["total_sales"] or 0),
                "returns": 0.0,
                "collected": float(row["total_collected"] or 0),
                "balance": balance,
            })
        conn.close()

        self.total_label.config(
            text=f"📒 (قيود) إجمالي المستحقات: {total_balance:,.2f}"
        )

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return
        try:
            from printing.pdf_base import build_document, get_company_info, get_letterhead, fmt_num
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "sales_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx, "name": r["name"], "phone": r["phone"],
                    "sales": fmt_num(r["sales"]), "returns": fmt_num(r.get("returns", 0)),
                    "collected": fmt_num(r["collected"]), "balance": fmt_num(r["balance"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"), ("name", "اسم العميل", 30, "RIGHT"),
                ("phone", "الهاتف", 15, "CENTER"), ("sales", "إجمالي المبيعات", 18, "CENTER"),
                ("returns", "إجمالي المرتجعات", 18, "CENTER"), ("collected", "إجمالي المحصل", 18, "CENTER"),
                ("balance", "الرصيد المستحق", 18, "CENTER"),
            ]

            total_balance = sum(r["balance"] for r in self._rows_data)
            totals_data = [("إجمالي المستحقات", total_balance, True)]

            signatures = ["مدير المبيعات", "حسابات العملاء", "المدير المالي"]
            mode_label = "قيود محاسبية" if self.mode_var.get() == "journal" else "مستندات"
            qr_data = f"TOTAL_CUSTOMERS|MODE:{mode_label}|BAL:{fmt_num(total_balance)}"

            pdf_path = build_document(
                company_info=company_info, doc_title=f"إجمالي العملاء ({mode_label})",
                doc_header_fields=[("طريقة الحساب", mode_label), ("تاريخ الطباعة", datetime.now().strftime("%Y-%m-%d %H:%M"))],
                lines_data=lines_data, lines_columns=columns, totals_data=totals_data,
                signatures=signatures, qr_data=qr_data, orientation="landscape", letterhead=letterhead,
            )
            if pdf_path:
                import os
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app)


    def _export_excel(self):
        export_tree_to_excel(self.tree, "إجمالي العملاء", "customers_total")



class CustomersAgingTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # ملاحظة: أعمار الديون تعتمد على المستندات فقط (لأنها تحتاج due_date)
        info_frame = tk.Frame(self.parent, bg=c["bg"])
        info_frame.pack(fill="x", padx=10, pady=(5, 0))
        tk.Label(
            info_frame,
            text="ℹ️ هذا التقرير يعتمد على المستندات (تاريخ استحقاق الفواتير)",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
        ).pack(side="right", padx=5)

        # شريط الأدوات
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)
        make_button(toolbar, "📊 Excel", self._export_excel, "info").pack(side="left", padx=4)

        cols = ("#", "اسم العميل", "الرصيد", "0-30 يوم", "31-60 يوم",
                "61-90 يوم", "91-180 يوم", "+180 يوم")
        self.tree = make_tree(
            self.parent, cols,
            [40, 200, 100, 90, 90, 90, 90, 100], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.total_label = tk.Label(
            self.parent, text="إجمالي الديون: 0.00",
            bg=c["bg"], fg=c["danger"], font=("Arial", 12, "bold")
        )
        self.total_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            today = datetime.now().date()
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT p.id, p.name,
                       si.invoice_date, si.due_date,
                       (si.total_after_tax - si.paid_amount) AS remaining
                FROM partners p
                JOIN sales_invoices si
                  ON si.partner_id = p.id
                WHERE p.company_id = ?
                  AND p.is_deleted = 0
                  AND p.type IN ('customer', 'both')
                  AND si.status = 'posted'
                  AND (si.total_after_tax - si.paid_amount) > 0.01
            """, (self.company_id,))

            buckets = {}
            for row in cur.fetchall():
                due_str = row["due_date"] or row["invoice_date"]
                try:
                    due = datetime.strptime(due_str, "%Y-%m-%d").date()
                except Exception:
                    due = today

                days_overdue = (today - due).days
                remaining = float(row["remaining"] or 0)

                sid = row["id"]
                if sid not in buckets:
                    buckets[sid] = {
                        "name": row["name"],
                        "balance": 0, "b1": 0, "b2": 0, "b3": 0, "b4": 0, "b5": 0
                    }

                buckets[sid]["balance"] += remaining

                if days_overdue <= 30:
                    buckets[sid]["b1"] += remaining
                elif days_overdue <= 60:
                    buckets[sid]["b2"] += remaining
                elif days_overdue <= 90:
                    buckets[sid]["b3"] += remaining
                elif days_overdue <= 180:
                    buckets[sid]["b4"] += remaining
                else:
                    buckets[sid]["b5"] += remaining

            conn.close()

            total_balance = 0
            for idx, (sid, b) in enumerate(
                sorted(buckets.items(), key=lambda x: -x[1]["balance"]), 1
            ):
                total_balance += b["balance"]
                self.tree.insert("", "end", values=(
                    idx, b["name"],
                    f"{b['balance']:,.2f}",
                    f"{b['b1']:,.2f}",
                    f"{b['b2']:,.2f}",
                    f"{b['b3']:,.2f}",
                    f"{b['b4']:,.2f}",
                    f"{b['b5']:,.2f}"
                ))
                self._rows_data.append({
                    "name": b["name"],
                    "balance": b["balance"],
                    "b1": b["b1"], "b2": b["b2"], "b3": b["b3"],
                    "b4": b["b4"], "b5": b["b5"],
                })

            self.total_label.config(text=f"إجمالي الديون: {total_balance:,.2f}")

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "sales_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "name": r["name"],
                    "balance": fmt_num(r["balance"]),
                    "b1": fmt_num(r["b1"]),
                    "b2": fmt_num(r["b2"]),
                    "b3": fmt_num(r["b3"]),
                    "b4": fmt_num(r["b4"]),
                    "b5": fmt_num(r["b5"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("name", "اسم العميل", 30, "RIGHT"),
                ("balance", "الرصيد", 15, "CENTER"),
                ("b1", "0-30 يوم", 15, "CENTER"),
                ("b2", "31-60 يوم", 15, "CENTER"),
                ("b3", "61-90 يوم", 15, "CENTER"),
                ("b4", "91-180 يوم", 15, "CENTER"),
                ("b5", "+180 يوم", 15, "CENTER"),
            ]

            total_balance = sum(r["balance"] for r in self._rows_data)
            totals_data = [
                ("إجمالي الديون", total_balance, True),
            ]

            signatures = [
                "مدير المبيعات",
                "حسابات العملاء",
                "المدير المالي",
            ]

            qr_data = f"AGING_CUST|TOTAL:{fmt_num(total_balance)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="أعمار ديون العملاء",
                doc_header_fields=[
                    ("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app
            )

    def _export_excel(self):
        export_tree_to_excel(self.tree, "أعمار ديون العملاء", "customers_aging")