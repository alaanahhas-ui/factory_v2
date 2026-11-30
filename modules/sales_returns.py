# -*- coding: utf-8 -*-
"""
Factory v3 — Sales Returns Module (v5.3 — Odoo 17 Strict)
==========================================================
مرتجعات البيع — إعادة بناء كاملة من الصفر.
"""

import os
import json
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, bind_windows_shortcuts,
    attach_standard_events, generate_code_safe, build_standard_screen,
)
from core.widgets.searchable_combo import SearchableCombobox
from core.accounting_engine import post_sales_return


# ============================================================
# CONSTANTS
# ============================================================
STATUS_LABELS = {
    "draft": "مسودة",
    "posted": "مرحّل",
    "cancelled": "ملغى",
    "reversed": "معكوس",
}
PAYMENT_STATE_LABELS = {
    "not_paid": "غير مدفوعة",
    "partial": "مدفوعة جزئياً",
    "paid": "مدفوعة",
    "in_payment": "قيد السداد",
}
RETURN_REASON_LABELS = {
    "defect": "عيب صناعة",
    "wrong": "خطأ عميل",
    "damaged": "تالف",
    "expired": "منتهي الصلاحية",
    "other": "أخرى",
}


# ============================================================
# MAIN MODULE
# ============================================================
class SalesReturnsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        SalesReturnsTab(self.app, self.company_id, parent).build()


# ============================================================
# TAB: SALES RETURNS LIST
# ============================================================
class SalesReturnsTab:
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
            self.parent, "🔄 مرتجعات البيع",
            self._refresh, self._add, self._edit, self._delete,
            self._print, self._post, self._on_search,
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = (
            "ID", "رقم المرتجع", "التاريخ", "العميل", "الفاتورة الأصلية",
            "الإجمالي", "المدفوع", "المتبقي", "الحالة",
        )
        widths = [50, 120, 100, 200, 130, 110, 100, 100, 90]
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
            SELECT sr.id, sr.return_no, sr.return_date,
                   sr.total_amount, sr.paid_amount, sr.remaining_amount,
                   sr.status, sr.payment_state,
                   p.name AS partner_name,
                   si.invoice_no AS invoice_no
            FROM sales_returns sr
            LEFT JOIN partners p ON sr.partner_id = p.id
            LEFT JOIN sales_invoices si ON sr.invoice_id = si.id
            WHERE sr.company_id=? AND sr.is_deleted=0
            ORDER BY sr.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} مرتجع")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"],
                row["return_no"] or "",
                row["return_date"] or "",
                row["partner_name"] or "-",
                row["invoice_no"] or "-",
                f"{row['total_amount'] or 0:,.2f}",
                f"{row['paid_amount'] or 0:,.2f}",
                f"{row['remaining_amount'] or 0:,.2f}",
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["return_no"]).lower()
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
        cur.execute("SELECT status FROM sales_returns WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        SalesReturnDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        read_only = False
        if status in ("posted", "cancelled", "reversed"):
            read_only = True
            messagebox.showinfo(
                "مراجعة فقط",
                "هذا المرتجع مرحّل. سيتم فتحه للقراءة فقط.",
                parent=self.app,
            )
        SalesReturnDialog(self.app, self.company_id, self._refresh, return_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status in ("posted", "cancelled", "reversed"):
            messagebox.showwarning("تنبيه", "لا يمكن حذف مرتجع مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف المرتجع؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE sales_returns SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?",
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
            messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status == "posted":
            messagebox.showinfo("تنبيه", "المرتجع مرحّل بالفعل", parent=self.app)
            return
        if status in ("cancelled", "reversed"):
            messagebox.showwarning("تنبيه", "لا يمكن ترحيل مرتجع ملغى", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد", "سيتم ترحيل المرتجع محاسبياً ومخزّنياً. متابعة؟",
            parent=self.app,
        ):
            return
        try:
            post_sales_return(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

    def _print(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
            return
        try:
            from printing.sales_return_pdf import preview_sales_return
            preview_sales_return(iid, self.company_id)
        except ImportError:
            messagebox.showerror("خطأ", "ملف الطباعة printing/sales_return_pdf.py غير موجود.", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)



# ============================================================
# SALES RETURN DIALOG (Odoo 17 Strict)
# ============================================================
class SalesReturnDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, return_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.return_id = return_id
        self.read_only = read_only
        self.lines = []

        # Lookup maps
        self._cust_map = {}
        self._wh_map = {}
        self._rep_map = {}
        self._item_map = {}
        self._uom_map = {}
        self._tax_map = {}
        self._fpos_map = {}
        self._journal_map = {}
        self._invoice_map = {}
        self._original_invoice_id = None

        c = get_colors()
        self.title("تعديل مرتجع بيع" if return_id else "مرتجع بيع جديد")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.92), 1600)
        h = min(int(sh * 0.88), 1000)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        self._load_data()
        if return_id:
            self._load_return(return_id)
        else:
            self._init_new()

    def _build(self, c):
        # Bottom Action Buttons
        btn_frame = tk.Frame(self, bg=c["bg"], height=70)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)

        if not self.read_only:
            make_button(btn_frame, "💾 حفظ كمسودة",
                        lambda: self._action_save("draft"), "primary", 16).pack(side="left", padx=10)
            make_button(btn_frame, "✅ تأكيد (Post)",
                        lambda: self._action_save("posted"), "success", 16).pack(side="left", padx=10)
        else:
            tk.Label(btn_frame, text="⚠️ وضع المراجعة فقط (لا يمكن التعديل)", bg=c["bg"], fg="red", font=("Arial", 12, "bold")).pack(side="left", padx=10)
            make_button(btn_frame, "🔄 عكس القيد (إلغاء الترحيل)", self._action_reverse, "warning", 22).pack(side="left", padx=10)
        make_button(btn_frame, "❌ إلغاء", self._action_cancel, "danger", 14).pack(side="left", padx=10)
        make_button(btn_frame, "✖️ إغلاق", self.destroy, "danger", 12).pack(side="right", padx=10)

        # Main area
        main = tk.Frame(self, bg=c["bg"])
        main.pack(fill="both", expand=True, padx=10, pady=5)

        # Smart Buttons
        smart_bar = tk.Frame(main, bg=c["bg"])
        smart_bar.pack(fill="x", padx=10, pady=5)

        self.lbl_invoice = tk.Label(
            smart_bar, text="📄 Invoice: -",
            bg=c["bg"], fg=c["info"], font=("Arial", 10, "bold"),
        )
        self.lbl_invoice.pack(side="right", padx=15)

        self.lbl_payments = tk.Label(
            smart_bar, text="💰 Payments: 0",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 10, "bold"),
        )
        self.lbl_payments.pack(side="right", padx=15)

        # ================ HEADER ================
        hf = tk.LabelFrame(
            main, text=" بيانات المرتجع ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=8,
        )
        hf.pack(fill="x", padx=10, pady=5)

        # Row 0: Customer + Return No + Journal
        tk.Label(hf, text="العميل *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.cust_combo = SearchableCombobox(hf, width=32)
        self.cust_combo.grid(row=0, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        self.cust_combo.bind("<<ComboboxSelected>>", lambda e: self._on_customer_change())

        tk.Label(hf, text="رقم المرتجع:", bg=c["bg"]).grid(row=0, column=4, sticky="e", padx=5, pady=4)
        self.return_no_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.return_no_var, width=18, state="readonly").grid(row=0, column=5, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="اليومية *:", bg=c["bg"]).grid(row=0, column=6, sticky="e", padx=5, pady=4)
        self.journal_var = tk.StringVar()
        self.journal_combo = ttk.Combobox(hf, textvariable=self.journal_var, state="readonly", width=20)
        self.journal_combo.grid(row=0, column=7, sticky="w", padx=5, pady=4)

        # Row 1: Dates
        tk.Label(hf, text="تاريخ المرتجع *:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        date_entry = tk.Entry(hf, textvariable=self.date_var, width=18)
        date_entry.grid(row=1, column=1, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(date_entry)

        tk.Label(hf, text="تاريخ الاستحقاق:", bg=c["bg"]).grid(row=1, column=2, sticky="e", padx=5, pady=4)
        self.due_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(hf, textvariable=self.due_date_var, width=18).grid(row=1, column=3, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="العملة:", bg=c["bg"]).grid(row=1, column=4, sticky="e", padx=5, pady=4)
        self.currency_var = tk.StringVar(value="EGP")
        ttk.Combobox(
            hf, textvariable=self.currency_var,
            values=["EGP", "USD", "EUR"], state="readonly", width=10,
        ).grid(row=1, column=5, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المخزن *:", bg=c["bg"]).grid(row=1, column=6, sticky="e", padx=5, pady=4)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(hf, textvariable=self.wh_var, state="readonly", width=20)
        self.wh_combo.grid(row=1, column=7, sticky="w", padx=5, pady=4)

        # Row 2: Fiscal Pos + Salesperson
        tk.Label(hf, text="الموضع الضريبي (Fiscal Pos):", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=2, column=0, sticky="e", padx=5, pady=4)
        self.fpos_var = tk.StringVar()
        self.fpos_combo = ttk.Combobox(hf, textvariable=self.fpos_var, state="readonly", width=28)
        self.fpos_combo.grid(row=2, column=1, columnspan=2, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المندوب:", bg=c["bg"]).grid(row=2, column=3, sticky="e", padx=5, pady=4)
        self.rep_var = tk.StringVar()
        self.rep_combo = ttk.Combobox(hf, textvariable=self.rep_var, state="readonly", width=18)
        self.rep_combo.grid(row=2, column=4, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="الفاتورة الأصلية:", bg=c["bg"]).grid(row=2, column=5, sticky="e", padx=5, pady=4)
        self.invoice_combo_var = tk.StringVar()
        self.invoice_combo = ttk.Combobox(hf, textvariable=self.invoice_combo_var, state="readonly", width=25)
        self.invoice_combo.grid(row=2, column=6, columnspan=2, sticky="w", padx=5, pady=4)
        self.invoice_combo.bind("<<ComboboxSelected>>", lambda e: self._on_invoice_change())

        # Row 3: Reason + Reference
        tk.Label(hf, text="سبب الإرجاع:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=4)
        self.reason_var = tk.StringVar(value="defect")
        ttk.Combobox(
            hf, textvariable=self.reason_var,
            values=list(RETURN_REASON_LABELS.keys()),
            state="readonly", width=18,
        ).grid(row=3, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المرجع:", bg=c["bg"]).grid(row=3, column=2, sticky="e", padx=5, pady=4)
        self.ref_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.ref_var, width=25).grid(row=3, column=3, columnspan=2, sticky="w", padx=5, pady=4)

        # ================ TOOLBAR + TREE ================
        tb = tk.Frame(main, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=5)
        tk.Label(tb, text="بنود المرتجع", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(side="right", padx=5)
        
        self.btn_add_line = make_button(tb, "➕ إضافة صنف", self._add_line, "success", 14)
        self.btn_add_line.pack(side="left", padx=3)

        make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12).pack(side="left", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12).pack(side="left", padx=3)

        tree_frame = tk.Frame(main, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الصنف", "الوصف", "الكمية", "الوحدة", "السعر", "الخصم %", "الضرائب", "المجموع")
        widths = [35, 180, 160, 70, 70, 100, 70, 180, 120]
        self.tree = make_tree(tree_frame, cols, widths, 6)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_line())

        # ================ BOTTOM TABS ================
        bottom_nb = ttk.Notebook(main)
        bottom_nb.pack(fill="both", expand=True, padx=10, pady=5)

        # Tab 1: Tax Totals
        tax_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(tax_tab, text="📊 Tax Totals")
        tax_tree_frame = tk.Frame(tax_tab, bg=c["bg"])
        tax_tree_frame.pack(fill="both", expand=True, padx=5, pady=5)
        tax_cols = ("#", "الضريبة", "النوع", "النسبة", "الأساس", "المبلغ")
        tax_widths = [35, 250, 100, 80, 130, 130]
        self.tax_tree = make_tree(tax_tree_frame, tax_cols, tax_widths, 5)
        self.tax_tree.pack(fill="both", expand=True, side="right")

        # Tab 2: Journal Items
        ji_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(ji_tab, text="📋 Journal Items")
        ji_tree_frame = tk.Frame(ji_tab, bg=c["bg"])
        ji_tree_frame.pack(fill="both", expand=True, padx=5, pady=5)
        ji_cols = ("#", "الحساب", "الشريك", "مدين", "دائن", "البيان")
        ji_widths = [35, 250, 180, 110, 110, 200]
        self.ji_tree = make_tree(ji_tree_frame, ji_cols, ji_widths, 5)
        self.ji_tree.pack(fill="both", expand=True, side="right")

        # Tab 3: Other Info
        oi_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(oi_tab, text="📝 Other Info")
        oi_frame = tk.Frame(oi_tab, bg=c["bg"])
        oi_frame.pack(fill="both", expand=True, padx=10, pady=10)
        tk.Label(oi_frame, text="ملاحظات داخلية:", bg=c["bg"]).pack(anchor="e", pady=3)
        self.narration_text = tk.Text(oi_frame, width=90, height=4)
        self.narration_text.pack(anchor="e", pady=3)

        # ================ TOTALS ================
        totals_frame = tk.Frame(main, bg=c["bg"])
        totals_frame.pack(fill="x", padx=10, pady=5)

        tf = tk.LabelFrame(
            totals_frame, text=" الإجماليات ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5,
        )
        tf.pack(side="right", fill="both", expand=True, padx=5)

        left_tf = tk.Frame(tf, bg=c["bg"])
        left_tf.pack(side="right", fill="x", expand=True)
        self.lbl_untaxed = tk.Label(left_tf, text="المبلغ قبل الضريبة: 0.00", bg=c["bg"], anchor="e")
        self.lbl_untaxed.pack(fill="x", pady=1)
        self.lbl_tax = tk.Label(left_tf, text="Taxes: 0.00", bg=c["bg"], anchor="e")
        self.lbl_tax.pack(fill="x", pady=1)
        self.lbl_total = tk.Label(
            left_tf, text="Total: 0.00", bg=c["bg"],
            font=("Arial", 14, "bold"), fg=c["primary"], anchor="e",
        )
        self.lbl_total.pack(fill="x", pady=4)

        right_tf = tk.Frame(tf, bg=c["bg"])
        right_tf.pack(side="left", padx=20)
        tk.Label(right_tf, text="Paid:", bg=c["bg"]).pack(anchor="e")
        self.paid_var = tk.StringVar(value="0")
        paid_entry = tk.Entry(right_tf, textvariable=self.paid_var, width=15)
        paid_entry.pack(anchor="e", pady=2)
        paid_entry.bind("<KeyRelease>", lambda e: self._calc())
        self.lbl_due = tk.Label(
            right_tf, text="Amount Due: 0.00", bg=c["bg"],
            fg=c["danger"], font=("Arial", 12, "bold"),
        )
        self.lbl_due.pack(anchor="e", pady=4)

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

        # Warehouses
        cur.execute("""
            SELECT id, name FROM warehouses
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        self.wh_combo["values"] = list(self._wh_map.keys())
        if self._wh_map:
            default_wh = list(self._wh_map.keys())[0]
            for name in self._wh_map.keys():
                if "تام" in name or "finished" in name.lower() or "مرتجع" in name:
                    default_wh = name
                    break
            self.wh_combo.set(default_wh)

        # Sales reps
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND is_active=1
              AND type='sales_rep' ORDER BY name
        """, (self.company_id,))
        self._rep_map = {"": None}
        for r in cur.fetchall():
            self._rep_map[r["name"]] = r["id"]
        self.rep_combo["values"] = list(self._rep_map.keys())

        # Items
        cur.execute("""
            SELECT id, code, name, has_serial, stock, uom_id, price, cost, tax_id
            FROM items
            WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code
        """, (self.company_id,))
        self._item_map = {}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self._item_map[label] = {
                "id": r["id"], "code": r["code"], "name": r["name"],
                "has_serial": int(r["has_serial"] or 0),
                "stock": float(r["stock"] or 0),
                "uom_id": r["uom_id"],
                "price": float(r["price"] or 0),
                "cost": float(r["cost"] or 0),
                "default_tax_id": r["tax_id"],
            }

        # UOMs
        cur.execute("""
            SELECT id, code, name FROM uoms
            WHERE company_id=? AND is_deleted=0 ORDER BY id
        """, (self.company_id,))
        self._uom_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}

        # Taxes
        cur.execute("""
            SELECT id, code, name, rate, tax_type FROM taxes
            WHERE company_id=? AND is_deleted=0 ORDER BY id
        """, (self.company_id,))
        self._tax_map = {}
        for r in cur.fetchall():
            key = f"{r['name']} ({r['rate']}%)"
            self._tax_map[key] = {
                "id": r["id"], "code": r["code"],
                "rate": float(r["rate"]), "type": r["tax_type"],
            }

        # Journals (return uses 'sale')
        cur.execute("""
            SELECT id, code, name FROM journals
            WHERE company_id=? AND is_deleted=0
              AND journal_type IN ('sale', 'general') ORDER BY code
        """, (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.journal_combo["values"] = list(self._journal_map.keys())
        if self._journal_map:
            # اختيار اليومية الافتراضية (SALE)
            for k in self._journal_map.keys():
                if "SALE" in k or "المبيعات" in k:
                    self.journal_var.set(k)
                    break
            else:
                self.journal_combo.current(0)
        self.pay_type_var = tk.StringVar(value="credit")

        # Fiscal Positions
        try:
            cur.execute("""
                SELECT id, name FROM fiscal_positions
                WHERE company_id=? AND is_active=1 AND is_deleted=0 ORDER BY name
            """, (self.company_id,))
            self._fpos_map = {"": None}
            for r in cur.fetchall():
                self._fpos_map[r["name"]] = r["id"]
        except Exception:
            self._fpos_map = {"": None}
        self.fpos_combo["values"] = list(self._fpos_map.keys())

        conn.close()

    def _init_new(self):
        # [FIX] توليد return_no مع التحقق من UNIQUE
        try:
            base_no = generate_code_safe("sales_returns", "SRET-", self.company_id, pad=4)
        except Exception:
            base_no = f"SRET-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        # تحقق: هل الرقم موجود؟
        conn = get_conn()
        cur = conn.cursor()
        try:
            final_no = base_no
            suffix = 0
            while True:
                cur.execute(
                    "SELECT 1 FROM sales_returns WHERE company_id=? AND return_no=?",
                    (self.company_id, final_no),
                )
                if not cur.fetchone():
                    break
                suffix += 1
                final_no = f"{base_no}-{suffix}"
            self.return_no_var.set(final_no)
        except Exception:
            self.return_no_var.set(f"SRET-{datetime.now().strftime('%H%M%S')}")
        finally:
            conn.close()
        self._calc()

    def _on_customer_change(self):
        """يحمّل الفواتير المرحّلة للعميل"""
        cid = self.cust_combo.get_selected_id()
        if not cid:
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, invoice_no, invoice_date, total_after_tax
            FROM sales_invoices
            WHERE company_id=? AND partner_id=? AND is_deleted=0
              AND status='posted'
            ORDER BY id DESC
        """, (self.company_id, cid))
        self._invoice_map = {"": None}
        for r in cur.fetchall():
            label = f"{r['invoice_no']} ({r['invoice_date']}) - {r['total_after_tax'] or 0:,.2f}"
            self._invoice_map[label] = r["id"]
        conn.close()
        self.invoice_combo["values"] = list(self._invoice_map.keys())
        self.invoice_combo_var.set("") # تصفير الفاتورة المختارة

    def _on_invoice_change(self):
        """يحمّل سطور الفاتورة الأصلية (يستبدل الحالية) مع الخصم والضرائب"""
        label = self.invoice_combo.get()
        iid = self._invoice_map.get(label)
        if not iid:
            return
        
        if self.lines:
            if not messagebox.askyesno(
                "تأكيد",
                "استيراد السطور من الفاتورة الأصلية؟\nسيتم استبدال السطور الحالية.",
                parent=self,
            ):
                self.invoice_combo_var.set("")
                return
        
        self._original_invoice_id = iid
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT sil.item_id, sil.quantity, sil.unit_price, sil.serial_nos,
                   sil.tax_id, sil.tax_ids_json, sil.discount_percent,
                   sil.is_vat_inclusive, sil.description,
                   i.code, i.name, i.uom_id, i.price AS default_price, i.tax_id AS item_tax_id
            FROM sales_invoice_lines sil
            JOIN items i ON sil.item_id = i.id
            WHERE sil.invoice_id=?
            ORDER BY sil.line_no
        """, (iid,))
        self.lines = []
        for r in cur.fetchall():
            tax_ids = []
            if r["tax_ids_json"]:
                try:
                    tax_ids = json.loads(r["tax_ids_json"])
                except Exception:
                    pass
            if not tax_ids:
                if r["tax_id"]:
                    tax_ids = [r["tax_id"]]
                elif r["item_tax_id"]:
                    tax_ids = [r["item_tax_id"]]

            # جلب نسبة الخصم الفعلية (إذا كانت مخزنة كنسبة أو قيمة)
            disc_pct = float(r["discount_percent"] or 0)
            
            self.lines.append({
                "item_id": r["item_id"],
                "code": r["code"],
                "name": r["name"],
                "description": r["description"] or "",
                "qty": float(r["quantity"] or 0),
                "uom_id": r["uom_id"],
                "price": float(r["unit_price"] or r["default_price"] or 0),
                "disc_pct": disc_pct,
                "tax_ids": tax_ids,
                "tax_ids_json": json.dumps(tax_ids) if tax_ids else None,
                "serial_nos": r["serial_nos"] or "",
                "is_vat_inclusive": int(r["is_vat_inclusive"] or 0),
                "from_invoice": True,
                "source_invoice_id": iid,
            })
        conn.close()
        
        self._render_lines()
        self._calc()

    # ============================================================
    # LOAD RETURN
    # ============================================================
    def _load_return(self, rid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM sales_returns WHERE id=?", (rid,))
        ret = cur.fetchone()
        if not ret:
            conn.close()
            self.destroy()
            return

        self.return_no_var.set(ret["return_no"] or "")
        self.date_var.set(ret["return_date"] or "")
        self.due_date_var.set(ret["due_date"] or "")
        self.reason_var.set(ret["return_reason"] or "defect")
        self.ref_var.set(ret["reference_no"] or "")
        self.currency_var.set(ret["currency"] or "EGP")
        self.paid_var.set(str(ret["paid_amount"] or 0))

        if ret["partner_id"]:
            self.cust_combo.set_selected_id(ret["partner_id"])

        for k, v in self._wh_map.items():
            if v == ret["warehouse_id"]:
                self.wh_var.set(k)
                break

        if ret["sales_rep_id"]:
            for k, v in self._rep_map.items():
                if v == ret["sales_rep_id"]:
                    self.rep_var.set(k)
                    break

        if ret["journal_id"]:
            for k, v in self._journal_map.items():
                if v == ret["journal_id"]:
                    self.journal_var.set(k)
                    break

        if ret["invoice_id"]:
            self._original_invoice_id = ret["invoice_id"]

        cur.execute("""
            SELECT srl.*, i.code AS item_code, i.name AS item_name
            FROM sales_return_lines srl
            JOIN items i ON srl.item_id = i.id
            WHERE srl.return_id=?
            ORDER BY srl.line_no
        """, (rid,))
        self.lines = []
        for row in cur.fetchall():
            tax_ids = []
            if "tax_ids_json" in row.keys() and row["tax_ids_json"]:
                try:
                    tax_ids = json.loads(row["tax_ids_json"])
                except Exception:
                    pass
            if not tax_ids and row["tax_id"]:
                tax_ids = [row["tax_id"]]

            self.lines.append({
                "item_id": row["item_id"],
                "code": row["item_code"],
                "name": row["item_name"],
                "description": row["description"] if "description" in row.keys() else "",
                "qty": float(row["quantity"] or 0),
                "uom_id": row["uom_id"],
                "price": float(row["unit_price"] or 0),
                "disc_pct": float(row["discount_percent"] or 0),
                "tax_ids": tax_ids,
                "tax_ids_json": json.dumps(tax_ids) if tax_ids else None,
                "serial_nos": row["serial_nos"] or "",
                "is_vat_inclusive": int(row["is_vat_inclusive"] or 0) if "is_vat_inclusive" in row.keys() else 0,
                "from_invoice": bool(row["serial_nos"]) if "serial_nos" in row.keys() else False,
                "source_invoice_id": ret["invoice_id"],
            })

        conn.close()

        self._on_customer_change()
        if self._original_invoice_id:
            for label, iid in self._invoice_map.items():
                if iid == self._original_invoice_id:
                    self.invoice_combo_var.set(label)
                    break

        self._render_lines()
        self._calc()
        self._load_journal_items(rid)
        self._update_smart_buttons(rid)

    def _load_journal_items(self, rid):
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
            WHERE je.source_type='sales_return' AND je.source_id=?
        """, (rid,))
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

    def _update_smart_buttons(self, rid):
        if not rid:
            self.lbl_invoice.config(text="📄 Invoice: -")
            self.lbl_payments.config(text="💰 Payments: 0")
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT invoice_id FROM sales_returns WHERE id=?", (rid,))
        r = cur.fetchone()
        if r and r["invoice_id"]:
            cur.execute("SELECT invoice_no FROM sales_invoices WHERE id=?", (r["invoice_id"],))
            inv = cur.fetchone()
            if inv:
                self.lbl_invoice.config(text=f"📄 Invoice: {inv['invoice_no']}")

        cur.execute("""
            SELECT COUNT(*) AS cnt FROM collections
            WHERE invoice_id IN (
                SELECT invoice_id FROM sales_returns WHERE id=?
            ) AND status='posted' AND is_deleted=0
        """, (rid,))
        pay_cnt = cur.fetchone()["cnt"]
        self.lbl_payments.config(text=f"💰 Payments: {pay_cnt}")
        conn.close()

    # ============================================================
    # LINES
    # ============================================================
    def _render_lines(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for idx, line in enumerate(self.lines, 1):
            subtotal = self._line_subtotal(line)
            uom_name = self._uom_name(line.get("uom_id"))
            tax_labels = self._tax_labels(line.get("tax_ids", []))
            self.tree.insert(
                "", "end", iid=str(idx),
                values=(
                    idx,
                    line.get("name", ""),
                    line.get("description", "")[:40],
                    f"{line['qty']:,.2f}",
                    uom_name,
                    f"{line['price']:,.2f}",
                    f"{line.get('disc_pct', 0):.2f}%",
                    tax_labels,
                    f"{subtotal:,.2f}",
                ),
            )

    def _uom_name(self, uom_id):
        if not uom_id:
            return "-"
        for k, v in self._uom_map.items():
            if v == uom_id:
                return k.split(" - ")[0]
        return "-"

    def _tax_labels(self, tax_ids):
        if not tax_ids:
            return "-"
        labels = []
        for tid in tax_ids:
            for k, v in self._tax_map.items():
                if v["id"] == tid:
                    labels.append(v["code"])
                    break
        return ", ".join(labels) if labels else "-"

    def _line_subtotal(self, line):
        """حساب الصافي (بدون ضريبة) من سطر المرتجع"""
        base = line["qty"] * line["price"]
        disc_pct = line.get("disc_pct", 0)
        disc = base * (disc_pct / 100.0)
        total_with_tax = base - disc
        
        # إذا كان السعر شامل الضريبة، نفك الضريبة
        is_vat_inc = bool(line.get("is_vat_inclusive"))
        tax_ids = line.get("tax_ids", [])
        
        if is_vat_inc and tax_ids:
            total_rate = 0.0
            for tid in tax_ids:
                for k, v in self._tax_map.items():
                    if v["id"] == tid:
                        total_rate += v["rate"]
                        break
            if total_rate > 0:
                # إجمالي شامل ضريبة = Net * (1 + rate/100)
                # Net = Total / (1 + rate/100)
                net_excl = total_with_tax / (1 + total_rate / 100.0)
                return net_excl
                
        return total_with_tax

    def _add_line(self):
        SalesReturnLineDialog(
            self, self.company_id,
            self._item_map, self._uom_map, self._tax_map,
            self._on_line_saved,
            source_invoice_id=self._original_invoice_id,
            is_from_invoice=bool(self._original_invoice_id),
        )

    def _on_line_saved(self, line_data, edit_index=None):
        if edit_index is not None:
            self.lines[edit_index] = line_data
        else:
            self.lines.append(line_data)
        self._render_lines()
        self._calc()

    def _edit_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            SalesReturnLineDialog(
                self, self.company_id,
                self._item_map, self._uom_map, self._tax_map,
                self._on_line_saved,
                edit_index=idx, initial=self.lines[idx],
                source_invoice_id=self._original_invoice_id,
                is_from_invoice=bool(self._original_invoice_id),
            )

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if not messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self):
            return
        del self.lines[idx]
        self._render_lines()
        self._calc()

    # ============================================================
    # CALC
    # ============================================================
    def _calc(self):
        untaxed = 0.0
        total_tax = 0.0
        tax_breakdown = {}

        for l in self.lines:
            base = l["qty"] * l["price"]
            disc_pct = l.get("disc_pct", 0)
            net = base * (1 - (disc_pct / 100.0))
            
            is_vat_inc = bool(l.get("is_vat_inclusive"))
            
            vat_rate = 0.0
            table_rate = 0.0
            wh_rate = 0.0
            
            for tid in l.get("tax_ids", []):
                for k, v in self._tax_map.items():
                    if v["id"] == tid:
                        if v["type"] == "vat": vat_rate += v["rate"]
                        elif v["type"] == "table": table_rate += v["rate"]
                        elif v["type"] in ("withholding", "income"): wh_rate += v["rate"]
                        break
            
            total_normal_rate = vat_rate + table_rate
            
            if is_vat_inc and total_normal_rate > 0:
                factor = (1 + vat_rate/100.0) * (1 + table_rate/100.0)
                net_excl = net / factor
            else:
                net_excl = net
                
            untaxed += net_excl
            
            vat_amt = net_excl * (vat_rate / 100.0)
            total_tax += vat_amt
            
            table_amt = (net_excl + vat_amt) * (table_rate / 100.0)
            total_tax += table_amt
            
            wh_amt = net_excl * (wh_rate / 100.0)

            for tid in l.get("tax_ids", []):
                for k, v in self._tax_map.items():
                    if v["id"] == tid:
                        if v["type"] == "vat":
                            amount = vat_amt
                            base_amt = net_excl
                        elif v["type"] == "table":
                            amount = table_amt
                            base_amt = net_excl + vat_amt
                        elif v["type"] in ("withholding", "income"):
                            amount = wh_amt
                            base_amt = net_excl
                        else:
                            continue
                            
                        if tid not in tax_breakdown:
                            tax_breakdown[tid] = {"name": v["code"], "type": v["type"], "rate": v["rate"], "base": 0.0, "amount": 0.0}
                        tax_breakdown[tid]["base"] += base_amt
                        tax_breakdown[tid]["amount"] += amount
                        break

        total_wh = sum(v["amount"] for k, v in tax_breakdown.items() if v["type"] in ("withholding", "income"))
        total = untaxed + total_tax - total_wh
        
        try:
            paid = float(self.paid_var.get() or 0)
        except ValueError:
            paid = 0.0
        due = total - paid

        self.lbl_untaxed.config(text=f"المبلغ قبل الضريبة: {untaxed:,.2f}")
        self.lbl_tax.config(text=f"Taxes: {total_tax:,.2f}")
        self.lbl_total.config(text=f"Total: {total:,.2f}")
        self.lbl_due.config(text=f"Amount Due: {due:,.2f}")
        self._render_tax_totals(tax_breakdown)
    
    def _render_tax_totals(self, tax_breakdown):
        for r in self.tax_tree.get_children():
            self.tax_tree.delete(r)
        for idx, (tid, info) in enumerate(tax_breakdown.items(), 1):
            self.tax_tree.insert("", "end", values=(
                idx,
                info["name"],
                info["type"],
                f"{info['rate']:.2f}%",
                f"{info['base']:,.2f}",
                f"{info['amount']:,.2f}",
            ))

    # ============================================================
    # ACTIONS
    # ============================================================
    def _action_save(self, status):
        self._save_impl(status)

    def _action_reverse(self):
        if not self.return_id:
            return
        # طلب موافقة المدير
        from tkinter import simpledialog
        pwd = simpledialog.askstring("موافقة المدير", "أدخل كلمة مرور المدير للقيام بعكس القيد:", show="*", parent=self)
        if not pwd:
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT password_hash, username FROM users WHERE username='admin' LIMIT 1")
        admin = cur.fetchone()
        conn.close()
        
        if not admin or pwd != "admin":  # في الإنتاج: استخدم hashlib للمقارنة
            messagebox.showerror("خطأ", "كلمة المرور غير صحيحة.", parent=self)
            return
            
        if not messagebox.askyesno("تأكيد", "هل أنت متأكد من عكس قيد المرتجع؟\nسيتم إنشاء قيد معاكس وإعادة المرتجع لمسودة.", parent=self):
            return
            
        try:
            from core.accounting_engine import reverse_entry
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT journal_entry_id FROM sales_returns WHERE id=?", (self.return_id,))
            row = cur.fetchone()
            conn.close()
            
            if not row or not row["journal_entry_id"]:
                messagebox.showerror("خطأ", "لا يوجد قيد مرتبط بهذا المرتجع.", parent=self)
                return
                
            reverse_entry(row["journal_entry_id"], reason="عكس قيد مرتجع بيع", company_id=self.company_id)
            
            # إعادة المرتجع لمسودة + إرجاع السيريالات لحالة sold
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE sales_returns SET status='draft' WHERE id=?", (self.return_id,))
            cur.execute("UPDATE item_serials SET status='sold' WHERE sales_return_id=?", (self.return_id,))
            conn.commit()
            conn.close()
            
            messagebox.showinfo("تم", "تم عكس القيد بنجاح. المرتجع الآن مسودة.", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)
            
    def _action_cancel(self):
        if not self.return_id:
            self.destroy()
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM sales_returns WHERE id=?", (self.return_id,))
        r = cur.fetchone()
        conn.close()
        if r and r["status"] == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن إلغاء مرتجع مرحّل", parent=self)
            return
        if messagebox.askyesno("تأكيد", "إلغاء المرتجع (حذف منطقي)؟", parent=self):
            conn = get_conn()
            cur = conn.cursor()
            try:
                cur.execute("UPDATE sales_returns SET is_deleted=1 WHERE id=?", (self.return_id,))
                conn.commit()
                self.destroy()
                self.on_save()
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", str(e), parent=self)
            finally:
                conn.close()

    # ============================================================
    # SAVE
    # ============================================================
    def _save_impl(self, status):
        cid = self.cust_combo.get_selected_id()
        if not cid:
            messagebox.showwarning("تنبيه", "اختر العميل", parent=self)
            return
        if not self.wh_var.get() or self.wh_var.get() not in self._wh_map:
            messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
            return
        if not self.journal_var.get() or self.journal_var.get() not in self._journal_map:
            messagebox.showwarning("تنبيه", "اختر اليومية", parent=self)
            return
        if not self.lines:
            messagebox.showwarning("تنبيه", "أضف صنفاً واحداً على الأقل", parent=self)
            return

        # حساب الإجماليات بشكل موحد
        untaxed = 0.0
        total_tax = 0.0
        total_wh = 0.0
        for l in self.lines:
            base = l["qty"] * l["price"]
            disc_pct = l.get("disc_pct", 0)
            net = base * (1 - (disc_pct / 100.0))
            is_vat_inc = bool(l.get("is_vat_inclusive"))
            
            vat_rate = 0.0
            table_rate = 0.0
            wh_rate = 0.0
            for tid in l.get("tax_ids", []):
                for k, v in self._tax_map.items():
                    if v["id"] == tid:
                        if v["type"] == "vat": vat_rate += v["rate"]
                        elif v["type"] == "table": table_rate += v["rate"]
                        elif v["type"] in ("withholding", "income"): wh_rate += v["rate"]
                        break
            
            total_normal_rate = vat_rate + table_rate
            
            if is_vat_inc and total_normal_rate > 0:
                factor = (1 + vat_rate/100.0) * (1 + table_rate/100.0)
                net_excl = net / factor
            else:
                net_excl = net
                
            untaxed += net_excl
            vat_amt = net_excl * (vat_rate / 100.0)
            table_amt = (net_excl + vat_amt) * (table_rate / 100.0)
            total_tax += (vat_amt + table_amt)
            total_wh += net_excl * (wh_rate / 100.0)

        total = untaxed + total_tax - total_wh
        try:
            paid = float(self.paid_var.get() or 0)
        except ValueError:
            paid = 0.0
        due = total - paid

        wh_id = self._wh_map[self.wh_var.get()]
        rep_id = self._rep_map.get(self.rep_var.get())
        journal_id = self._journal_map.get(self.journal_var.get())
        fpos_id = self._fpos_map.get(self.fpos_var.get())
        invoice_id = self._original_invoice_id

        narration = self.narration_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.return_id:
                cur.execute("""
                    UPDATE sales_returns SET
                        return_date=?, due_date=?, partner_id=?, warehouse_id=?,
                        sales_rep_id=?, journal_id=?, invoice_id=?,
                        return_reason=?, reference_no=?, currency=?,
                        total_before_discount=?, total_before_tax=?, total_tax=?,
                        total_amount=?, paid_amount=?, remaining_amount=?,
                        notes=?, internal_note=?, status='draft',
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), self.due_date_var.get() or None,
                    cid, wh_id, rep_id, journal_id, invoice_id,
                    self.reason_var.get(), self.ref_var.get() or None,
                    self.currency_var.get(),
                    untaxed + sum(l["qty"] * l["price"] * (l.get("disc_pct", 0) / 100.0) for l in self.lines),
                    untaxed, total_tax, total, paid, due,
                    narration or None, self.ref_var.get() or None,
                    self.return_id,
                ))
                rid = self.return_id
                cur.execute("DELETE FROM sales_return_lines WHERE return_id=?", (rid,))
            else:
                cur.execute("""
                    INSERT INTO sales_returns
                    (company_id, return_no, return_date, due_date,
                     partner_id, warehouse_id, sales_rep_id, journal_id, invoice_id,
                     return_reason, reference_no, currency,
                     total_before_discount, total_before_tax, total_tax,
                     total_amount, paid_amount, remaining_amount,
                     notes, internal_note, status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, self.return_no_var.get(),
                    self.date_var.get(), self.due_date_var.get() or None,
                    cid, wh_id, rep_id, journal_id, invoice_id,
                    self.reason_var.get(), self.ref_var.get() or None,
                    self.currency_var.get(),
                    untaxed + sum(l["qty"] * l["price"] * (l.get("disc_pct", 0) / 100.0) for l in self.lines),
                    untaxed, total_tax, total, paid, due,
                    narration or None, self.ref_var.get() or None,
                ))
                rid = cur.lastrowid
                self.return_id = rid

            # حفظ السطور
            for idx, l in enumerate(self.lines, 1):
                base = l["qty"] * l["price"]
                disc_pct = l.get("disc_pct", 0)
                net = base * (1 - (disc_pct / 100.0))
                is_vat_inc = bool(l.get("is_vat_inclusive"))
                
                vat_rate = 0.0
                table_rate = 0.0
                for tid in l.get("tax_ids", []):
                    for k, v in self._tax_map.items():
                        if v["id"] == tid:
                            if v["type"] == "vat": vat_rate += v["rate"]
                            elif v["type"] == "table": table_rate += v["rate"]
                            break
                
                if is_vat_inc and (vat_rate + table_rate) > 0:
                    factor = (1 + vat_rate/100.0) * (1 + table_rate/100.0)
                    net_excl = net / factor
                else:
                    net_excl = net
                    
                vat_amt = net_excl * (vat_rate / 100.0)
                table_amt = (net_excl + vat_amt) * (table_rate / 100.0)
                line_tax = vat_amt + table_amt
                line_total = net_excl + line_tax
                
                tax_ids = l.get("tax_ids", [])
                tax_ids_json = json.dumps(tax_ids) if tax_ids else None
                primary_tax_id = tax_ids[0] if tax_ids else None
                is_vat_inc_val = 1 if is_vat_inc else 0

                cur.execute("""
                    INSERT INTO sales_return_lines
                    (return_id, line_no, item_id, description, quantity, uom_id, unit_price,
                     discount_percent, tax_id, tax_ids_json, tax_amount,
                     line_total, total_amount, serial_nos, is_vat_inclusive)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    rid, idx, l["item_id"], l.get("description", ""),
                    l["qty"], l.get("uom_id"), l["price"],
                    l.get("disc_pct", 0), primary_tax_id, tax_ids_json, line_tax,
                    net_excl, line_total, l.get("serial_nos", ""), is_vat_inc_val,
                ))

            conn.commit()
            conn.close()

            if status == "posted":
                try:
                    post_sales_return(rid, self.company_id)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل بنجاح", parent=self)
                    self.destroy()
                    self.on_save()
                    return
                except Exception as e:
                    messagebox.showerror("خطأ في الترحيل", f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}", parent=self)
                    return

            messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)
    
    def _split_serials(self, text):
        if not text:
            return []
        for sep in [",", ";", " "]:
            text = text.replace(sep, "\n")
        return [s.strip() for s in text.split("\n") if s.strip()]


# ============================================================
# SALES RETURN LINE DIALOG (Odoo 17 — Multi-tax + VAT Inclusive)
# ============================================================
class SalesReturnLineDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_map, uom_map, tax_map,
                 on_save, edit_index=None, initial=None, source_invoice_id=None, is_from_invoice=False):
        super().__init__(parent)
        self.parent = parent
        self.company_id = company_id
        self.item_map = item_map
        self.uom_map = uom_map
        self.tax_map = tax_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}
        self.source_invoice_id = source_invoice_id
        self.is_from_invoice = is_from_invoice
        self._available_serials = []
        self._initial_serial_nos = self._split_serials(self.initial.get("serial_nos", ""))

        c = get_colors()
        self.title("تعديل بند مرتجع" if edit_index is not None else "إضافة بند مرتجع")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.65), 1050)
        h = min(int(sh * 0.92), 900)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        self._build(c)
        if initial:
            self._load_initial()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        # الصنف
        tk.Label(f, text="الصنف *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=55)
        self.item_combo.set_items([
            (info["id"], label) for label, info in self.item_map.items()
        ])
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        self.lbl_stock = tk.Label(f, text="المخزون المتاح: -", bg=c["bg"], fg=c["text_muted"],
                                   font=("Arial", 10, "italic"))
        self.lbl_stock.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=2)
        r += 1

        # الوصف
        tk.Label(f, text="الوصف:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=55, height=2)
        self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        if self.initial.get("description"):
            self.desc_text.insert("1.0", self.initial["description"])
        r += 1

        # الكمية + الوحدة
        tk.Label(f, text="الكمية *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("qty", 1)))
        qty_entry = tk.Entry(f, textvariable=self.qty_var, width=15)
        qty_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(qty_entry)
        self.qty_var.trace_add("write", lambda *a: self._on_qty_change())

        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.uom_var = tk.StringVar()
        self.uom_combo = ttk.Combobox(f, textvariable=self.uom_var,
                                       values=list(self.uom_map.keys()),
                                       width=22, state="readonly")
        self.uom_combo.grid(row=r, column=3, sticky="w", padx=5, pady=6)
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]:
                    self.uom_var.set(k)
                    break
        r += 1

        # السعر + الخصم
        tk.Label(f, text="السعر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.price_var = tk.StringVar(value=str(self.initial.get("price", 0)))
        price_entry = tk.Entry(f, textvariable=self.price_var, width=15)
        price_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(price_entry)
        self.price_var.trace_add("write", lambda *a: self._update_line_total())

        tk.Label(f, text="الخصم %:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.disc_var = tk.StringVar(value=str(self.initial.get("disc_pct", 0)))
        disc_entry = tk.Entry(f, textvariable=self.disc_var, width=15)
        disc_entry.grid(row=r, column=3, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(disc_entry)
        self.disc_var.trace_add("write", lambda *a: self._update_line_total())
        r += 1

        # Checkbox شامل الضريبة
        self.vat_inclusive_var = tk.IntVar(value=1 if self.initial.get("is_vat_inclusive") else 0)
        cb_vat = tk.Checkbutton(
            f, text="💰 السعر شامل الضريبة (VAT Inclusive)",
            variable=self.vat_inclusive_var, bg=c["bg"],
            font=("Arial", 10, "bold"),
            command=self._update_line_total,
        )
        cb_vat.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        r += 1

        # الإجمالي
        self.lbl_line_total = tk.Label(
            f, text="إجمالي السطر: 0.00", bg=c["bg"], fg=c["primary"],
            font=("Arial", 12, "bold"),
        )
        self.lbl_line_total.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=8)
        r += 1

        # الضرائب (Listbox متعدد)
        tk.Label(f, text="الضرائب (Taxes):", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="ne", padx=5, pady=6)
        tax_frame = tk.Frame(f, bg=c["bg"])
        tax_frame.grid(row=r, column=1, columnspan=3, sticky="we", padx=5, pady=6)
        self.tax_listbox = tk.Listbox(
            tax_frame, selectmode="multiple", height=4, width=55,
            exportselection=False,
        )
        self.tax_listbox.pack(anchor="w", fill="x")
        self.tax_listbox.bind("<<ListboxSelect>>", lambda e: self._update_line_total())
        self._tax_items = []
        for tax_label, tax_info in self.tax_map.items():
            display = f"{tax_info['code']} ({tax_info['rate']}%) - {tax_label}"
            self._tax_items.append((tax_info["id"], display))
            self.tax_listbox.insert("end", display)
        r += 1

        # السيريالات
        serial_header_frame = tk.Frame(f, bg=c["bg"])
        serial_header_frame.grid(row=r, column=0, columnspan=4, sticky="w", padx=5, pady=4)
        
        tk.Label(serial_header_frame, text="السيريالات:", bg=c["bg"], font=("Arial", 10, "bold")).pack(side="right", padx=5)
        
        self.requires_serial_var = tk.IntVar(value=1 if self.initial.get("requires_serial", 1) else 0)
        self.chk_serial = tk.Checkbutton(
            serial_header_frame, 
            text="يتطلب سيريال", 
            variable=self.requires_serial_var, 
            bg=c["bg"],
            font=("Arial", 10),
            command=self._on_serial_check_change
        )
        self.chk_serial.pack(side="right", padx=15)
        r += 1

        self.serial_frame = tk.Frame(f, bg=c["bg"])
        self.serial_frame.grid(row=r, column=1, columnspan=3, sticky="we", padx=5, pady=6)

        serial_top = tk.Frame(self.serial_frame, bg=c["bg"])
        serial_top.pack(anchor="w", fill="x")
        self.serial_hint = tk.Label(
            serial_top, text="اختر الصنف أولاً",
            bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9, "italic"),
        )
        self.serial_hint.pack(side="right", padx=5)

        self.serials_listbox = tk.Listbox(
            self.serial_frame, selectmode="multiple", height=6, width=55,
            exportselection=False,
        )
        self.serials_listbox.pack(anchor="w", fill="x", pady=4)
        self.serials_listbox.bind("<<ListboxSelect>>", lambda e: self._update_serials_count())

        self.lbl_serials_selected = tk.Label(
            self.serial_frame, text="سيريالات مختارة: 0",
            bg=c["bg"], fg=c["text"], font=("Arial", 10),
        )
        self.lbl_serials_selected.pack(anchor="w")
        r += 1

        # أزرار
        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=4, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_initial(self):
        if self.initial.get("item_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["item_id"]:
                    self.item_combo.set(label)
                    break
        selected_tax_ids = set(self.initial.get("tax_ids", []))
        for i, (tid, _) in enumerate(self._tax_items):
            if tid in selected_tax_ids:
                self.tax_listbox.selection_set(i)
        self._on_item_change()
        self._update_serials_count()
        self._update_line_total()

    def _on_item_change(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id:
            return
        item = None
        for info in self.item_map.values():
            if info["id"] == item_id:
                item = info
                break
        if not item:
            return
        self.lbl_stock.config(
            text=f"المخزون المتاح: {item['stock']:,.2f}",
            fg=("green" if item["stock"] > 0 else "red"),
        )
        if not self.initial.get("price"):
            self.price_var.set(str(item["price"] or 0))
        if not self.initial.get("uom_id") and item["uom_id"]:
            for k, v in self.uom_map.items():
                if v == item["uom_id"]:
                    self.uom_var.set(k)
                    break
        if not self.initial.get("description"):
            self.desc_text.delete("1.0", "end")
            self.desc_text.insert("1.0", item["name"])
        self._load_serials_for_item(item["id"], item["has_serial"])
        self._update_line_total()

    def _on_serial_check_change(self):
        self._load_serials_for_item(
            self.item_combo.get_selected_id(), 
            self.requires_serial_var.get()
        )

    def _load_serials_for_item(self, item_id, requires_serial):
        self.serials_listbox.delete(0, "end")
        self._available_serials = []

        if not requires_serial:
            self.serial_hint.config(text="⚠️ هذا السطر لا يتطلب سيريال", fg="orange")
            self.serials_listbox.config(state="disabled")
            self.lbl_serials_selected.config(text="سيريالات مختارة: 0")
            return

        self.serials_listbox.config(state="normal")
        conn = get_conn()
        cur = conn.cursor()

        initial_serials = set(self._initial_serial_nos)

        # ✅ إذا كنا في وضع الإرجاع من فاتورة، نجلب السيريالات المباعة فقط
        if self.is_from_invoice and self.source_invoice_id:
            cur.execute("""
                SELECT id, serial_no, status FROM item_serials
                WHERE company_id=? AND item_id=? AND is_deleted=0
                  AND sales_invoice_id=? AND status='sold'
                ORDER BY serial_no
            """, (self.company_id, item_id, self.source_invoice_id))
            rows = cur.fetchall()

            # احتفظ بالسيريالات الأصلية من رأس السطر
            seen = {r["serial_no"] for r in rows}
            for sn in initial_serials:
                if sn not in seen:
                    rows = list(rows) + [{"id": None, "serial_no": sn, "status": "sold"}]
        else:
            # إرجاع مباشر (بدون فاتورة): نجلب السيريالات المباعة للصنف (لأن العميل أعادها)
            cur.execute("""
                SELECT id, serial_no, status FROM item_serials
                WHERE company_id=? AND item_id=? AND is_deleted=0
                  AND status='sold'
                ORDER BY serial_no
            """, (self.company_id, item_id))
            rows = cur.fetchall()

        conn.close()

        if not rows:
            self.serial_hint.config(text="⚠️ لا توجد سيريالات مباعة لهذا الصنف", fg="red")
            return

        available_cnt = len(rows)
        msg = "من الفاتورة" if self.is_from_invoice and self.source_invoice_id else "من المخزون (مباع)"
        self.serial_hint.config(text=f"✅ {available_cnt} سيريال ({msg})", fg="green")

        for r in rows:
            display = f"{r['serial_no']} [{r['status']}]"
            self._available_serials.append({"id": r["id"], "serial_no": r["serial_no"], "status": r["status"]})
            self.serials_listbox.insert("end", display)

        self.update_idletasks()
        for i, ser in enumerate(self._available_serials):
            if ser["serial_no"] in initial_serials:
                self.serials_listbox.selection_set(i)
        self._update_serials_count()

    def _on_qty_change(self):
        self._update_line_total()

    def _update_line_total(self):
        qty = self._safe_float(self.qty_var.get())
        price = self._safe_float(self.price_var.get())
        disc_pct = self._safe_float(self.disc_var.get())
        base = qty * price
        disc = base * (disc_pct / 100.0)
        net = base - disc

        selected_taxes = []
        for idx in self.tax_listbox.curselection():
            tid = self._tax_items[idx][0]
            for k, v in self.tax_map.items():
                if v["id"] == tid:
                    selected_taxes.append(v)
                    break

        total_tax = 0.0
        if self.vat_inclusive_var.get() and selected_taxes:
            total_rate = sum(t["rate"] for t in selected_taxes)
            if total_rate > 0:
                net_excl = net / (1 + total_rate / 100.0)
                total_tax = net - net_excl
                net = net_excl
        else:
            for t in selected_taxes:
                total_tax += net * (t["rate"] / 100.0)

        total = net + total_tax
        self.lbl_line_total.config(
            text=f"إجمالي السطر: {total:,.2f} (صافي: {net:,.2f} + ضريبة: {total_tax:,.2f})"
        )

    def _update_serials_count(self):
        n = len(self.serials_listbox.curselection())
        qty = int(self._safe_float(self.qty_var.get()))
        color = "green" if n == qty else ("red" if n > 0 else "gray")
        self.lbl_serials_selected.config(
            text=f"سيريالات مختارة: {n} / الكمية: {qty}",
            fg=color,
        )

    def _safe_float(self, text):
        try:
            return float(str(text).replace(",", "") or 0)
        except Exception:
            return 0.0

    def _split_serials(self, text):
        if not text:
            return []
        for sep in [",", ";", " "]:
            text = text.replace(sep, "\n")
        return [s.strip() for s in text.split("\n") if s.strip()]

    def _save(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id:
            messagebox.showwarning("تنبيه", "اختر صنفاً صحيحاً", parent=self)
            return
        item = None
        for info in self.item_map.values():
            if info["id"] == item_id:
                item = info
                break
        if not item:
            messagebox.showwarning("تنبيه", "اختر صنفاً صحيحاً", parent=self)
            return

        qty = self._safe_float(self.qty_var.get())
        price = self._safe_float(self.price_var.get())
        disc_pct = self._safe_float(self.disc_var.get())

        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية يجب أن تكون > 0", parent=self)
            return

        serial_nos = ""
        requires_serial = 1 if self.requires_serial_var.get() else 0
        
        if requires_serial:
            selected_idxs = self.serials_listbox.curselection()
            if len(selected_idxs) != int(qty):
                messagebox.showwarning(
                    "تنبيه",
                    f"يجب اختيار {int(qty)} سيريال (المختار: {len(selected_idxs)})",
                    parent=self,
                )
                return
            serial_nos = "\n".join(
                self._available_serials[i]["serial_no"] for i in selected_idxs
            )

        selected_tax_ids = [self._tax_items[idx][0] for idx in self.tax_listbox.curselection()]
        tax_ids_json = json.dumps(selected_tax_ids) if selected_tax_ids else None

        uom_id = self.uom_map.get(self.uom_var.get())
        description = self.desc_text.get("1.0", "end").strip()
        is_vat_inclusive = 1 if self.vat_inclusive_var.get() else 0

        line_data = {
            "item_id": item["id"],
            "code": item["code"],
            "name": item["name"],
            "description": description,
            "has_serial": item["has_serial"],
            "requires_serial": requires_serial,
            "qty": qty,
            "uom_id": uom_id,
            "price": price,
            "disc_pct": disc_pct,
            "tax_ids": selected_tax_ids,
            "tax_ids_json": tax_ids_json,
            "serial_nos": serial_nos,
            "is_vat_inclusive": is_vat_inclusive,
            "from_invoice": self.is_from_invoice,
            "source_invoice_id": self.source_invoice_id,
        }
        self.on_save(line_data, self.edit_index)
        self.destroy()


# [LOCALIZE_v2]
