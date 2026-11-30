# -*- coding: utf-8 -*-
"""
Factory v3 — Accounting Module (v3.1)
======================================
- شجرة حسابات، قيود يومية، ميزان مراجعة (كامل بدون أي اختصار).
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.ui_helpers import get_colors, make_button, make_tree, enable_tab_drag_drop
from core.db import get_conn
from core.accounting_engine import get_trial_balance

class AccountingModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self):
        self.app.clear_content()
        c = get_colors()
        parent = self.app.content

        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="📊 الحسابات والتقارير", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        self.tab_chart = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_chart, text="📒 دليل الحسابات")
        self._build_chart_tab()

        self.tab_journal = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_journal, text="📝 القيود اليومية")
        self._build_journal_tab()

        self.tab_trial = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_trial, text="⚖️ ميزان المراجعة")
        self._build_trial_tab()

        enable_tab_drag_drop(self.notebook)

    # 1. دليل الحسابات
    def _build_chart_tab(self):
        c = get_colors()
        parent = self.tab_chart
        tb = tk.Frame(parent, bg=c["bg"]); tb.pack(fill="x", pady=5)
        make_button(tb, "🔄 تحديث", self._refresh_chart, "primary").pack(side="left", padx=5)
        
        tf = tk.Frame(parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("ID", "الكود", "الاسم", "النوع", "الطبيعة")
        self.chart_tree = make_tree(tf, cols, [50, 100, 250, 100, 100], 20)
        self.chart_tree.pack(fill="both", expand=True, side="right")
        self._refresh_chart()

    def _refresh_chart(self):
        for r in self.chart_tree.get_children(): self.chart_tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM chart_of_accounts WHERE company_id=? AND is_deleted=0 ORDER BY code", (self.company_id,))
        for row in cur.fetchall():
            self.chart_tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"], row["account_type"], row["account_nature"]))
        conn.close()

    # 2. القيود اليومية
    def _build_journal_tab(self):
        c = get_colors()
        parent = self.tab_journal
        tb = tk.Frame(parent, bg=c["bg"]); tb.pack(fill="x", pady=5)
        make_button(tb, "🔄 تحديث", self._refresh_journal, "primary").pack(side="left", padx=5)
        
        pane = tk.PanedWindow(parent, orient="vertical", bg=c["bg"])
        pane.pack(fill="both", expand=True, padx=10, pady=5)

        top_frame = tk.Frame(pane, bg=c["bg"])
        cols = ("ID", "رقم القيد", "التاريخ", "البيان", "المصدر")
        self.journal_tree = make_tree(top_frame, cols, [50, 150, 100, 300, 100], 10)
        self.journal_tree.pack(fill="both", expand=True, side="right")
        self.journal_tree.bind("<<TreeviewSelect>>", self._on_journal_select)
        pane.add(top_frame, height=300)

        bottom_frame = tk.Frame(pane, bg=c["bg"])
        cols_detail = ("ID", "الحساب", "مدين", "دائن", "البيان")
        self.journal_lines_tree = make_tree(bottom_frame, cols_detail, [50, 200, 100, 100, 200], 10)
        self.journal_lines_tree.pack(fill="both", expand=True, side="right")
        pane.add(bottom_frame, height=200)
        self._refresh_journal()

    def _refresh_journal(self):
        for r in self.journal_tree.get_children(): self.journal_tree.delete(r)
        for r in self.journal_lines_tree.get_children(): self.journal_lines_tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM journal_entries WHERE company_id=? ORDER BY id DESC LIMIT 100", (self.company_id,))
        for row in cur.fetchall():
            self.journal_tree.insert("", "end", iid=row["id"], values=(row["id"], row["entry_no"], row["entry_date"], row["description"] or "", row["source_type"] or ""))
        conn.close()

    def _on_journal_select(self, event):
        sel = self.journal_tree.selection()
        if not sel: return
        entry_id = int(sel[0])
        for r in self.journal_lines_tree.get_children(): self.journal_lines_tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT jl.*, coa.code, coa.name 
            FROM journal_lines jl JOIN chart_of_accounts coa ON jl.account_id = coa.id
            WHERE jl.entry_id = ?
        """, (entry_id,))
        for row in cur.fetchall():
            self.journal_lines_tree.insert("", "end", values=(row["id"], f"{row['code']} - {row['name']}", 
                "{:,.2f}".format(row["debit"]) if row["debit"] > 0 else "",
                "{:,.2f}".format(row["credit"]) if row["credit"] > 0 else "",
                row["description"] or ""))
        conn.close()

    # 3. ميزان المراجعة
    def _build_trial_tab(self):
        c = get_colors()
        parent = self.tab_trial
        tb = tk.Frame(parent, bg=c["bg"]); tb.pack(fill="x", pady=5)
        make_button(tb, "🔄 عرض الميزان", self._refresh_trial, "primary").pack(side="left", padx=5)
        
        tf = tk.Frame(parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("كود الحساب", "اسم الحساب", "مدين", "دائن", "الرصيد")
        self.trial_tree = make_tree(tf, cols, [100, 250, 120, 120, 120], 20)
        self.trial_tree.pack(fill="both", expand=True, side="right")
        self.lbl_totals = tk.Label(parent, text="", bg=c["bg"], fg=c["text"], font=("Arial", 12, "bold"))
        self.lbl_totals.pack(pady=5)

    def _refresh_trial(self):
        for r in self.trial_tree.get_children(): self.trial_tree.delete(r)
        rows = get_trial_balance(company_id=self.company_id)
        total_debit = 0; total_credit = 0
        for row in rows:
            debit = row["total_debit"] or 0; credit = row["total_credit"] or 0; balance = row["balance"] or 0
            total_debit += debit; total_credit += credit
            tag = "debit" if balance > 0 else ("credit" if balance < 0 else "")
            self.trial_tree.insert("", "end", values=(row["code"], row["name"], "{:,.2f}".format(debit), "{:,.2f}".format(credit), "{:,.2f}".format(balance)), tags=(tag,))
        self.trial_tree.tag_configure("debit", foreground="green")
        self.trial_tree.tag_configure("credit", foreground="red")
        self.lbl_totals.config(text=f"الإجمالي: مدين = {total_debit:,.2f} | دائن = {total_credit:,.2f}")