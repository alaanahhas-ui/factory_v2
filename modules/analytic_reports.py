# -*- coding: utf-8 -*-
"""
Analytic Accounting Reports (Odoo 17 Style)
- P&L per Cost Center
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import traceback

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree

def build(parent, app, company_id):
    AnalyticReportsTab(app, company_id, parent).build()

class AnalyticReportsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._cc_map = {}

    def build(self):
        c = get_colors()
        
        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)
        
        tk.Label(toolbar, text="مركز التكلفة:", bg=c["bg"]).pack(side="right", padx=5)
        self.cc_var = tk.StringVar()
        self.cc_combo = ttk.Combobox(toolbar, textvariable=self.cc_var, state="readonly", width=30)
        self.cc_combo.pack(side="right", padx=5)
        
        tk.Label(toolbar, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(value=datetime.now().replace(month=1, day=1).strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.from_var, width=12).pack(side="right", padx=5)
        
        tk.Label(toolbar, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(toolbar, "🔄 عرض التقرير", self._refresh, "primary", 14).pack(side="left", padx=5)
        make_button(toolbar, "🖨️ طباعة / PDF", self._print, "success", 14).pack(side="left", padx=5)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        cols = ("القسم", "كود الحساب", "اسم الحساب", "مدين", "دائن", "الرصيد")
        widths = [120, 100, 250, 120, 120, 120]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")
        
        # Tags for styling
        self.tree.tag_configure("section", background="#3498db", foreground="white", font=("Arial", 11, "bold"))
        self.tree.tag_configure("total", background="#ecf0f1", font=("Arial", 10, "bold"))
        self.tree.tag_configure("grand_total", background="#2ecc71", foreground="white", font=("Arial", 12, "bold"))

        self._load_cost_centers()

    def _load_cost_centers(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id, code, name FROM analytic_accounts WHERE company_id=? AND is_deleted=0 ORDER BY code", (self.company_id,))
        self._cc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        conn.close()
        
        values = ["الكل (All)"] + list(self._cc_map.keys())
        self.cc_combo["values"] = values
        if values:
            self.cc_combo.current(0)

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        
        cc_name = self.cc_var.get()
        cc_id = self._cc_map.get(cc_name) if cc_name != "الكل (All)" else None
        d1 = self.from_var.get()
        d2 = self.to_var.get()

        conn = get_conn()
        cur = conn.cursor()
        
        try:
            # Query to get P&L (Revenue + Expense) grouped by Account
            query = """
                SELECT coa.id, coa.code, coa.name, coa.account_type,
                       SUM(jl.debit) as total_debit,
                       SUM(jl.credit) as total_credit,
                       SUM(jl.credit - jl.debit) as balance
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ? AND je.status = 'posted' 
                  AND je.entry_date BETWEEN ? AND ?
                  AND coa.account_type IN ('revenue', 'expense')
            """
            params = [self.company_id, d1, d2]
            
            if cc_id:
                query += " AND jl.analytic_account_id = ?"
                params.append(cc_id)
            else:
                query += " AND jl.analytic_account_id IS NOT NULL"

            query += " GROUP BY coa.id ORDER BY coa.account_type DESC, coa.code"
            
            cur.execute(query, params)
            rows = cur.fetchall()
            
            # Group by Revenue and Expense
            revenues = [r for r in rows if r["account_type"] == "revenue"]
            expenses = [r for r in rows if r["account_type"] == "expense"]
            
            total_rev = 0.0
            total_exp = 0.0
            
            # 1. Revenues Section
            if revenues:
                self.tree.insert("", "end", values=("الإيرادات", "", "", "", "", ""), tags=("section",))
                for r in revenues:
                    debit = r["total_debit"] or 0
                    credit = r["total_credit"] or 0
                    balance = r["balance"] or 0  # Credit is positive for revenue
                    total_rev += balance
                    self.tree.insert("", "end", values=(
                        "", r["code"], r["name"], 
                        f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"
                    ))
                self.tree.insert("", "end", values=("", "", "إجمالي الإيرادات", "", "", f"{total_rev:,.2f}"), tags=("total",))
            
            # 2. Expenses Section
            if expenses:
                self.tree.insert("", "end", values=("المصروفات", "", "", "", "", ""), tags=("section",))
                for r in expenses:
                    debit = r["total_debit"] or 0
                    credit = r["total_credit"] or 0
                    balance = (r["balance"] or 0) * -1 # Debit is positive for expense
                    total_exp += balance
                    self.tree.insert("", "end", values=(
                        "", r["code"], r["name"], 
                        f"{debit:,.2f}", f"{credit:,.2f}", f"{balance:,.2f}"
                    ))
                self.tree.insert("", "end", values=("", "", "إجمالي المصروفات", "", "", f"{total_exp:,.2f}"), tags=("total",))
                
            # 3. Net Profit
            net_profit = total_rev - total_exp
            profit_label = "صافي الربح" if net_profit >= 0 else "صافي الخسارة"
            self.tree.insert("", "end", values=("", "", profit_label, "", "", f"{net_profit:,.2f}"), tags=("grand_total",))

            if not rows:
                self.tree.insert("", "end", values=("لا توجد حركات مسجلة لهذا المركز في هذه الفترة.", "", "", "", "", ""))

        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("خطأ", f"حدث خطأ في التقرير:\n{e}", parent=self.parent)
        finally:
            conn.close()

    def _print(self):
        if not self.tree or not self.tree.get_children():
            return messagebox.showinfo("تنبيه", "لا توجد بيانات للطباعة", parent=self.parent)
        try:
            from printing.report_base import export_tree_to_pdf
            export_tree_to_pdf(self.tree, "قائمة الدخل التحليلية", "analytic_pnl", self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)
