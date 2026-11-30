# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, setup_dynamic_window
from core.accounting_engine import post_entry

class ExtraExpensesDialog(tk.Toplevel):
    def __init__(self, app, company_id, invoice_id, on_save, existing_data=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.invoice_id = invoice_id
        self.on_save = on_save
        self.data = existing_data or {}
        
        c = get_colors()
        setup_dynamic_window(self, "المصاريف الإضافية (Landed Costs)", 700, 600)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._load_lookups()
        self._build(c)
        if existing_data:
            self._load_existing()

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 AND type IN ('supplier', 'both')", (self.company_id,))
        self.partners = {r["name"]: r["id"] for r in cur.fetchall()}

        cur.execute("SELECT id, code, name FROM chart_of_accounts WHERE company_id=? AND is_group=0 AND is_deleted=0", (self.company_id,))
        self.accounts = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="نوع المصروف:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.type_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.type_var, values=["نقل", "جمارك", "شحن", "تأمين", "أخرى"]).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="مورد الخدمة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.partner_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.partner_var, values=list(self.partners.keys())).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحساب (مصروف):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.account_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.account_var, values=list(self.accounts.keys())).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المبلغ:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.amount_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.amount_var).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="يتحملها:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.bearer_var = tk.StringVar(value="company")
        tk.Radiobutton(f, text="الشركة", variable=self.bearer_var, value="company", bg=c["bg"]).grid(row=r, column=1, sticky="w")
        tk.Radiobutton(f, text="المورد", variable=self.bearer_var, value="supplier", bg=c["bg"]).grid(row=r, column=1, sticky="e")
        r += 1

        tk.Label(f, text="طريقة الدفع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.payment_var = tk.StringVar(value="cash")
        tk.Radiobutton(f, text="نقدي", variable=self.payment_var, value="cash", bg=c["bg"]).grid(row=r, column=1, sticky="w")
        tk.Radiobutton(f, text="آجل (على المورد)", variable=self.payment_var, value="credit", bg=c["bg"]).grid(row=r, column=1, sticky="e")
        r += 1

        make_button(f, "💾 حفظ", self._save, "success", 20).grid(row=r, column=0, columnspan=2, pady=20)

    def _load_existing(self):
        self.type_var.set(self.data.get("expense_type", ""))
        self.amount_var.set(str(self.data.get("amount", 0)))
        self.bearer_var.set(self.data.get("bearer", "company"))
        self.payment_var.set(self.data.get("payment_method", "cash"))

    def _save(self):
        try:
            amount = float(self.amount_var.get() or 0)
            if amount <= 0: raise ValueError
        except:
            messagebox.showwarning("تنبيه", "أدخل مبلغاً صحيحاً", parent=self)
            return

        exp_type = self.type_var.get()
        partner_id = self.partners.get(self.partner_var.get())
        account_id = self.accounts.get(self.account_var.get())
        bearer = self.bearer_var.get()
        payment = self.payment_var.get()

        if not exp_type or not account_id:
            messagebox.showwarning("تنبيه", "اختر نوع المصروف والحساب", parent=self)
            return

        new_data = {
            "expense_type": exp_type,
            "partner_id": partner_id,
            "amount": amount,
            "bearer": bearer,
            "payment_method": payment,
            "account_id": account_id
        }
        self.on_save(new_data)
        self.destroy()
