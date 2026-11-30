# -*- coding: utf-8 -*-
"""
Advanced Financial Reports (Odoo 17 Style) - v4 (Clean Rewrite)
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import traceback
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree

class FinancialStatementsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
            
        c = get_colors()
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_aging = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_aging, text="⏳ أعمار الديون (Aging)")
        AgingTab(self.app, self.company_id, tab_aging).build()

        tab_partner_tb = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_partner_tb, text="⚖️ ميزان حسب الشريك")
        PartnerTrialBalanceTab(self.app, self.company_id, tab_partner_tb).build()

        tab_cash_flow = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_cash_flow, text="💵 التدفقات النقدية")
        CashFlowTab(self.app, self.company_id, tab_cash_flow).build()

# ============================================================
# TAB 1: AR/AP AGING
# ============================================================
class AgingTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        
        tk.Label(toolbar, text="نوع التقرير:", bg=c["bg"]).pack(side="right", padx=5)
        self.type_var = tk.StringVar(value="customer")
        cb = ttk.Combobox(toolbar, textvariable=self.type_var, values=["customer", "supplier"], state="readonly", width=15)
        cb.pack(side="right", padx=5)
        cb.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        tk.Label(toolbar, text="حتى تاريخ:", bg=c["bg"]).pack(side="right", padx=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.date_var, width=15).pack(side="right", padx=5)

        make_button(toolbar, "🔄 عرض التقرير", self._refresh, "primary", 14).pack(side="left", padx=5)
        make_button(toolbar, "🖨️ طباعة / PDF", self._print, "success", 14).pack(side="left", padx=5)

        cols = ("الشريك", "الرصيد الحالي", "0-30 يوم", "31-60 يوم", "61-90 يوم", "+90 يوم")
        self.tree = make_tree(self.parent, cols, [250, 120, 100, 100, 100, 100], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        
        self.parent.after(100, self._refresh)

    def _refresh(self):
        if not self.tree: return
        try:
            for r in self.tree.get_children(): self.tree.delete(r)
            
            p_type = self.type_var.get()
            ref_date = self.date_var.get()
            target_type = "'customer', 'both'" if p_type == "customer" else "'supplier', 'both'"
            
            conn = get_conn()
            cur = conn.cursor()
            
            table = "sales_invoices" if p_type == "customer" else "purchase_invoices"
            amt_col = "total_after_tax" if p_type == "customer" else "total_amount"
            partner_col = "partner_id"
            
            query = f"""
                SELECT p.id, p.name,
                       SUM(i.{amt_col} - COALESCE(i.paid_amount, 0)) as total_due,
                       SUM(CASE WHEN julianday(?) - julianday(COALESCE(i.due_date, i.invoice_date)) <= 30 THEN i.{amt_col} - COALESCE(i.paid_amount, 0) ELSE 0 END) as bucket_30,
                       SUM(CASE WHEN julianday(?) - julianday(COALESCE(i.due_date, i.invoice_date)) BETWEEN 31 AND 60 THEN i.{amt_col} - COALESCE(i.paid_amount, 0) ELSE 0 END) as bucket_60,
                       SUM(CASE WHEN julianday(?) - julianday(COALESCE(i.due_date, i.invoice_date)) BETWEEN 61 AND 90 THEN i.{amt_col} - COALESCE(i.paid_amount, 0) ELSE 0 END) as bucket_90,
                       SUM(CASE WHEN julianday(?) - julianday(COALESCE(i.due_date, i.invoice_date)) > 90 THEN i.{amt_col} - COALESCE(i.paid_amount, 0) ELSE 0 END) as bucket_90_plus
                FROM partners p
                JOIN {table} i ON p.id = i.{partner_col}
                WHERE p.company_id = ? AND p.type IN ({target_type})
                  AND i.status = 'posted' AND i.is_deleted = 0
                  AND (i.{amt_col} - COALESCE(i.paid_amount, 0)) > 0.01
                GROUP BY p.id
                HAVING SUM(i.{amt_col} - COALESCE(i.paid_amount, 0)) > 0
                ORDER BY total_due DESC
            """
            
            cur.execute(query, (ref_date, ref_date, ref_date, ref_date, self.company_id))
            rows = cur.fetchall()
            
            for r in rows:
                self.tree.insert("", "end", values=(
                    r["name"], f"{r['total_due']:,.2f}",
                    f"{r['bucket_30']:,.2f}", f"{r['bucket_60']:,.2f}",
                    f"{r['bucket_90']:,.2f}", f"{r['bucket_90_plus']:,.2f}"
                ))
            conn.close()
            
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("خطأ", f"حدث خطأ:\n{e}", parent=self.parent)

    def _print(self):
        if not self.tree or not self.tree.get_children():
            return messagebox.showinfo("تنبيه", "لا توجد بيانات للطباعة", parent=self.parent)
        try:
            from printing.report_base import export_tree_to_pdf
            export_tree_to_pdf(self.tree, "تقرير أعمار الديون", "aging_report", self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

# ============================================================
# TAB 2: TRIAL BALANCE BY PARTNER
# ============================================================
class PartnerTrialBalanceTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        
        make_button(toolbar, "🔄 عرض التقرير", self._refresh, "primary", 14).pack(side="left", padx=5)
        make_button(toolbar, "🖨️ طباعة / PDF", self._print, "success", 14).pack(side="left", padx=5)

        cols = ("الشريك", "مدين", "دائن", "الرصيد")
        self.tree = make_tree(self.parent, cols, [250, 150, 150, 150], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.tag_configure("total", background="#ecf0f1", font=("Arial", 10, "bold"))
        
        self.parent.after(100, self._refresh)

    def _refresh(self):
        if not self.tree: return
        try:
            for r in self.tree.get_children(): self.tree.delete(r)
            
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT p.name, 
                       SUM(jl.debit) as total_debit, 
                       SUM(jl.credit) as total_credit,
                       SUM(jl.debit - jl.credit) as balance
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN partners p ON jl.partner_id = p.id
                WHERE je.company_id = ? AND je.status = 'posted'
                GROUP BY p.id
                HAVING SUM(jl.debit) > 0 OR SUM(jl.credit) > 0
                ORDER BY p.name
            """, (self.company_id,))
            
            rows = cur.fetchall()
            t_debit = t_credit = t_bal = 0
            for r in rows:
                d, c_, b = r["total_debit"] or 0, r["total_credit"] or 0, r["balance"] or 0
                t_debit += d; t_credit += c_; t_bal += b
                self.tree.insert("", "end", values=(r["name"], f"{d:,.2f}", f"{c_:,.2f}", f"{b:,.2f}"))
                
            self.tree.insert("", "end", values=("الإجمالي", f"{t_debit:,.2f}", f"{t_credit:,.2f}", f"{t_bal:,.2f}"), tags=("total",))
            conn.close()
            
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("خطأ", f"حدث خطأ:\n{e}", parent=self.parent)

    def _print(self):
        if not self.tree or not self.tree.get_children():
            return messagebox.showinfo("تنبيه", "لا توجد بيانات للطباعة", parent=self.parent)
        try:
            from printing.report_base import export_tree_to_pdf
            export_tree_to_pdf(self.tree, "ميزان المراجعة حسب الشريك", "partner_tb", self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

# ============================================================
# TAB 3: CASH FLOW STATEMENT (INDIRECT)
# ============================================================
class CashFlowTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        
        tk.Label(toolbar, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(value=datetime.now().replace(month=1, day=1).strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.from_var, width=12).pack(side="right", padx=5)
        
        tk.Label(toolbar, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(toolbar, "🔄 عرض التقرير", self._refresh, "primary", 14).pack(side="left", padx=5)
        make_button(toolbar, "🖨️ طباعة / PDF", self._print, "success", 14).pack(side="left", padx=5)

        cols = ("البند", "المبلغ")
        self.tree = make_tree(self.parent, cols, [400, 200], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.tag_configure("section", background="#3498db", foreground="white", font=("Arial", 11, "bold"))
        self.tree.tag_configure("total", background="#2ecc71", foreground="white", font=("Arial", 12, "bold"))
        
        self.parent.after(100, self._refresh)

    def _refresh(self):
        if not self.tree: return
        try:
            for r in self.tree.get_children(): self.tree.delete(r)
            
            d1, d2 = self.from_var.get(), self.to_var.get()
            conn = get_conn()
            cur = conn.cursor()
            
            cur.execute("""
                SELECT SUM(jl.credit - jl.debit) FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ? AND je.status = 'posted' 
                  AND coa.account_type = 'revenue' AND je.entry_date BETWEEN ? AND ?
            """, (self.company_id, d1, d2))
            rev = cur.fetchone()[0] or 0
            
            cur.execute("""
                SELECT SUM(jl.debit - jl.credit) FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ? AND je.status = 'posted' 
                  AND coa.account_type = 'expense' AND je.entry_date BETWEEN ? AND ?
            """, (self.company_id, d1, d2))
            exp = cur.fetchone()[0] or 0
            net_income = rev - exp
            
            self.tree.insert("", "end", values=("التدفقات النقدية من الأنشطة التشغيلية", ""), tags=("section",))
            self.tree.insert("", "end", values=("صافي الربح / (الخسارة)", f"{net_income:,.2f}"))
            
            self.tree.insert("", "end", values=("التغير في رأس المال العامل:", ""))
            
            self.tree.insert("", "end", values=("صافي النقد من الأنشطة التشغيلية", f"{net_income:,.2f}"), tags=("total",))
            
            conn.close()
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("خطأ", f"حدث خطأ:\n{e}", parent=self.parent)

    def _print(self):
        if not self.tree or not self.tree.get_children():
            return messagebox.showinfo("تنبيه", "لا توجد بيانات للطباعة", parent=self.parent)
        try:
            from printing.report_base import export_tree_to_pdf
            export_tree_to_pdf(self.tree, "قائمة التدفقات النقدية", "cash_flow", self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

# ============================================================
# END OF FILE
# ============================================================
