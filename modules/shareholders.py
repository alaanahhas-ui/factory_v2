# -*- coding: utf-8 -*-
"""
Factory v3 — Shareholders Module (v1.0)
========================================
إدارة المساهمين وحساباتهم الجارية.
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    attach_standard_events, build_standard_screen
)
from core.accounting_engine import post_entry, get_mapping

class ShareholdersModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame
        ShareholdersTab(self.app, self.company_id, parent).build()

class ShareholdersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "👥 المساهمين وحساباتهم الجارية",
            self._refresh, self._add_transaction, self._edit_shareholder, self._delete_shareholder, None, None, None,
            extra_buttons=[("📄 كشف حساب", self._open_ledger, "info")]
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "الاسم", "الهاتف", "إجمالي الإيداعات", "إجمالي المسحوبات", "الرصيد الحالي")
        widths = [50, 250, 120, 150, 150, 150]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        self.tree.bind("<Double-1>", lambda e: self._open_ledger())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        # جلب المساهمين وحساب أرصدتهم من القيود
        cur.execute("""
            SELECT p.id, p.name, p.phone,
                   COALESCE((SELECT SUM(jl.credit) FROM journal_lines jl JOIN journal_entries je ON jl.entry_id=je.id WHERE jl.partner_id=p.id AND je.status='posted' AND jl.account_id=(SELECT account_id FROM account_mapping WHERE mapping_key='shareholders_current_account' AND company_id=p.company_id)), 0) AS total_credit,
                   COALESCE((SELECT SUM(jl.debit) FROM journal_lines jl JOIN journal_entries je ON jl.entry_id=je.id WHERE jl.partner_id=p.id AND je.status='posted' AND jl.account_id=(SELECT account_id FROM account_mapping WHERE mapping_key='shareholders_current_account' AND company_id=p.company_id)), 0) AS total_debit
            FROM partners p
            WHERE p.company_id=? AND p.is_deleted=0 AND p.type='shareholder'
            ORDER BY p.name
        """, (self.company_id,))
        
        self._all_rows = []
        for row in cur.fetchall():
            credit = float(row["total_credit"] or 0)
            debit = float(row["total_debit"] or 0)
            balance = credit - debit # دائن يزيد رصيد المساهم، مدين (مسحوبات) يقلله
            self._all_rows.append({
                "id": row["id"], "name": row["name"], "phone": row["phone"] or "-",
                "total_credit": credit, "total_debit": debit, "balance": balance
            })
        conn.close()

        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["name"], row["phone"],
                f"{row['total_credit']:,.2f}",
                f"{row['total_debit']:,.2f}",
                f"{row['balance']:,.2f}"
            ))
        
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} مساهم")

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add_transaction(self):
        ShareholderTransactionDialog(self.app, self.company_id, self._refresh)

    def _edit_shareholder(self):
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر مساهماً أولاً", parent=self.app)
        from modules.partners import PartnerDialog
        PartnerDialog(self.app, self.company_id, self._refresh, partner_id=iid)

    def _delete_shareholder(self):
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر مساهماً أولاً", parent=self.app)
        
        # التحقق من وجود حركات
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM journal_lines WHERE partner_id=?", (iid,))
        if cur.fetchone()[0] > 0:
            conn.close()
            return messagebox.showwarning("تنبيه", "لا يمكن حذف مساهم له حركات مالية. يمكنك إيقافه بدلاً من ذلك.", parent=self.app)
        conn.close()

        if not messagebox.askyesno("تأكيد", "حذف المساهم؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("UPDATE partners SET is_deleted=1, is_active=0 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _open_ledger(self):
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر مساهماً أولاً", parent=self.app)
        from modules.partners import PartnerLedgerDialog
        PartnerLedgerDialog(self.app, self.company_id, iid)

class ShareholderTransactionDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "حركة مساهم", 600, 550)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._shareholders_map = {}
        self._banks_map = {}
        self._load_lookups()
        self._build(c)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 AND type='shareholder'", (self.company_id,))
        self._shareholders_map = {r["name"]: r["id"] for r in cur.fetchall()}
        
        cur.execute("SELECT id, name FROM banks WHERE company_id=? AND is_deleted=0 AND is_active=1", (self.company_id,))
        self._banks_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="المساهم *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.sh_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.sh_var, values=list(self._shareholders_map.keys()), state="readonly", width=40).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="نوع الحركة *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.type_var = tk.StringVar(value="capital")
        ttk.Combobox(f, textvariable=self.type_var, values=["capital", "withdrawal"], state="readonly", width=40).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الخزينة/البنك *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.bank_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.bank_var, values=list(self._banks_map.keys()), state="readonly", width=40).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المبلغ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.amount_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.amount_var, width=40).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=40).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="البيان:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=40, height=3)
        self.desc_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ وترحيل", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _save(self):
        sh_name = self.sh_var.get()
        if not sh_name or sh_name not in self._shareholders_map:
            return messagebox.showwarning("تنبيه", "اختر المساهم", parent=self)
        bank_name = self.bank_var.get()
        if not bank_name or bank_name not in self._banks_map:
            return messagebox.showwarning("تنبيه", "اختر الخزينة/البنك", parent=self)
        
        try:
            amount = float(self.amount_var.get() or 0)
        except ValueError:
            return messagebox.showwarning("تنبيه", "أدخل مبلغاً صحيحاً", parent=self)
        
        if amount <= 0:
            return messagebox.showwarning("تنبيه", "المبلغ يجب أن يكون > 0", parent=self)

        partner_id = self._shareholders_map[sh_name]
        bank_id = self._banks_map[bank_name]
        trans_type = self.type_var.get()
        desc = self.desc_text.get("1.0", "end").strip() or f"{trans_type} - {sh_name}"

        conn = get_conn()
        cur = conn.cursor()
        try:
            # جلب الحسابات
            sh_acc = get_mapping("shareholders_current_account", self.company_id)
            if not sh_acc:
                raise Exception("حساب 'جاري المساهمين' غير معرّف في الإعدادات.")
            
            cur.execute("SELECT account_id FROM banks WHERE id=?", (bank_id,))
            bank_row = cur.fetchone()
            bank_acc = bank_row["account_id"] if bank_row else None
            
            # إذا لم يوجد حساب للخزينة، نستخدم حساب الصندوق الافتراضي
            if not bank_acc:
                bank_acc = get_mapping("cash_account", self.company_id)
            
            if not sh_acc:
                # محاولة أخيرة للبحث عن أي حساب حقوق ملكية
                cur.execute("SELECT id FROM chart_of_accounts WHERE company_id=? AND account_type='equity' AND is_group=0 LIMIT 1", (self.company_id,))
                eq_row = cur.fetchone()
                if eq_row:
                    sh_acc = eq_row["id"]
                else:
                    raise Exception("حساب جاري المساهمين غير موجود في دليل الحسابات.")
                    
            if not bank_acc:
                raise Exception("لا يوجد حساب محاسبي مرتبط بالخزينة المختارة أو بالحساب الافتراضي.")

            # تكوين القيد
            lines = []
            if trans_type == "capital":
                # إيداع رأس مال: Dr Bank (بدون شريك) / Cr Shareholder
                lines.append({"account_id": bank_acc, "debit": amount, "credit": 0, "description": desc})
                lines.append({"account_id": sh_acc, "partner_id": partner_id, "debit": 0, "credit": amount, "description": desc})
            else:
                # مسحوبات: Dr Shareholder / Cr Bank (بدون شريك)
                lines.append({"account_id": sh_acc, "partner_id": partner_id, "debit": amount, "credit": 0, "description": desc})
                lines.append({"account_id": bank_acc, "debit": 0, "credit": amount, "description": desc})

            post_entry(self.company_id, desc, lines, "shareholder_transaction", None, self.date_var.get(), conn=conn)
            conn.commit()
            conn.close()
            
            messagebox.showinfo("تم", "تم تسجيل الحركة بنجاح", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)
