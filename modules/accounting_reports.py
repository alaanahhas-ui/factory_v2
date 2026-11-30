# -*- coding: utf-8 -*-
"""
Factory v3 — Accounting Reports Module (v1.0)
===============================================
- ميزان المراجعة
- الميزانية العمومية
- قائمة الدخل
- دفتر الأستاذ العام
- تقرير ضريبة القيمة المضافة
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


class AccountingReportsModule:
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
            header, text="📊 تقارير المحاسبة",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_tb = tk.Frame(notebook, bg=c["bg"])
        tab_bs = tk.Frame(notebook, bg=c["bg"])
        tab_is = tk.Frame(notebook, bg=c["bg"])
        tab_gl = tk.Frame(notebook, bg=c["bg"])
        tab_vat = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_tb, text="⚖️ ميزان المراجعة")
        notebook.add(tab_bs, text="📋 الميزانية العمومية")
        notebook.add(tab_is, text="💰 قائمة الدخل")
        notebook.add(tab_gl, text="📒 دفتر الأستاذ")
        notebook.add(tab_vat, text="📊 ضريبة القيمة المضافة")

        # التابات الإضافية
        tab_expenses = tk.Frame(notebook, bg=c["bg"])
        tab_profits = tk.Frame(notebook, bg=c["bg"])
        tab_treasury = tk.Frame(notebook, bg=c["bg"])
        tab_checks = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_expenses, text="💸 المصاريف")
        notebook.add(tab_profits, text="💵 الأرباح")
        notebook.add(tab_treasury, text="💰 الخزينة المفصل")
        notebook.add(tab_checks, text="📝 الشيكات")

        TrialBalanceTab(self.app, self.company_id, tab_tb).build()
        BalanceSheetTab(self.app, self.company_id, tab_bs).build()
        IncomeStatementTab(self.app, self.company_id, tab_is).build()
        GeneralLedgerTab(self.app, self.company_id, tab_gl).build()
        VatReportTab(self.app, self.company_id, tab_vat).build()
        ExpensesReportTab(self.app, self.company_id, tab_expenses).build()
        ProfitReportTab(self.app, self.company_id, tab_profits).build()
        DetailedTreasuryTab(self.app, self.company_id, tab_treasury).build()
        ChecksReportTab(self.app, self.company_id, tab_checks).build()

        # التابات الإضافية (البنوك + كشف حساب بنك)
        tab_banks = tk.Frame(notebook, bg=c["bg"])
        tab_bank_stmt = tk.Frame(notebook, bg=c["bg"])
        notebook.add(tab_banks, text="🏦 البنوك")
        notebook.add(tab_bank_stmt, text="📋 كشف حساب بنك")
        BanksReportTab(self.app, self.company_id, tab_banks).build()
        BankStatementTab(self.app, self.company_id, tab_bank_stmt).build()


# ============================================================
# 1. ميزان المراجعة
# ============================================================
class TrialBalanceTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("الكود", "اسم الحساب", "نوع الحساب",
                "مدين", "دائن", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [100, 300, 120, 130, 130, 130], 25
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي المدين: 0.00 | إجمالي الدائن: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            # استعلام ميزان المراجعة (من القيود)
            cur.execute("""
                SELECT coa.code, coa.name, coa.account_type,
                       COALESCE(SUM(jl.debit), 0) AS total_debit,
                       COALESCE(SUM(jl.credit), 0) AS total_credit,
                       COALESCE(SUM(jl.debit) - SUM(jl.credit), 0) AS balance
                FROM chart_of_accounts coa
                LEFT JOIN journal_lines jl ON coa.id = jl.account_id
                LEFT JOIN journal_entries je ON jl.entry_id = je.id
                  AND je.status = 'posted'
                  AND je.entry_date BETWEEN ? AND ?
                WHERE coa.company_id = ?
                  AND coa.is_deleted = 0
                  AND coa.is_group = 0
                GROUP BY coa.id
                ORDER BY coa.code
            """, (self.from_var.get(), self.to_var.get(), self.company_id))

            rows = cur.fetchall()
            conn.close()

            total_debit = 0
            total_credit = 0
            account_type_labels = {
                "asset": "أصول", "liability": "التزامات",
                "equity": "حقوق ملكية", "revenue": "إيرادات",
                "expense": "مصروفات",
            }

            for row in rows:
                debit = float(row["total_debit"] or 0)
                credit = float(row["total_credit"] or 0)
                balance = float(row["balance"] or 0)

                # عرض الحسابات التي لها حركة (مدين أو دائن > 0)
                if debit == 0 and credit == 0:
                    continue

                total_debit += debit
                total_credit += credit

                self.tree.insert("", "end", values=(
                    row["code"], row["name"],
                    account_type_labels.get(row["account_type"], row["account_type"]),
                    f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"
                ))

                self._rows_data.append({
                    "code": row["code"],
                    "name": row["name"],
                    "type": account_type_labels.get(row["account_type"], row["account_type"]),
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                })

            self.summary_label.config(
                text=f"إجمالي المدين: {total_debit:,.2f} | "
                     f"إجمالي الدائن: {total_credit:,.2f} | "
                     f"الفرق: {total_debit - total_credit:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "code": r["code"],
                    "name": r["name"],
                    "type": r["type"],
                    "debit": fmt_num(r["debit"]),
                    "credit": fmt_num(r["credit"]),
                    "balance": fmt_num(r["balance"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("code", "الكود", 12, "CENTER"),
                ("name", "اسم الحساب", 30, "RIGHT"),
                ("type", "النوع", 12, "CENTER"),
                ("debit", "مدين", 15, "CENTER"),
                ("credit", "دائن", 15, "CENTER"),
                ("balance", "الرصيد", 15, "CENTER"),
            ]

            total_debit = sum(r["debit"] for r in self._rows_data)
            total_credit = sum(r["credit"] for r in self._rows_data)
            balance = total_debit - total_credit

            totals_data = [
                ("إجمالي المدين", total_debit, False),
                ("إجمالي الدائن", total_credit, False),
                ("الفرق (يجب أن يكون 0)", balance, True),
            ]

            signatures = [
                "المحاسب",
                "مراجع الحسابات",
                "المدير المالي",
            ]

            qr_data = f"TRIAL_BALANCE|FROM:{self.from_var.get()}|TO:{self.to_var.get()}|DIFF:{fmt_num(balance)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="ميزان المراجعة",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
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
        export_tree_to_excel(self.tree, "ميزان المراجعة", "trial_balance")
# ============================================================
# 2. الميزانية العمومية
# ============================================================
class BalanceSheetTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="حتى تاريخ:", bg=c["bg"]).pack(side="right", padx=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.date_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("القسم", "الكود", "اسم الحساب", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [150, 100, 300, 150], 25
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي الأصول: 0.00 | إجمالي الالتزامات: 0.00 | حقوق الملكية: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            # جلب الأصول
            cur.execute("""
                SELECT coa.code, coa.name,
                       COALESCE(SUM(jl.debit - jl.credit), 0) AS balance
                FROM chart_of_accounts coa
                LEFT JOIN journal_lines jl ON coa.id = jl.account_id
                LEFT JOIN journal_entries je ON jl.entry_id = je.id
                WHERE coa.company_id = ?
                  AND coa.account_type = 'asset'
                  AND coa.is_deleted = 0
                  AND coa.is_group = 0
                  AND (je.status = 'posted' OR je.id IS NULL)
                  AND (je.entry_date <= ? OR je.id IS NULL)
                GROUP BY coa.id
                HAVING balance != 0
                ORDER BY coa.code
            """, (self.company_id, self.date_var.get()))
            assets = cur.fetchall()

            # جلب الالتزامات
            cur.execute("""
                SELECT coa.code, coa.name,
                       COALESCE(SUM(jl.credit - jl.debit), 0) AS balance
                FROM chart_of_accounts coa
                LEFT JOIN journal_lines jl ON coa.id = jl.account_id
                LEFT JOIN journal_entries je ON jl.entry_id = je.id
                WHERE coa.company_id = ?
                  AND coa.account_type = 'liability'
                  AND coa.is_deleted = 0
                  AND coa.is_group = 0
                  AND (je.status = 'posted' OR je.id IS NULL)
                  AND (je.entry_date <= ? OR je.id IS NULL)
                GROUP BY coa.id
                HAVING balance != 0
                ORDER BY coa.code
            """, (self.company_id, self.date_var.get()))
            liabilities = cur.fetchall()

            # جلب حقوق الملكية
            cur.execute("""
                SELECT coa.code, coa.name,
                       COALESCE(SUM(jl.credit - jl.debit), 0) AS balance
                FROM chart_of_accounts coa
                LEFT JOIN journal_lines jl ON coa.id = jl.account_id
                LEFT JOIN journal_entries je ON jl.entry_id = je.id
                WHERE coa.company_id = ?
                  AND coa.account_type = 'equity'
                  AND coa.is_deleted = 0
                  AND coa.is_group = 0
                  AND (je.status = 'posted' OR je.id IS NULL)
                  AND (je.entry_date <= ? OR je.id IS NULL)
                GROUP BY coa.id
                HAVING balance != 0
                ORDER BY coa.code
            """, (self.company_id, self.date_var.get()))
            equity = cur.fetchall()

            conn.close()

            total_assets = 0
            total_liabilities = 0
            total_equity = 0

            # إضافة الأصول
            self.tree.insert("", "end", values=("📊 الأصول", "", "", ""), tags=("header",))
            for row in assets:
                balance = float(row["balance"] or 0)
                total_assets += balance
                self.tree.insert("", "end", values=(
                    "أصول", row["code"], row["name"], f"{balance:,.2f}"
                ))
                self._rows_data.append({
                    "section": "أصول",
                    "code": row["code"],
                    "name": row["name"],
                    "balance": balance,
                })

            # إضافة الالتزامات
            self.tree.insert("", "end", values=("📊 الالتزامات", "", "", ""), tags=("header",))
            for row in liabilities:
                balance = float(row["balance"] or 0)
                total_liabilities += balance
                self.tree.insert("", "end", values=(
                    "التزامات", row["code"], row["name"], f"{balance:,.2f}"
                ))
                self._rows_data.append({
                    "section": "التزامات",
                    "code": row["code"],
                    "name": row["name"],
                    "balance": balance,
                })

            # إضافة حقوق الملكية
            self.tree.insert("", "end", values=("📊 حقوق الملكية", "", "", ""), tags=("header",))
            for row in equity:
                balance = float(row["balance"] or 0)
                total_equity += balance
                self.tree.insert("", "end", values=(
                    "حقوق ملكية", row["code"], row["name"], f"{balance:,.2f}"
                ))
                self._rows_data.append({
                    "section": "حقوق ملكية",
                    "code": row["code"],
                    "name": row["name"],
                    "balance": balance,
                })

            self.summary_label.config(
                text=f"إجمالي الأصول: {total_assets:,.2f} | "
                     f"إجمالي الالتزامات: {total_liabilities:,.2f} | "
                     f"حقوق الملكية: {total_equity:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "section": r["section"],
                    "code": r["code"],
                    "name": r["name"],
                    "balance": fmt_num(r["balance"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("section", "القسم", 20, "RIGHT"),
                ("code", "الكود", 12, "CENTER"),
                ("name", "اسم الحساب", 35, "RIGHT"),
                ("balance", "الرصيد", 20, "CENTER"),
            ]

            total_assets = sum(r["balance"] for r in self._rows_data if r["section"] == "أصول")
            total_liabilities = sum(r["balance"] for r in self._rows_data if r["section"] == "التزامات")
            total_equity = sum(r["balance"] for r in self._rows_data if r["section"] == "حقوق ملكية")

            totals_data = [
                ("إجمالي الأصول", total_assets, False),
                ("إجمالي الالتزامات", total_liabilities, False),
                ("حقوق الملكية", total_equity, True),
            ]

            signatures = [
                "المحاسب",
                "مراجع الحسابات",
                "المدير المالي",
            ]

            qr_data = f"BALANCE_SHEET|DATE:{self.date_var.get()}|ASSETS:{fmt_num(total_assets)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="الميزانية العمومية",
                doc_header_fields=[
                    ("حتى تاريخ", self.date_var.get()),
                    ("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="portrait",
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
        export_tree_to_excel(self.tree, "الميزانية العمومية", "balance_sheet")


# ============================================================
# 3. قائمة الدخل
# ============================================================
class IncomeStatementTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("القسم", "الكود", "اسم الحساب", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [150, 100, 300, 150], 25
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي الإيرادات: 0.00 | إجمالي المصروفات: 0.00 | صافي الربح: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            # جلب الإيرادات
            cur.execute("""
                SELECT coa.code, coa.name,
                       COALESCE(SUM(jl.credit - jl.debit), 0) AS balance
                FROM chart_of_accounts coa
                LEFT JOIN journal_lines jl ON coa.id = jl.account_id
                LEFT JOIN journal_entries je ON jl.entry_id = je.id
                WHERE coa.company_id = ?
                  AND coa.account_type = 'revenue'
                  AND coa.is_deleted = 0
                  AND coa.is_group = 0
                  AND je.status = 'posted'
                  AND je.entry_date BETWEEN ? AND ?
                GROUP BY coa.id
                HAVING balance != 0
                ORDER BY coa.code
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            revenues = cur.fetchall()

            # جلب المصروفات
            cur.execute("""
                SELECT coa.code, coa.name,
                       COALESCE(SUM(jl.debit - jl.credit), 0) AS balance
                FROM chart_of_accounts coa
                LEFT JOIN journal_lines jl ON coa.id = jl.account_id
                LEFT JOIN journal_entries je ON jl.entry_id = je.id
                WHERE coa.company_id = ?
                  AND coa.account_type = 'expense'
                  AND coa.is_deleted = 0
                  AND coa.is_group = 0
                  AND je.status = 'posted'
                  AND je.entry_date BETWEEN ? AND ?
                GROUP BY coa.id
                HAVING balance != 0
                ORDER BY coa.code
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            expenses = cur.fetchall()

            conn.close()

            total_revenue = 0
            total_expense = 0

            # إضافة الإيرادات
            self.tree.insert("", "end", values=("📊 الإيرادات", "", "", ""), tags=("header",))
            for row in revenues:
                balance = float(row["balance"] or 0)
                total_revenue += balance
                self.tree.insert("", "end", values=(
                    "إيرادات", row["code"], row["name"], f"{balance:,.2f}"
                ))
                self._rows_data.append({
                    "section": "إيرادات",
                    "code": row["code"],
                    "name": row["name"],
                    "balance": balance,
                })

            # إضافة المصروفات
            self.tree.insert("", "end", values=("📊 المصروفات", "", "", ""), tags=("header",))
            for row in expenses:
                balance = float(row["balance"] or 0)
                total_expense += balance
                self.tree.insert("", "end", values=(
                    "مصروفات", row["code"], row["name"], f"{balance:,.2f}"
                ))
                self._rows_data.append({
                    "section": "مصروفات",
                    "code": row["code"],
                    "name": row["name"],
                    "balance": balance,
                })

            net_profit = total_revenue - total_expense

            self.summary_label.config(
                text=f"إجمالي الإيرادات: {total_revenue:,.2f} | "
                     f"إجمالي المصروفات: {total_expense:,.2f} | "
                     f"صافي الربح: {net_profit:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "section": r["section"],
                    "code": r["code"],
                    "name": r["name"],
                    "balance": fmt_num(r["balance"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("section", "القسم", 20, "RIGHT"),
                ("code", "الكود", 12, "CENTER"),
                ("name", "اسم الحساب", 35, "RIGHT"),
                ("balance", "الرصيد", 20, "CENTER"),
            ]

            total_revenue = sum(r["balance"] for r in self._rows_data if r["section"] == "إيرادات")
            total_expense = sum(r["balance"] for r in self._rows_data if r["section"] == "مصروفات")
            net_profit = total_revenue - total_expense

            totals_data = [
                ("إجمالي الإيرادات", total_revenue, False),
                ("إجمالي المصروفات", total_expense, False),
                ("صافي الربح", net_profit, True),
            ]

            signatures = [
                "المحاسب",
                "مراجع الحسابات",
                "المدير المالي",
            ]

            qr_data = f"INCOME_STATEMENT|PROFIT:{fmt_num(net_profit)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="قائمة الدخل",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                    ("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="portrait",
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
        export_tree_to_excel(self.tree, "قائمة الدخل", "income_statement")
# ============================================================
# 4. دفتر الأستاذ العام
# ============================================================
class GeneralLedgerTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="الحساب:", bg=c["bg"]).pack(side="right", padx=5)
        self.account_var = tk.StringVar(value="الكل")
        self.account_cb = ttk.Combobox(
            filter_frame, textvariable=self.account_var,
            values=[], state="readonly", width=35
        )
        self.account_cb.pack(side="right", padx=5)
        self.account_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("التاريخ", "رقم القيد", "البيان", "مدين", "دائن", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [100, 130, 300, 120, 120, 130], 25
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي المدين: 0.00 | إجمالي الدائن: 0.00 | الرصيد: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._load_accounts()
        self._refresh()

    def _load_accounts(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT code, name FROM chart_of_accounts
                WHERE company_id=? AND is_deleted=0 AND is_group=0
                ORDER BY code
            """, (self.company_id,))
            accounts = ["الكل"] + [f"{r['code']} - {r['name']}" for r in cur.fetchall()]
            conn.close()
            self.account_cb["values"] = accounts
        except Exception:
            self.account_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            account_id = None
            if self.account_var.get() != "الكل":
                code = self.account_var.get().split(" - ")[0]
                cur.execute(
                    "SELECT id FROM chart_of_accounts WHERE code=? AND company_id=?",
                    (code, self.company_id)
                )
                row = cur.fetchone()
                if row:
                    account_id = row["id"]

            sql = """
                SELECT je.entry_no, je.entry_date, jl.description,
                       jl.debit, jl.credit,
                       coa.code AS account_code, coa.name AS account_name
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ?
                  AND je.status = 'posted'
                  AND je.entry_date BETWEEN ? AND ?
            """
            params = [self.company_id, self.from_var.get(), self.to_var.get()]

            if account_id:
                sql += " AND jl.account_id = ?"
                params.append(account_id)

            sql += " ORDER BY je.entry_date, je.entry_no, jl.id"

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

                desc = row["description"] or f"{row['account_code']} - {row['account_name']}"

                self.tree.insert("", "end", values=(
                    row["entry_date"], row["entry_no"],
                    desc, f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"
                ))

                self._rows_data.append({
                    "date": row["entry_date"],
                    "entry_no": row["entry_no"],
                    "description": desc,
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                })

            self.summary_label.config(
                text=f"إجمالي المدين: {total_debit:,.2f} | "
                     f"إجمالي الدائن: {total_credit:,.2f} | "
                     f"الرصيد: {balance:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"],
                    "entry_no": r["entry_no"],
                    "description": r["description"][:60],
                    "debit": fmt_num(r["debit"]) if r["debit"] else "-",
                    "credit": fmt_num(r["credit"]) if r["credit"] else "-",
                    "balance": fmt_num(r["balance"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("entry_no", "رقم القيد", 18, "CENTER"),
                ("description", "البيان", 40, "RIGHT"),
                ("debit", "مدين", 15, "CENTER"),
                ("credit", "دائن", 15, "CENTER"),
                ("balance", "الرصيد", 15, "CENTER"),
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
                "المحاسب",
                "مراجع الحسابات",
                "المدير المالي",
            ]

            qr_data = f"GL|ACC:{self.account_var.get()}|FROM:{self.from_var.get()}|TO:{self.to_var.get()}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="دفتر الأستاذ العام",
                doc_header_fields=[
                    ("الحساب", self.account_var.get()),
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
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
        export_tree_to_excel(self.tree, "دفتر الأستاذ العام", "general_ledger")
# ============================================================
# 5. تقرير ضريبة القيمة المضافة (VAT)
# ============================================================
class VatReportTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("النوع", "الوصف", "الأساس", "الضريبة", "الإجمالي")
        self.tree = make_tree(
            self.parent, cols, [150, 300, 150, 150, 150], 25
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="ضريبة المخرجات: 0.00 | ضريبة المدخلات: 0.00 | الصافي: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            # 1. ضريبة المخرجات (من فواتير المبيعات)
            cur.execute("""
                SELECT 'ضريبة مخرجات' AS vat_type,
                       COALESCE(SUM(si.total_before_tax), 0) AS base_amount,
                       COALESCE(SUM(si.vat_amount), 0) AS vat_amount,
                       COALESCE(SUM(si.total_after_tax), 0) AS total_amount
                FROM sales_invoices si
                WHERE si.company_id = ?
                  AND si.status = 'posted'
                  AND si.invoice_date BETWEEN ? AND ?
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            output_vat = cur.fetchone()

            # 2. ضريبة المدخلات (من فواتير المشتريات)
            cur.execute("""
                SELECT 'ضريبة مدخلات' AS vat_type,
                       COALESCE(SUM(pi.untaxed_amount), 0) AS base_amount,
                       COALESCE(SUM(pi.vat_amount), 0) AS vat_amount,
                       COALESCE(SUM(pi.total_amount), 0) AS total_amount
                FROM purchase_invoices pi
                WHERE pi.company_id = ?
                  AND pi.status = 'posted'
                  AND pi.invoice_date BETWEEN ? AND ?
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            input_vat = cur.fetchone()

            conn.close()

            output_base = float(output_vat["base_amount"] or 0)
            output_vat_amount = float(output_vat["vat_amount"] or 0)
            output_total = float(output_vat["total_amount"] or 0)

            input_base = float(input_vat["base_amount"] or 0)
            input_vat_amount = float(input_vat["vat_amount"] or 0)
            input_total = float(input_vat["total_amount"] or 0)

            # إضافة ضريبة المخرجات
            self.tree.insert("", "end", values=(
                "📤 ضريبة مخرجات", "من فواتير المبيعات",
                f"{output_base:,.2f}", f"{output_vat_amount:,.2f}", f"{output_total:,.2f}"
            ))
            self._rows_data.append({
                "type": "ضريبة مخرجات",
                "desc": "من فواتير المبيعات",
                "base": output_base,
                "vat": output_vat_amount,
                "total": output_total,
            })

            # إضافة ضريبة المدخلات
            self.tree.insert("", "end", values=(
                "📥 ضريبة مدخلات", "من فواتير المشتريات",
                f"{input_base:,.2f}", f"{input_vat_amount:,.2f}", f"{input_total:,.2f}"
            ))
            self._rows_data.append({
                "type": "ضريبة مدخلات",
                "desc": "من فواتير المشتريات",
                "base": input_base,
                "vat": input_vat_amount,
                "total": input_total,
            })

            # الصافي
            net_vat = output_vat_amount - input_vat_amount
            self.summary_label.config(
                text=f"ضريبة المخرجات: {output_vat_amount:,.2f} | "
                     f"ضريبة المدخلات: {input_vat_amount:,.2f} | "
                     f"الصافي: {net_vat:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "type": r["type"],
                    "desc": r["desc"],
                    "base": fmt_num(r["base"]),
                    "vat": fmt_num(r["vat"]),
                    "total": fmt_num(r["total"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("type", "النوع", 20, "RIGHT"),
                ("desc", "الوصف", 30, "RIGHT"),
                ("base", "الأساس", 18, "CENTER"),
                ("vat", "الضريبة", 18, "CENTER"),
                ("total", "الإجمالي", 18, "CENTER"),
            ]

            output_vat = sum(r["vat"] for r in self._rows_data if r["type"] == "ضريبة مخرجات")
            input_vat = sum(r["vat"] for r in self._rows_data if r["type"] == "ضريبة مدخلات")
            net_vat = output_vat - input_vat

            totals_data = [
                ("ضريبة المخرجات", output_vat, False),
                ("ضريبة المدخلات", input_vat, False),
                ("صافي الضريبة المستحقة", net_vat, True),
            ]

            signatures = [
                "المحاسب",
                "مراجع الحسابات",
                "المدير المالي",
            ]

            qr_data = f"VAT_REPORT|FROM:{self.from_var.get()}|TO:{self.to_var.get()}|NET:{fmt_num(net_vat)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير ضريبة القيمة المضافة",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                    ("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="portrait",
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
        export_tree_to_excel(self.tree, "تقرير ضريبة القيمة المضافة", "vat_report")
# ============================================================
# 6. تقرير المصاريف
# ============================================================
class ExpensesReportTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)
        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)
        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)
        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)
        cols = ("التاريخ", "رقم القيد", "البيان", "الحساب", "المبلغ")
        self.tree = make_tree(self.parent, cols, [100, 120, 250, 200, 120], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)
        self.summary_label = tk.Label(
            self.parent, text="إجمالي المصروفات: 0.00",
            bg=c["bg"], fg=c["danger"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT je.entry_date, je.entry_no, jl.description,
                       coa.name AS account_name, jl.debit
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ?
                  AND je.status = 'posted'
                  AND coa.account_type = 'expense'
                  AND je.entry_date BETWEEN ? AND ?
                ORDER BY je.entry_date, je.entry_no
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            rows = cur.fetchall()
            conn.close()
            total = 0
            for row in rows:
                amount = float(row["debit"] or 0)
                total += amount
                self.tree.insert("", "end", values=(
                    row["entry_date"], row["entry_no"],
                    row["description"] or "-", row["account_name"],
                    f"{amount:,.2f}"
                ))
                self._rows_data.append({
                    "date": row["entry_date"],
                    "entry_no": row["entry_no"],
                    "description": row["description"] or "-",
                    "account_name": row["account_name"],
                    "amount": amount,
                })
            self.summary_label.config(text=f"إجمالي المصروفات: {total:,.2f}")
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()
            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"],
                    "entry_no": r["entry_no"],
                    "description": r["description"][:60],
                    "account_name": r["account_name"],
                    "amount": fmt_num(r["amount"]),
                })
            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("entry_no", "رقم القيد", 18, "CENTER"),
                ("description", "البيان", 35, "RIGHT"),
                ("account_name", "الحساب", 30, "RIGHT"),
                ("amount", "المبلغ", 15, "CENTER"),
            ]
            total = sum(r["amount"] for r in self._rows_data)
            totals_data = [("إجمالي المصروفات", total, True)]
            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير المصاريف",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["المحاسب", "مراجع الحسابات", "المدير المالي"],
                qr_data=f"EXPENSES|TOTAL:{fmt_num(total)}",
                orientation="portrait",
                letterhead=letterhead,
            )
            if pdf_path:
                import os
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "تقرير المصاريف", "expenses_report")


# ============================================================
# 7. تقرير الأرباح
# ============================================================
class ProfitReportTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)
        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)
        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)
        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)
        cols = ("التاريخ", "رقم القيد", "البيان", "الحساب", "المبلغ")
        self.tree = make_tree(self.parent, cols, [100, 120, 250, 200, 120], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)
        self.summary_label = tk.Label(
            self.parent, text="إجمالي الأرباح: 0.00",
            bg=c["bg"], fg=c["success"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT je.entry_date, je.entry_no, jl.description,
                       coa.name AS account_name, jl.credit
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ?
                  AND je.status = 'posted'
                  AND coa.account_type = 'revenue'
                  AND je.entry_date BETWEEN ? AND ?
                ORDER BY je.entry_date, je.entry_no
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            rows = cur.fetchall()
            conn.close()
            total = 0
            for row in rows:
                amount = float(row["credit"] or 0)
                total += amount
                self.tree.insert("", "end", values=(
                    row["entry_date"], row["entry_no"],
                    row["description"] or "-", row["account_name"],
                    f"{amount:,.2f}"
                ))
                self._rows_data.append({
                    "date": row["entry_date"],
                    "entry_no": row["entry_no"],
                    "description": row["description"] or "-",
                    "account_name": row["account_name"],
                    "amount": amount,
                })
            self.summary_label.config(text=f"إجمالي الأرباح: {total:,.2f}")
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()
            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"],
                    "entry_no": r["entry_no"],
                    "description": r["description"][:60],
                    "account_name": r["account_name"],
                    "amount": fmt_num(r["amount"]),
                })
            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("entry_no", "رقم القيد", 18, "CENTER"),
                ("description", "البيان", 35, "RIGHT"),
                ("account_name", "الحساب", 30, "RIGHT"),
                ("amount", "المبلغ", 15, "CENTER"),
            ]
            total = sum(r["amount"] for r in self._rows_data)
            totals_data = [("إجمالي الأرباح", total, True)]
            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير الأرباح",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["المحاسب", "مراجع الحسابات", "المدير المالي"],
                qr_data=f"PROFITS|TOTAL:{fmt_num(total)}",
                orientation="portrait",
                letterhead=letterhead,
            )
            if pdf_path:
                import os
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "تقرير الأرباح", "profits_report")

# ============================================================
# 8. الخزينة المفصل
# ============================================================
class DetailedTreasuryTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)
        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)
        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)
        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)
        cols = ("التاريخ", "رقم القيد", "البيان", "مدين", "دائن", "الرصيد")
        self.tree = make_tree(self.parent, cols, [100, 120, 300, 120, 120, 130], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)
        self.summary_label = tk.Label(
            self.parent, text="إجمالي المدين: 0.00 | إجمالي الدائن: 0.00 | الرصيد: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT je.entry_date, je.entry_no, jl.description,
                       jl.debit, jl.credit, coa.name AS account_name
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ?
                  AND je.status = 'posted'
                  AND je.entry_date BETWEEN ? AND ?
                  AND (coa.name LIKE '%خزينة%' OR coa.name LIKE '%بنك%' OR coa.name LIKE '%نقدية%')
                ORDER BY je.entry_date, je.entry_no
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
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
                    row["entry_date"], row["entry_no"],
                    row["description"] or row["account_name"],
                    f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"
                ))
                self._rows_data.append({
                    "date": row["entry_date"],
                    "entry_no": row["entry_no"],
                    "description": row["description"] or row["account_name"],
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                })
            self.summary_label.config(
                text=f"إجمالي المدين: {total_debit:,.2f} | "
                     f"إجمالي الدائن: {total_credit:,.2f} | "
                     f"الرصيد: {balance:,.2f}"
            )
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()
            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"],
                    "entry_no": r["entry_no"],
                    "description": r["description"][:60],
                    "debit": fmt_num(r["debit"]) if r["debit"] else "-",
                    "credit": fmt_num(r["credit"]) if r["credit"] else "-",
                    "balance": fmt_num(r["balance"]),
                })
            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("entry_no", "رقم القيد", 18, "CENTER"),
                ("description", "البيان", 35, "RIGHT"),
                ("debit", "مدين", 15, "CENTER"),
                ("credit", "دائن", 15, "CENTER"),
                ("balance", "الرصيد", 15, "CENTER"),
            ]
            total_debit = sum(r["debit"] for r in self._rows_data)
            total_credit = sum(r["credit"] for r in self._rows_data)
            balance = total_debit - total_credit
            totals_data = [
                ("إجمالي المدين", total_debit, False),
                ("إجمالي الدائن", total_credit, False),
                ("الرصيد النهائي", balance, True),
            ]
            pdf_path = build_document(
                company_info=company_info,
                doc_title="الخزينة المفصل",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["المحاسب", "أمين الصندوق", "المدير المالي"],
                qr_data=f"TREASURY|BAL:{fmt_num(balance)}",
                orientation="landscape",
                letterhead=letterhead,
            )
            if pdf_path:
                import os
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "الخزينة المفصل", "treasury")


# ============================================================
# 9. تقرير الشيكات
# ============================================================
class ChecksReportTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)
        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)
        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)
        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)
        cols = ("رقم الشيك", "التاريخ", "البنك", "المبلغ", "الحالة", "المصدر")
        self.tree = make_tree(self.parent, cols, [120, 100, 200, 130, 120, 150], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)
        self.summary_label = tk.Label(
            self.parent, text="عدد الشيكات: 0 | إجمالي المبالغ: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT check_no, bank_name, due_date, amount,
                       status, source_type
                FROM checks
                WHERE company_id = ?
                  AND due_date BETWEEN ? AND ?
                ORDER BY due_date DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            rows = cur.fetchall()
            conn.close()
            total = 0
            status_labels = {
                "under_collection": "تحت التحصيل",
                "collected": "محصل",
                "returned": "مرتجع",
                "cancelled": "ملغى",
            }
            source_labels = {"collection": "تحصيل", "payment": "سداد"}
            for row in rows:
                amount = float(row["amount"] or 0)
                total += amount
                self.tree.insert("", "end", values=(
                    row["check_no"], row["due_date"],
                    row["bank_name"] or "-",
                    f"{amount:,.2f}",
                    status_labels.get(row["status"], row["status"]),
                    source_labels.get(row["source_type"], row["source_type"])
                ))
                self._rows_data.append({
                    "check_no": row["check_no"],
                    "check_date": row["due_date"],
                    "check_bank": row["bank_name"] or "-",
                    "amount": amount,
                    "status": status_labels.get(row["status"], row["status"]),
                    "source": source_labels.get(row["source_type"], row["source_type"]),
                })
            self.summary_label.config(
                text=f"عدد الشيكات: {len(self._rows_data)} | إجمالي المبالغ: {total:,.2f}"
            )
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()
            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "check_no": r["check_no"],
                    "check_date": r["check_date"],
                    "check_bank": r["check_bank"],
                    "amount": fmt_num(r["amount"]),
                    "status": r["status"],
                    "source": r["source"],
                })
            columns = [
                ("#", "#", 6, "CENTER"),
                ("check_no", "رقم الشيك", 18, "CENTER"),
                ("check_date", "التاريخ", 15, "CENTER"),
                ("check_bank", "البنك", 25, "RIGHT"),
                ("amount", "المبلغ", 18, "CENTER"),
                ("status", "الحالة", 15, "CENTER"),
                ("source", "المصدر", 15, "CENTER"),
            ]
            total = sum(r["amount"] for r in self._rows_data)
            totals_data = [
                ("عدد الشيكات", len(self._rows_data), False),
                ("إجمالي المبالغ", total, True),
            ]
            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير الشيكات",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["المحاسب", "أمين الصندوق", "المدير المالي"],
                qr_data=f"CHECKS|TOTAL:{fmt_num(total)}",
                orientation="landscape",
                letterhead=letterhead,
            )
            if pdf_path:
                import os
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "تقرير الشيكات", "checks_report")

# ============================================================
# 10. تقرير البنوك
# ============================================================
class BanksReportTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)
        make_button(toolbar, "📊 Excel", self._export_excel, "info").pack(side="left", padx=4)

        cols = ("#", "اسم البنك", "رقم الحساب", "IBAN", "الرصيد الحالي")
        self.tree = make_tree(self.parent, cols, [40, 250, 150, 200, 150], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي الأرصدة: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT id, name, account_number, iban, currency, opening_balance
                FROM banks
                WHERE company_id=? AND is_deleted=0
                ORDER BY name
            """, (self.company_id,))
            rows = cur.fetchall()
            total = 0
            for idx, row in enumerate(rows, 1):
                cur.execute("""
                    SELECT COALESCE(SUM(jl.debit - jl.credit), 0) AS balance
                    FROM journal_lines jl
                    JOIN journal_entries je ON jl.entry_id = je.id
                    JOIN chart_of_accounts coa ON jl.account_id = coa.id
                    WHERE je.company_id = ?
                      AND je.status = 'posted'
                      AND coa.name LIKE ?
                """, (self.company_id, f"%{row['name']}%"))
                acc = cur.fetchone()
                balance = float(row["opening_balance"] or 0) + float(acc["balance"] or 0)
                total += balance
                self.tree.insert("", "end", values=(
                    idx, row["name"],
                    row["account_number"] or "-",
                    row["iban"] or "-",
                    f"{balance:,.2f} {row['currency'] or 'EGP'}"
                ))
                self._rows_data.append({
                    "name": row["name"],
                    "account_number": row["account_number"] or "-",
                    "iban": row["iban"] or "-",
                    "balance": balance,
                    "currency": row["currency"] or "EGP",
                })
            conn.close()
            self.summary_label.config(text=f"إجمالي الأرصدة: {total:,.2f}")
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()
            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "name": r["name"],
                    "account_number": r["account_number"],
                    "iban": r["iban"],
                    "balance": fmt_num(r["balance"]),
                    "currency": r["currency"],
                })
            columns = [
                ("#", "#", 6, "CENTER"),
                ("name", "اسم البنك", 30, "RIGHT"),
                ("account_number", "رقم الحساب", 20, "CENTER"),
                ("iban", "IBAN", 30, "CENTER"),
                ("balance", "الرصيد", 18, "CENTER"),
                ("currency", "العملة", 10, "CENTER"),
            ]
            total = sum(r["balance"] for r in self._rows_data)
            totals_data = [("إجمالي الأرصدة", total, True)]
            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير البنوك",
                doc_header_fields=[
                    ("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["المحاسب", "أمين الصندوق", "المدير المالي"],
                qr_data=f"BANKS|TOTAL:{fmt_num(total)}",
                orientation="portrait",
                letterhead=letterhead,
            )
            if pdf_path:
                import os
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "تقرير البنوك", "banks_report")


# ============================================================
# 11. كشف حساب بنك
# ============================================================
class BankStatementTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)
        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)
        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)
        tk.Label(filter_frame, text="البنك:", bg=c["bg"]).pack(side="right", padx=5)
        self.bank_var = tk.StringVar(value="الكل")
        self.bank_cb = ttk.Combobox(
            filter_frame, textvariable=self.bank_var,
            values=[], state="readonly", width=25
        )
        self.bank_cb.pack(side="right", padx=5)
        self.bank_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh())
        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)
        cols = ("التاريخ", "رقم القيد", "البيان", "مدين", "دائن", "الرصيد")
        self.tree = make_tree(self.parent, cols, [100, 120, 300, 120, 120, 130], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)
        self.summary_label = tk.Label(
            self.parent, text="إجمالي المدين: 0.00 | إجمالي الدائن: 0.00 | الرصيد: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)
        self._load_banks()
        self._refresh()

    def _load_banks(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT name FROM banks
                WHERE company_id=? AND is_deleted=0
                ORDER BY name
            """, (self.company_id,))
            banks = ["الكل"] + [r["name"] for r in cur.fetchall()]
            conn.close()
            self.bank_cb["values"] = banks
        except Exception:
            self.bank_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []
        try:
            conn = get_conn()
            cur = conn.cursor()
            bank_name = None
            if self.bank_var.get() != "الكل":
                bank_name = self.bank_var.get()
            sql = """
                SELECT je.entry_date, je.entry_no, jl.description,
                       jl.debit, jl.credit, coa.name AS account_name
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ?
                  AND je.status = 'posted'
                  AND je.entry_date BETWEEN ? AND ?
            """
            params = [self.company_id, self.from_var.get(), self.to_var.get()]
            if bank_name:
                sql += " AND coa.name LIKE ?"
                params.append(f"%{bank_name}%")
            else:
                sql += " AND (coa.name LIKE '%بنك%' OR coa.name LIKE '%خزينة%' OR coa.name LIKE '%نقدية%')"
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
                self.tree.insert("", "end", values=(
                    row["entry_date"], row["entry_no"],
                    row["description"] or row["account_name"],
                    f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"
                ))
                self._rows_data.append({
                    "date": row["entry_date"],
                    "entry_no": row["entry_no"],
                    "description": row["description"] or row["account_name"],
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                })
            self.summary_label.config(
                text=f"إجمالي المدين: {total_debit:,.2f} | "
                     f"إجمالي الدائن: {total_credit:,.2f} | "
                     f"الرصيد: {balance:,.2f}"
            )
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "accounting_report", conn)
            conn.close()
            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"],
                    "entry_no": r["entry_no"],
                    "description": r["description"][:60],
                    "debit": fmt_num(r["debit"]) if r["debit"] else "-",
                    "credit": fmt_num(r["credit"]) if r["credit"] else "-",
                    "balance": fmt_num(r["balance"]),
                })
            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("entry_no", "رقم القيد", 18, "CENTER"),
                ("description", "البيان", 35, "RIGHT"),
                ("debit", "مدين", 15, "CENTER"),
                ("credit", "دائن", 15, "CENTER"),
                ("balance", "الرصيد", 15, "CENTER"),
            ]
            total_debit = sum(r["debit"] for r in self._rows_data)
            total_credit = sum(r["credit"] for r in self._rows_data)
            balance = total_debit - total_credit
            totals_data = [
                ("إجمالي المدين", total_debit, False),
                ("إجمالي الدائن", total_credit, False),
                ("الرصيد النهائي", balance, True),
            ]
            pdf_path = build_document(
                company_info=company_info,
                doc_title=f"كشف حساب بنك: {self.bank_var.get()}",
                doc_header_fields=[
                    ("البنك", self.bank_var.get()),
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["المحاسب", "أمين الصندوق", "المدير المالي"],
                qr_data=f"BANK_STMT|BAL:{fmt_num(balance)}",
                orientation="landscape",
                letterhead=letterhead,
            )
            if pdf_path:
                import os
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "كشف حساب بنك", "bank_statement")
