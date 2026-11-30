# -*- coding: utf-8 -*-
"""
Factory v3 — Collections Module (v5.0 — Odoo 17 Style)
========================================================
التحصيلات (Customer Payments) — نسخة من Odoo 17 `account.payment`.

Header (14 حقل):
- رقم الدفعة (auto)
- نوع الدفعة (Inbound / Outbound)
- الشريك (العميل) *
- طريقة الدفع *
- المبلغ *
- العملة
- التاريخ
- اليومية *
- المرجع
- الفاتورة المرتبطة
- البنك (Destination)
- رقم الشيك (لو طريقة الدفع شيك)
- ملاحظات
- الحالة

Action Buttons:
- Confirm (Post)
- Reset to Draft
- Cancel
- Print Receipt
- Close

Smart Buttons:
- Invoices (عدد الفواتير)
- Journal Items (بنود القيد)

Bottom Tabs:
- Journal Items
- Other Info

Author: Factory v3 Team
Date: 2026-10-25
Version: 5.0 (Odoo 17)
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, bind_windows_shortcuts,
    attach_standard_events, generate_code_safe, build_standard_screen,
)
from core.widgets.searchable_combo import SearchableCombobox
from core.accounting_engine import post_collection


# ============================================================
# CONSTANTS
# ============================================================
PAYMENT_TYPE_LABELS = {
    "cash": "نقدي",
    "bank_transfer": "تحويل بنكي",
    "check": "شيك",
    "visa": "فيزا",
    "wallet": "محفظة إلكترونية",
    "bank_deposit": "إيداع بنكي",
}

STATUS_LABELS = {
    "draft": "مسودة",
    "posted": "مرحّل",
    "cancelled": "ملغى",
}


# ============================================================
# MAIN MODULE
# ============================================================
class CollectionsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        CollectionsTab(self.app, self.company_id, parent).build()


# ═══════════════════════════════════════════════════════════
# ⚠️ CollectionsTab (List) سيأتي في الرسالة التالية
# ═══════════════════════════════════════════════════════════


# ============================================================
# COLLECTION DIALOG (Odoo 17 `account.payment` — كامل)
# ============================================================
class CollectionDialog(tk.Toplevel):
    """
    شاشة تحصيل كاملة — Odoo 17 `account.payment` (Inbound).
    """

    def __init__(self, app, company_id, on_save, collection_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.collection_id = collection_id
        self.read_only = read_only

        # Lookup maps
        self._cust_map = {}
        self._bank_map = {}
        self._journal_map = {}
        self._invoice_map = {}

        c = get_colors()
        self.title("تعديل تحصيل" if collection_id else "تحصيل جديد")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.85), 1400)
        h = min(int(sh * 0.85), 900)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.configure(bg=c["bg"])
        self.transient(app)

        self._build(c)
        self._load_data()
        if collection_id:
            self._load_collection(collection_id)
        else:
            self._init_new()

    # ============================================================
    # BUILD — Odoo 17 Layout
    # ============================================================
    def _build(self, c):
        # ═══════════════════════════════════════════
        # Bottom Action Buttons (ثابتة أسفل)
        # ═══════════════════════════════════════════
        btn_frame = tk.Frame(self, bg=c["bg"], height=70)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)

        if not self.read_only:
            make_button(btn_frame, "💾 حفظ كمسودة",
                        lambda: self._action_save("draft"), "primary", 16).pack(side="left", padx=10)
            make_button(btn_frame, "✅ تأكيد (Confirm)",
                        lambda: self._action_save("posted"), "success", 16).pack(side="left", padx=10)
        else:
            tk.Label(btn_frame, text="⚠️ وضع المراجعة فقط (لا يمكن التعديل)", bg=c["bg"], fg="red", font=("Arial", 12, "bold")).pack(side="left", padx=10)
        make_button(btn_frame, "↩️ إعادة للمسودة", self._action_reset, "warning", 16).pack(side="left", padx=10)
        make_button(btn_frame, "❌ إلغاء", self._action_cancel, "danger", 14).pack(side="left", padx=10)
        make_button(btn_frame, "🖨️ طباعة الإيصال", self._action_print, "info", 16).pack(side="left", padx=10)
        make_button(btn_frame, "✖️ إغلاق", self.destroy, "danger", 12).pack(side="right", padx=10)

        # ═══════════════════════════════════════════
        # Main area
        # ═══════════════════════════════════════════
        main = tk.Frame(self, bg=c["bg"])
        main.pack(fill="both", expand=True, padx=10, pady=5)

        # ═══════════════════════════════════════════
        # Smart Buttons (2)
        # ═══════════════════════════════════════════
        smart_bar = tk.Frame(main, bg=c["bg"])
        smart_bar.pack(fill="x", padx=10, pady=5)

        self.lbl_invoices_count = tk.Label(
            smart_bar, text="📋 Invoices: 0",
            bg=c["bg"], fg=c["info"], font=("Arial", 10, "bold"),
        )
        self.lbl_invoices_count.pack(side="right", padx=15)

        self.lbl_ji_count = tk.Label(
            smart_bar, text="📊 Journal Items: 0",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 10, "bold"),
        )
        self.lbl_ji_count.pack(side="right", padx=15)

        # ═══════════════════════════════════════════
        # Header (بيانات الدفعة)
        # ═══════════════════════════════════════════
        hf = tk.LabelFrame(
            main, text=" بيانات الدفعة ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=8,
        )
        hf.pack(fill="x", padx=10, pady=5)

        # Row 0: نوع الدفعة (Inbound/Outbound) + رقم الدفعة
        tk.Label(hf, text="نوع الدفعة:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.pay_direction_var = tk.StringVar(value="inbound")
        dir_frame = tk.Frame(hf, bg=c["bg"])
        dir_frame.grid(row=0, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        tk.Radiobutton(dir_frame, text="⬇️ Inbound (قبض)", variable=self.pay_direction_var, value="inbound", bg=c["bg"]).pack(side="right", padx=5)
        tk.Radiobutton(dir_frame, text="⬆️ Outbound (صرف)", variable=self.pay_direction_var, value="outbound", bg=c["bg"]).pack(side="right", padx=5)

        tk.Label(hf, text="رقم الدفعة:", bg=c["bg"]).grid(row=0, column=3, sticky="e", padx=5, pady=4)
        self.coll_no_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.coll_no_var, width=20, state="readonly").grid(row=0, column=4, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="اليومية *:", bg=c["bg"]).grid(row=0, column=5, sticky="e", padx=5, pady=4)
        self.journal_var = tk.StringVar()
        self.journal_combo = ttk.Combobox(hf, textvariable=self.journal_var, state="readonly", width=20)
        self.journal_combo.grid(row=0, column=6, sticky="w", padx=5, pady=4)

        # Row 1: الشريك (العميل) + طريقة الدفع
        tk.Label(hf, text="العميل *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.cust_combo = SearchableCombobox(hf, width=32)
        self.cust_combo.grid(row=1, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        self.cust_combo.bind("<<ComboboxSelected>>", lambda e: self._on_customer_change())

        tk.Label(hf, text="طريقة الدفع *:", bg=c["bg"]).grid(row=1, column=3, sticky="e", padx=5, pady=4)
        self.pay_method_var = tk.StringVar(value="cash")
        self.pay_method_combo = ttk.Combobox(
            hf, textvariable=self.pay_method_var,
            values=list(PAYMENT_TYPE_LABELS.keys()),
            state="readonly", width=20,
        )
        self.pay_method_combo.grid(row=1, column=4, sticky="w", padx=5, pady=4)
        self.pay_method_combo.bind("<<ComboboxSelected>>", lambda e: self._on_payment_method_change())

        tk.Label(hf, text="البنك/الخزينة *:", bg=c["bg"]).grid(row=1, column=5, sticky="e", padx=5, pady=4)
        self.bank_var = tk.StringVar()
        self.bank_combo = ttk.Combobox(hf, textvariable=self.bank_var, state="readonly", width=20)
        self.bank_combo.grid(row=1, column=6, sticky="w", padx=5, pady=4)

        # Row 2: المبلغ + العملة + التاريخ
        tk.Label(hf, text="المبلغ *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=2, column=0, sticky="e", padx=5, pady=4)
        self.amount_var = tk.StringVar(value="0")
        amount_entry = tk.Entry(hf, textvariable=self.amount_var, width=20)
        amount_entry.grid(row=2, column=1, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(amount_entry)

        tk.Label(hf, text="العملة:", bg=c["bg"]).grid(row=2, column=2, sticky="e", padx=5, pady=4)
        self.currency_var = tk.StringVar(value="EGP")
        ttk.Combobox(
            hf, textvariable=self.currency_var,
            values=["EGP", "USD", "EUR"], state="readonly", width=10,
        ).grid(row=2, column=3, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="سعر الصرف:", bg=c["bg"]).grid(row=2, column=4, sticky="e", padx=5, pady=4)
        self.exchange_rate_var = tk.StringVar(value="1.0")
        tk.Entry(hf, textvariable=self.exchange_rate_var, width=10).grid(row=2, column=5, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=2, column=6, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        date_entry = tk.Entry(hf, textvariable=self.date_var, width=15)
        date_entry.grid(row=2, column=7, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(date_entry)

        # Row 3: الفاتورة المرتبطة + المرجع
        tk.Label(hf, text="الفاتورة المرتبطة:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=4)
        self.invoice_var = tk.StringVar()
        self.invoice_combo = ttk.Combobox(hf, textvariable=self.invoice_var, state="readonly", width=35)
        self.invoice_combo.grid(row=3, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        self.invoice_combo.bind("<<ComboboxSelected>>", lambda e: self._on_invoice_change())

        tk.Label(hf, text="المرجع:", bg=c["bg"]).grid(row=3, column=3, sticky="e", padx=5, pady=4)
        self.ref_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.ref_var, width=25).grid(row=3, column=4, columnspan=2, sticky="w", padx=5, pady=4)

        # Row 4: رقم الشيك (يظهر فقط لو طريقة الدفع شيك)
        self.check_frame = tk.Frame(hf, bg=c["bg"])
        self.check_frame.grid(row=4, column=0, columnspan=7, sticky="w", padx=5, pady=4)

        tk.Label(self.check_frame, text="رقم الشيك:", bg=c["bg"]).pack(side="right", padx=5)
        self.check_no_var = tk.StringVar()
        tk.Entry(self.check_frame, textvariable=self.check_no_var, width=20).pack(side="right", padx=5)
        tk.Label(self.check_frame, text="اسم البنك:", bg=c["bg"]).pack(side="right", padx=5)
        self.check_bank_var = tk.StringVar()
        tk.Entry(self.check_frame, textvariable=self.check_bank_var, width=20).pack(side="right", padx=5)
        tk.Label(self.check_frame, text="تاريخ الاستحقاق:", bg=c["bg"]).pack(side="right", padx=5)
        self.check_due_var = tk.StringVar()
        tk.Entry(self.check_frame, textvariable=self.check_due_var, width=15).pack(side="right", padx=5)

        # Row 5: ملاحظات
        tk.Label(hf, text="ملاحظات:", bg=c["bg"]).grid(row=5, column=0, sticky="e", padx=5, pady=4)
        self.notes_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.notes_var, width=90).grid(
            row=5, column=1, columnspan=6, sticky="w", padx=5, pady=4,
        )

        # ═══════════════════════════════════════════
        # Bottom Tabs (Journal Items + Other Info)
        # ═══════════════════════════════════════════
        bottom_nb = ttk.Notebook(main)
        bottom_nb.pack(fill="both", expand=True, padx=10, pady=5)

        # Tab 1: Journal Items
        ji_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(ji_tab, text="📊 Journal Items")
        ji_tree_frame = tk.Frame(ji_tab, bg=c["bg"])
        ji_tree_frame.pack(fill="both", expand=True, padx=5, pady=5)
        ji_cols = ("#", "الحساب", "الشريك", "مدين", "دائن", "البيان")
        ji_widths = [35, 250, 180, 110, 110, 200]
        self.ji_tree = make_tree(ji_tree_frame, ji_cols, ji_widths, 6)
        self.ji_tree.pack(fill="both", expand=True, side="right")

        # Tab 2: Other Info
        oi_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(oi_tab, text="📝 Other Info")
        oi_frame = tk.Frame(oi_tab, bg=c["bg"])
        oi_frame.pack(fill="both", expand=True, padx=10, pady=10)

        oi_row = tk.Frame(oi_frame, bg=c["bg"])
        oi_row.pack(fill="x", pady=3)
        tk.Label(oi_row, text="الحالة:", bg=c["bg"], width=20, anchor="e").pack(side="right", padx=5)
        self.status_lbl = tk.Label(oi_row, text="مسودة", bg=c["bg"], fg=c["text_muted"], font=("Arial", 10, "bold"))
        self.status_lbl.pack(side="right", padx=5)

    # ============================================================
    # LOAD DATA
    # ============================================================
    def _load_data(self):
        conn = get_conn()
        cur = conn.cursor()

        # Customers
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND is_active=1
              AND type IN ('customer', 'both')
            ORDER BY name
        """, (self.company_id,))
        customers = cur.fetchall()
        self._cust_map = {r["name"]: r["id"] for r in customers}
        self.cust_combo.set_items([(r["id"], r["name"]) for r in customers])

        # Banks
        cur.execute("""
            SELECT id, name FROM banks
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._bank_map = {r["name"]: r["id"] for r in cur.fetchall()}
        self.bank_combo["values"] = list(self._bank_map.keys())
        if self._bank_map:
            self.bank_combo.current(0)

        # Journals
        cur.execute("""
            SELECT id, code, name FROM journals
            WHERE company_id=? AND is_deleted=0
              AND journal_type IN ('cash', 'bank', 'sale', 'general')
            ORDER BY code
        """, (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.journal_combo["values"] = list(self._journal_map.keys())
        if self._journal_map:
            self.journal_combo.current(0)

        conn.close()

    def _init_new(self):
        try:
            self.coll_no_var.set(generate_code_safe("collections", "COLL-", self.company_id, pad=4))
        except Exception:
            self.coll_no_var.set(f"COLL-{datetime.now().strftime('%Y%m%d%H%M%S')}")
        self._on_payment_method_change()

    # ============================================================
    # EVENTS
    # ============================================================
    def _on_customer_change(self):
        cid = self.cust_combo.get_selected_id()
        if not cid:
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, invoice_no, total_after_tax, paid_amount, remaining_amount
            FROM sales_invoices
            WHERE company_id=? AND partner_id=? AND is_deleted=0
              AND status='posted'
              AND COALESCE(remaining_amount, total_after_tax) > 0.01
            ORDER BY id DESC
        """, (self.company_id, cid))
        self._invoice_map = {"دفعة عامة (بدون فاتورة)": None}
        for r in cur.fetchall():
            label = f"{r['invoice_no']} - المتبقي: {r['remaining_amount'] or 0:,.2f}"
            self._invoice_map[label] = r["id"]
        conn.close()
        self.invoice_combo["values"] = list(self._invoice_map.keys())

    def _on_invoice_change(self):
        label = self.invoice_var.get()
        inv_id = self._invoice_map.get(label)
        if not inv_id:
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT currency, exchange_rate, COALESCE(remaining_amount, total_after_tax) AS rem FROM sales_invoices WHERE id=?",
            (inv_id,)
        )
        r = cur.fetchone()
        conn.close()
        if r:
            self.amount_var.set(f"{r['rem'] or 0:.2f}")
            if "currency" in r.keys() and r["currency"]:
                self.currency_var.set(r["currency"])
            if "exchange_rate" in r.keys() and r["exchange_rate"]:
                self.exchange_rate_var.set(str(r["exchange_rate"]))

    def _on_payment_method_change(self):
        """يظهر حقول الشيك فقط لو الطريقة = شيك"""
        method = self.pay_method_var.get()
        if method == "check":
            self.check_frame.pack(fill="x")
        else:
            self.check_frame.pack_forget()

    # ============================================================
    # LOAD COLLECTION
    # ============================================================
    def _load_collection(self, cid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM collections WHERE id=?", (cid,))
        col = cur.fetchone()
        if not col:
            conn.close()
            self.destroy()
            return

        self.coll_no_var.set(col["collection_no"] or "")
        self.date_var.set(col["collection_date"] or "")
        self.amount_var.set(str(col["amount"] or 0))
        self.currency_var.set(col["currency"] or "EGP")
        self.exchange_rate_var.set(str(col["exchange_rate"] if "exchange_rate" in col.keys() else 1.0))
        self.notes_var.set(col["notes"] or "")
        self.ref_var.set(col["reference_no"] or "")
        self.pay_method_var.set(col["payment_type"] or "cash")
        self.status_lbl.config(
            text=STATUS_LABELS.get(col["status"], col["status"])
        )

        # Customer
        if col["partner_id"]:
            self.cust_combo.set_selected_id(col["partner_id"])

        # Bank
        for k, v in self._bank_map.items():
            if v == col["bank_id"]:
                self.bank_var.set(k)
                break

        # Journal
        if col["journal_id"]:
            for k, v in self._journal_map.items():
                if v == col["journal_id"]:
                    self.journal_var.set(k)
                    break

        # Check
        if col["payment_type"] == "check":
            self.check_no_var.set(col["check_no"] or "")
            self.check_bank_var.set(col["check_bank"] or "")
            self.check_due_var.set(col["check_date"] or "")

        conn.close()

        self._on_customer_change()
        if col["invoice_id"]:
            for label, iid in self._invoice_map.items():
                if iid == col["invoice_id"]:
                    self.invoice_var.set(label)
                    break

        self._load_journal_items(cid)
        self._update_smart_buttons(cid)
        self._on_payment_method_change()

    def _load_journal_items(self, cid):
        for r in self.ji_tree.get_children():
            self.ji_tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT jl.id, jl.debit, jl.credit, jl.description,
                   coa.code AS account_code, coa.name AS account_name,
                   p.name AS partner_name
            FROM journal_lines jl
            JOIN journal_entries je ON jl.entry_id = je.id
            JOIN chart_of_accounts coa ON jl.account_id = coa.id
            LEFT JOIN partners p ON jl.partner_id = p.id
            WHERE je.source_type='collection' AND je.source_id=?
        """, (cid,))
        for idx, row in enumerate(cur.fetchall(), 1):
            self.ji_tree.insert("", "end", values=(
                idx,
                f"{row['account_code']} - {row['account_name']}",
                row["partner_name"] or "-",
                f"{row['debit']:,.2f}" if row["debit"] > 0 else "",
                f"{row['credit']:,.2f}" if row["credit"] > 0 else "",
                row["description"] or "",
            ))
        conn.close()

    def _update_smart_buttons(self, cid):
        if not cid:
            self.lbl_invoices_count.config(text="📋 Invoices: 0")
            self.lbl_ji_count.config(text="📊 Journal Items: 0")
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM collections WHERE invoice_id=? AND is_deleted=0", (cid,))
        inv_cnt = cur.fetchone()["cnt"]
        self.lbl_invoices_count.config(text=f"📋 Invoices: {inv_cnt}")

        cur.execute("""
            SELECT COUNT(*) AS cnt FROM journal_lines jl
            JOIN journal_entries je ON jl.entry_id = je.id
            WHERE je.source_type='collection' AND je.source_id=?
        """, (cid,))
        ji_cnt = cur.fetchone()["cnt"]
        self.lbl_ji_count.config(text=f"📊 Journal Items: {ji_cnt}")
        conn.close()

    # ============================================================
    # ACTION BUTTONS
    # ============================================================
    def _action_save(self, status):
        self._save_impl(status)

    def _action_reset(self):
        if not self.collection_id:
            messagebox.showinfo("تنبيه", "الدفعة غير محفوظة", parent=self)
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM collections WHERE id=?", (self.collection_id,))
        r = cur.fetchone()
        conn.close()
        if r and r["status"] == "draft":
            messagebox.showinfo("تنبيه", "الدفعة مسودة بالفعل", parent=self)
            return
        messagebox.showwarning(
            "غير مدعوم",
            "إعادة الدفعة لمسودة تتطلب عكس القيد. سيتم إضافته في سكريبت لاحق.",
            parent=self,
        )

    def _action_cancel(self):
        if not self.collection_id:
            self.destroy()
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM collections WHERE id=?", (self.collection_id,))
        r = cur.fetchone()
        conn.close()
        if r and r["status"] == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن إلغاء دفعة مرحّلة", parent=self)
            return
        if messagebox.askyesno("تأكيد", "إلغاء الدفعة (حذف منطقي)؟", parent=self):
            conn = get_conn()
            cur = conn.cursor()
            try:
                cur.execute("UPDATE collections SET is_deleted=1 WHERE id=?", (self.collection_id,))
                conn.commit()
                self.destroy()
                self.on_save()
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", str(e), parent=self)
            finally:
                conn.close()

    def _action_print(self):
        if not self.collection_id:
            messagebox.showinfo("تنبيه", "احفظ التحصيل أولاً لتتمكن من طباعته", parent=self)
            return
        try:
            from printing.collection_pdf import preview_collection
            preview_collection(self.collection_id, self.company_id)
        except ImportError:
            messagebox.showerror("خطأ", "ملف الطباعة غير موجود.", parent=self)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)


    # ============================================================
    # SAVE
    # ============================================================
    def _save_impl(self, status):
        cid = self.cust_combo.get_selected_id()
        if not cid:
            messagebox.showwarning("تنبيه", "اختر العميل", parent=self)
            return
        if not self.bank_var.get() or self.bank_var.get() not in self._bank_map:
            messagebox.showwarning("تنبيه", "اختر البنك/الخزينة", parent=self)
            return
        if not self.journal_var.get() or self.journal_var.get() not in self._journal_map:
            messagebox.showwarning("تنبيه", "اختر اليومية", parent=self)
            return

        try:
            amount = float(self.amount_var.get() or 0)
        except ValueError:
            amount = 0
        if amount <= 0:
            messagebox.showwarning("تنبيه", "المبلغ يجب أن يكون > 0", parent=self)
            return

        # Check validation
        payment_method = self.pay_method_var.get()
        check_no = self.check_no_var.get().strip() if payment_method == "check" else None

        bank_id = self._bank_map[self.bank_var.get()]
        journal_id = self._journal_map[self.journal_var.get()]
        invoice_id = self._invoice_map.get(self.invoice_var.get())

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.collection_id:
                cur.execute("""
                    UPDATE collections SET
                        collection_date=?, partner_id=?, invoice_id=?,
                        amount=?, currency=?, exchange_rate=?, payment_type=?, payment_method=?,
                        journal_id=?, bank_id=?, reference_no=?, notes=?,
                        check_no=?, check_bank=?, check_date=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), cid, invoice_id,
                    amount, self.currency_var.get(), float(self.exchange_rate_var.get() or 1.0), payment_method, payment_method,
                    journal_id, bank_id, self.ref_var.get() or None,
                    self.notes_var.get() or None,
                    check_no, self.check_bank_var.get() or None,
                    self.check_due_var.get() or None,
                    self.collection_id,
                ))
                coll_id = self.collection_id
            else:
                if not self.coll_no_var.get():
                    self.coll_no_var.set(
                        generate_code_safe("collections", "COLL-", self.company_id, pad=4)
                    )
                cur.execute("""
                    INSERT INTO collections
                    (company_id, collection_no, collection_date, partner_id, invoice_id,
                     amount, currency, exchange_rate, payment_type, payment_method,
                     journal_id, bank_id, reference_no, notes,
                     check_no, check_bank, check_date, status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, self.coll_no_var.get(), self.date_var.get(),
                    cid, invoice_id, amount, self.currency_var.get(), float(self.exchange_rate_var.get() or 1.0),
                    payment_method, payment_method,
                    journal_id, bank_id, self.ref_var.get() or None,
                    self.notes_var.get() or None,
                    check_no, self.check_bank_var.get() or None,
                    self.check_due_var.get() or None,
                ))
                coll_id = cur.lastrowid

            conn.commit()
            conn.close()

            if status == "posted":
                try:
                    post_collection(coll_id, self.company_id)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل بنجاح", parent=self)
                    self.destroy()
                    self.on_save()
                    return
                except Exception as e:
                    messagebox.showerror(
                        "خطأ في الترحيل",
                        f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}",
                        parent=self,
                    )
                    self.destroy()
                    self.on_save()
                    return

            messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ═══════════════════════════════════════════════════════════
# CollectionsTab (List) + سكريبت التطبيق في الرسالة التالية
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 52_collections_odoo_v17.txt — الجزء B)
# CollectionsTab (List) — قائمة التحصيلات
# ═══════════════════════════════════════════════════════════


# ============================================================
# COLLECTIONS TAB (List Screen)
# ============================================================
class CollectionsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.search_var = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "💵 التحصيلات",
            self._refresh, self._add, self._edit, self._delete,
            self._print, self._post, self._on_search,
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = (
            "م", "رقم التحصيل", "التاريخ", "العميل",
            "المبلغ", "طريقة الدفع", "الفاتورة", "الحالة",
        )
        widths = [50, 120, 100, 200, 110, 100, 130, 90]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            print_cb=self._print, post_cb=self._post,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT c.id, c.collection_no, c.collection_date,
                   c.amount, c.payment_type, c.status,
                   p.name AS partner_name,
                   si.invoice_no AS invoice_no
            FROM collections c
            LEFT JOIN partners p ON c.partner_id = p.id
            LEFT JOIN sales_invoices si ON c.invoice_id = si.id
            WHERE c.company_id=? AND c.is_deleted=0
            ORDER BY c.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} تحصيل")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"],
                row["collection_no"] or "",
                row["collection_date"] or "",
                row["partner_name"] or "-",
                f"{row['amount'] or 0:,.2f}",
                PAYMENT_TYPE_LABELS.get(row["payment_type"], row["payment_type"] or "-"),
                row["invoice_no"] or "-",
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["collection_no"]).lower()
            or v in str(r["partner_name"] or "").lower()
            or v in str(r["invoice_no"] or "").lower()
        ]
        self._render(filtered)
        if self.status_label:
            self.status_label.config(text=f"نتائج: {len(filtered)} / {len(self._all_rows)}")

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM collections WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        CollectionDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر تحصيلاً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        read_only = False
        if status in ("posted", "cancelled"):
            read_only = True
            messagebox.showinfo("مراجعة فقط", "هذا التحصيل مرحّل. سيتم فتحه للقراءة فقط.", parent=self.app)
        CollectionDialog(self.app, self.company_id, self._refresh, collection_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر تحصيلاً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status in ("posted", "cancelled"):
            messagebox.showwarning("تنبيه", "لا يمكن حذف تحصيل مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف التحصيل؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE collections SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?",
                (iid,),
            )
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر تحصيلاً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status == "posted":
            messagebox.showinfo("تنبيه", "التحصيل مرحّل بالفعل", parent=self.app)
            return
        if status == "cancelled":
            messagebox.showwarning("تنبيه", "لا يمكن ترحيل تحصيل ملغى", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "ترحيل التحصيل محاسبياً؟", parent=self.app):
            return
        try:
            post_collection(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

    def _print(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر تحصيلاً أولاً", parent=self.app)
            return
        try:
            from printing.collection_pdf import preview_collection
            preview_collection(iid, self.company_id)
        except ImportError:
            messagebox.showerror("خطأ", "ملف الطباعة printing/collection_pdf.py غير موجود.", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)



# [LOCALIZE_v1]
