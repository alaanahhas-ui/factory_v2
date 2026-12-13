# -*- coding: utf-8 -*-
"""
Factory v3 — Sales Invoices Module (v6.6 — Clean & Organized)
====================================================
فواتير البيع — نسخة من Odoo 17 `account.move` (نوع out_invoice).
- ترجمة الحقول.
- استرجاع إذن التسليم.
- توازن القيد مع WH.
"""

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
from core.accounting_engine import post_sales_invoice, _calculate_line_taxes, _load_taxes


# ============================================================
# CONSTANTS
# ============================================================
STATUS_LABELS = {
    "draft": "مسودة",
    "posted": "مرحّلة",
    "cancelled": "ملغاة",
    "reversed": "معكوسة",
}

PAYMENT_STATE_LABELS = {
    "not_paid": "غير مدفوعة",
    "partial": "مدفوعة جزئياً",
    "paid": "مدفوعة",
    "in_payment": "قيد السداد",
}

MOVE_TYPE_LABELS = {
    "out_invoice": "فاتورة بيع",
    "out_refund": "مرتجع بيع",
    "out_receipt": "إيصال",
}


# ============================================================
# MAIN MODULE
# ============================================================
class SalesInvoicesModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        SalesInvoicesTab(self.app, self.company_id, parent).build()


# ============================================================
# TAB: SALES INVOICES LIST
# ============================================================
class SalesInvoicesTab:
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
            self.parent, "🧾 فواتير البيع",
            self._refresh, self._add, self._edit, self._delete,
            self._print, self._post, self._on_search,
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = (
            "م", "رقم الفاتورة", "التاريخ", "الاستحقاق",
            "العميل", "الإجمالي", "المدفوع", "المتبقي",
            "الحالة", "الدفع",
        )
        widths = [50, 120, 100, 100, 200, 110, 100, 100, 90, 90]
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
            SELECT si.id, si.invoice_no, si.invoice_date, si.due_date,
                   si.total_after_tax, si.paid_amount, si.remaining_amount,
                   si.status, si.payment_state,
                   p.name AS partner_name
            FROM sales_invoices si
            LEFT JOIN partners p ON si.partner_id = p.id
            WHERE si.company_id=? AND si.is_deleted=0
            ORDER BY si.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} فاتورة")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["invoice_no"] or "",
                row["invoice_date"] or "", row["due_date"] or "-",
                row["partner_name"] or "-",
                f"{row['total_after_tax'] or 0:,.2f}",
                f"{row['paid_amount'] or 0:,.2f}",
                f"{row['remaining_amount'] or 0:,.2f}",
                STATUS_LABELS.get(row["status"], row["status"]),
                PAYMENT_STATE_LABELS.get(row["payment_state"], row["payment_state"]),
            ))

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["invoice_no"]).lower()
            or v in str(r["partner_name"] or "").lower()
            or v in str(r["invoice_date"]).lower()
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
        cur.execute("SELECT status FROM sales_invoices WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        SalesInvoiceDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        read_only = False
        if status in ("posted", "cancelled", "reversed"):
            read_only = True
            messagebox.showinfo(
                "مراجعة فقط",
                "هذه الفاتورة مرحّلة. سيتم فتحها للقراءة فقط.",
                parent=self.app,
            )
        SalesInvoiceDialog(self.app, self.company_id, self._refresh, invoice_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status in ("posted", "cancelled", "reversed"):
            messagebox.showwarning("تنبيه", "لا يمكن حذف فاتورة مرحّلة", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الفاتورة؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("SELECT receipt_id FROM sales_invoices WHERE id=?", (iid,))
            r = cur.fetchone()
            if r and r["receipt_id"]:
                cur.execute("UPDATE receipt_notes SET status='posted' WHERE id=?", (r["receipt_id"],))
            cur.execute(
                "UPDATE sales_invoices SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?",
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
            messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status == "posted":
            messagebox.showinfo("تنبيه", "الفاتورة مرحّلة بالفعل", parent=self.app)
            return
        if status in ("cancelled", "reversed"):
            messagebox.showwarning("تنبيه", "لا يمكن ترحيل فاتورة ملغاة", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "ترحيل الفاتورة محاسبياً؟", parent=self.app):
            return
        try:
            post_sales_invoice(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

    def _print(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
            return
        try:
            from printing.sales_invoice_pdf import preview_sales_invoice
            preview_sales_invoice(iid, self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)


# ============================================================
# SALES INVOICE DIALOG
# ============================================================
class SalesInvoiceDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, invoice_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        
        self._analytic_map = {"": None}
        try:
            from core.db import get_conn
            _conn = get_conn(); _cur = _conn.cursor()
            _cur.execute("SELECT id, name FROM analytic_accounts WHERE company_id=1 AND is_deleted=0")
            for _r in _cur.fetchall(): self._analytic_map[_r["name"]] = _r["id"]
            _conn.close()
            self.analytic_combo["values"] = list(self._analytic_map.keys())
        except Exception: pass
        self.invoice_id = invoice_id
        self.read_only = read_only
        self.lines = []

        # Lookup maps
        self._cust_map = {}
        self._wh_map = {}
        self._rep_map = {}
        self._item_map = {}
        self._uom_map = {}
        self._tax_map = {}
        self._term_map = {}
        self._journal_map = {}
        self._fpos_map = {}
        self._incoterm_map = {}
        self._receipt_map = {}
        self._current_receipt_id = None
        self._customer_pricelist_id = None

        c = get_colors()
        self.title("تعديل فاتورة بيع" if invoice_id else "فاتورة بيع جديدة")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.92), 1600)
        h = min(int(sh * 0.88), 1000)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.configure(bg=c["bg"])
        self.transient(app)

        self._build(c)
        self._load_data()
        if invoice_id:
            self._load_invoice(invoice_id)
        else:
            self._init_new()


    def _fetch_exchange_rate(self):
        curr = self.currency_var.get()
        date = self.date_var.get()
        if curr == "EGP":
            self.exchange_rate_var.set("1.0")
            return
        try:
            from core.db import get_conn
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT rate FROM currencies_rate cr
                JOIN currencies c ON cr.currency_id = c.id
                WHERE cr.company_id=? AND c.code=? AND cr.rate_date <= ?
                ORDER BY cr.rate_date DESC LIMIT 1
            """, (self.company_id, curr, date))
            r = cur.fetchone()
            conn.close()
            if r:
                self.exchange_rate_var.set(str(r["rate"]))
            else:
                import tkinter.messagebox as mb
                mb.showwarning("تنبيه", f"لم يتم العثور على سعر صرف لـ {curr} في تاريخ {date}. يرجى إضافته من الإعدادات.", parent=self)
        except Exception as e:
            print("Error fetching rate:", e)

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
        if self.invoice_id:
            try:
                make_button(btn_frame, "💰 Register Payment", self._action_register_payment, "info", 18).pack(side="left", padx=10)
            except Exception as _e_btn:
                print(f"[!] Register Payment button failed: {_e_btn}")
            make_button(btn_frame, "🗑️ حذف", self._action_delete, "danger", 14).pack(side="left", padx=10)
        make_button(btn_frame, "✖️ إغلاق", self.destroy, "danger", 12).pack(side="right", padx=10)

        # Main area
        main = tk.Frame(self, bg=c["bg"])
        main.pack(fill="both", expand=True, padx=10, pady=5)

        # Smart Buttons
        smart_bar = tk.Frame(main, bg=c["bg"])
        smart_bar.pack(fill="x", padx=10, pady=5)

        self.lbl_payments_count = tk.Label(
            smart_bar, text="💰 Payments: 0",
            bg=c["bg"], fg=c["info"], font=("Arial", 10, "bold"),
        )
        self.lbl_payments_count.pack(side="right", padx=15)

        self.lbl_credit_notes = tk.Label(
            smart_bar, text="↩️ Credits: 0",
            bg=c["bg"], fg=c["warning"], font=("Arial", 10, "bold"),
        )
        self.lbl_credit_notes.pack(side="right", padx=15)

        # Header
        hf = tk.LabelFrame(main, text=" بيانات الفاتورة ", bg=c["bg"], fg=c["primary"], padx=10, pady=8)
        hf.pack(fill="x", padx=10, pady=5)

        # Row 0: Customer + Invoice No + Journal
        tk.Label(hf, text="العميل *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.cust_combo = SearchableCombobox(hf, width=32)
        self.cust_combo.grid(row=0, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        self.cust_combo.bind("<<ComboboxSelected>>", lambda e: self._on_customer_change())

        tk.Label(hf, text="رقم الفاتورة:", bg=c["bg"]).grid(row=0, column=4, sticky="e", padx=5, pady=4)
        self.inv_no_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.inv_no_var, width=18, state="readonly").grid(row=0, column=5, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="اليومية *:", bg=c["bg"]).grid(row=0, column=6, sticky="e", padx=5, pady=4)
        self.journal_var = tk.StringVar()
        self.journal_combo = ttk.Combobox(hf, textvariable=self.journal_var, state="readonly", width=20)
        self.journal_combo.grid(row=0, column=7, sticky="w", padx=5, pady=4)

        # Row 1: Invoice Date + Due Date + Currency
        tk.Label(hf, text="تاريخ الفاتورة *:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        date_entry = tk.Entry(hf, textvariable=self.date_var, width=18)
        date_entry.grid(row=1, column=1, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(date_entry)

        tk.Label(hf, text="تاريخ الاستحقاق:", bg=c["bg"]).grid(row=1, column=2, sticky="e", padx=5, pady=4)
        self.due_date_var = tk.StringVar(value=(datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d"))
        due_entry = tk.Entry(hf, textvariable=self.due_date_var, width=18)
        due_entry.grid(row=1, column=3, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(due_entry)

        tk.Label(hf, text="العملة:", bg=c["bg"]).grid(row=1, column=4, sticky="e", padx=5, pady=4)
        self.currency_var = tk.StringVar(value="EGP")
        self.curr_combo = ttk.Combobox(hf, textvariable=self.currency_var, values=["EGP", "USD", "EUR"], state="readonly", width=15)
        self.curr_combo.grid(row=1, column=5, sticky="w", padx=5, pady=4)
        self.curr_combo.bind("<<ComboboxSelected>>", lambda e: self._fetch_exchange_rate())
        
        tk.Label(hf, text="سعر الصرف:", bg=c["bg"]).grid(row=3, column=6, sticky="e", padx=5, pady=4)
        self.exchange_rate_var = tk.StringVar(value="1.0")
        tk.Entry(hf, textvariable=self.exchange_rate_var, width=10).grid(row=3, column=7, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المخزن *:", bg=c["bg"]).grid(row=1, column=6, sticky="e", padx=5, pady=4)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(hf, textvariable=self.wh_var, state="readonly", width=20)
        self.wh_combo.grid(row=1, column=7, sticky="w", padx=5, pady=4)

        # Row 2: Fiscal Position + Salesperson + Move Type
        self.fpos_var = tk.StringVar()
        self.fpos_combo = ttk.Combobox(hf, textvariable=self.fpos_var, state="readonly", width=28)
        self.fpos_combo.grid(row=2, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        self.fpos_combo.grid_remove()
        self.fpos_combo.bind("<<ComboboxSelected>>", lambda e: self._on_fpos_change())

        tk.Label(hf, text="المندوب:", bg=c["bg"]).grid(row=2, column=3, sticky="e", padx=5, pady=4)
        self.rep_var = tk.StringVar()
        self.rep_combo = ttk.Combobox(hf, textvariable=self.rep_var, state="readonly", width=18)
        self.rep_combo.grid(row=2, column=4, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="النوع:", bg=c["bg"]).grid(row=2, column=5, sticky="e", padx=5, pady=4)
        self.move_type_var = tk.StringVar(value="فاتورة بيع")
        ttk.Combobox(
            hf, textvariable=self.move_type_var,
            values=["فاتورة بيع", "مرتجع بيع"],
            state="readonly", width=15,
        ).grid(row=2, column=6, columnspan=2, sticky="w", padx=5, pady=4)

        # Row 3: Payment Type + Payment Ref + Invoice Origin
        tk.Label(hf, text="طريقة الدفع:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=4)
        self.pay_type_var = tk.StringVar(value="credit")
        p_frame = tk.Frame(hf, bg=c["bg"])
        p_frame.grid(row=3, column=1, sticky="w", padx=5, pady=4)
        tk.Radiobutton(p_frame, text="نقدي (Cash)", variable=self.pay_type_var, value="cash", bg=c["bg"]).pack(side="right", padx=5)
        tk.Radiobutton(p_frame, text="آجل (Credit)", variable=self.pay_type_var, value="credit", bg=c["bg"]).pack(side="right", padx=5)

        tk.Label(hf, text="مرجع الدفع:", bg=c["bg"]).grid(row=3, column=2, sticky="e", padx=5, pady=4)
        self.payment_ref_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.payment_ref_var, width=18).grid(row=3, column=3, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المصدر:", bg=c["bg"]).grid(row=3, column=4, sticky="e", padx=5, pady=4)
        self.origin_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.origin_var, width=15).grid(row=3, column=5, columnspan=2, sticky="w", padx=5, pady=4)

        # Row 4: Incoterm + Receipt
        tk.Label(hf, text="شرط التسليم (Incoterm):", bg=c["bg"]).grid(row=4, column=0, sticky="e", padx=5, pady=4)
        self.incoterm_var = tk.StringVar()
        self.incoterm_combo = ttk.Combobox(hf, textvariable=self.incoterm_var, state="readonly", width=18)
        self.incoterm_combo.grid(row=4, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="إذن التسليم:", bg=c["bg"]).grid(row=4, column=2, sticky="e", padx=5, pady=4)
        self.receipt_var = tk.StringVar()
        self.receipt_combo = ttk.Combobox(hf, textvariable=self.receipt_var, state="readonly", width=25)
        self.receipt_combo.grid(row=4, column=3, columnspan=2, sticky="w", padx=5, pady=4)
        self.receipt_combo.bind("<<ComboboxSelected>>", lambda e: self._on_receipt_change())

        # Toolbar + Tree
        tb = tk.Frame(main, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=5)
        tk.Label(tb, text="بنود الفاتورة", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(side="right", padx=5)
        self.btn_add_line = make_button(tb, "➕ إضافة صنف", self._add_line, "success", 14)
        self.btn_add_line.pack(side="left", padx=3)
        self.btn_edit_line = make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12)
        self.btn_edit_line.pack(side="left", padx=3)
        self.btn_delete_line = make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12)
        self.btn_delete_line.pack(side="left", padx=3)

        tree_frame = tk.Frame(main, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الصنف", "الوصف", "الكمية", "الوحدة", "السعر", "الخصم %", "الضرائب", "المجموع")
        widths = [35, 180, 160, 70, 70, 100, 70, 180, 120]
        self.tree = make_tree(tree_frame, cols, widths, 6)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_line())

        # Bottom Tabs
        bottom_nb = ttk.Notebook(main)
        bottom_nb.pack(fill="both", expand=True, padx=10, pady=5)

        # Tab 1: Tax Totals
        tax_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(tax_tab, text="📊 إجماليات الضرائب")

        tax_tree_frame = tk.Frame(tax_tab, bg=c["bg"])
        tax_tree_frame.pack(fill="both", expand=True, padx=5, pady=5)
        tax_cols = ("#", "الضريبة", "النوع", "النسبة", "الأساس", "المبلغ")
        tax_widths = [35, 250, 100, 80, 130, 130]
        self.tax_tree = make_tree(tax_tree_frame, tax_cols, tax_widths, 5)
        self.tax_tree.pack(fill="both", expand=True, side="right")

        # Tab 2: Journal Items
        ji_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(ji_tab, text="📋 القيود المحاسبية")

        ji_tree_frame = tk.Frame(ji_tab, bg=c["bg"])
        ji_tree_frame.pack(fill="both", expand=True, padx=5, pady=5)
        ji_cols = ("#", "الحساب", "الشريك", "مدين", "دائن", "البيان")
        ji_widths = [35, 250, 180, 110, 110, 200]
        self.ji_tree = make_tree(ji_tree_frame, ji_cols, ji_widths, 5)
        self.ji_tree.pack(fill="both", expand=True, side="right")

        # Tab 3: Other Info
        oi_tab = tk.Frame(bottom_nb, bg=c["bg"])
        bottom_nb.add(oi_tab, text="📝 معلومات أخرى")
        oi_frame = tk.Frame(oi_tab, bg=c["bg"])
        oi_frame.pack(fill="both", expand=True, padx=10, pady=10)

        tk.Label(oi_frame, text="ملاحظات داخلية:", bg=c["bg"]).pack(anchor="e", pady=3)
        self.narration_text = tk.Text(oi_frame, width=90, height=4)
        self.narration_text.pack(anchor="e", pady=3)

        # Totals
        totals_frame = tk.Frame(main, bg=c["bg"])
        totals_frame.pack(fill="x", padx=10, pady=5)

        tf = tk.LabelFrame(totals_frame, text=" الإجماليات ", bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        tf.pack(side="right", fill="both", expand=True, padx=5)

        left_tf = tk.Frame(tf, bg=c["bg"])
        left_tf.pack(side="right", fill="x", expand=True)
        self.lbl_untaxed = tk.Label(left_tf, text="المبلغ قبل الضريبة: 0.00", bg=c["bg"], anchor="e")
        self.lbl_untaxed.pack(fill="x", pady=1)
        self.lbl_tax = tk.Label(left_tf, text="إجمالي الضرائب: 0.00", bg=c["bg"], anchor="e")
        self.lbl_tax.pack(fill="x", pady=1)
        self.lbl_total = tk.Label(
            left_tf, text="الإجمالي: 0.00", bg=c["bg"],
            font=("Arial", 14, "bold"), fg=c["primary"], anchor="e",
        )
        self.lbl_total.pack(fill="x", pady=4)

        right_tf = tk.Frame(tf, bg=c["bg"])
        right_tf.pack(side="left", padx=20)
        
        row_disc = tk.Frame(right_tf, bg=c["bg"]); row_disc.pack(anchor="e", pady=2)
        tk.Label(row_disc, text="خصم إضافي:", bg=c["bg"], font=("Arial", 10)).pack(side="right", padx=5)
        self.global_disc_var = tk.StringVar(value=str(getattr(self, 'global_disc_val', 0)))
        disc_entry = tk.Entry(row_disc, textvariable=self.global_disc_var, width=12, font=("Arial", 10))
        disc_entry.pack(side="right")
        disc_entry.bind("<KeyRelease>", lambda e: self._calc())
        self.global_disc_var.trace_add("write", lambda *a: self._calc())
        
        tk.Label(right_tf, text="المدفوع:", bg=c["bg"]).pack(anchor="e")
        self.paid_var = tk.StringVar(value="0")
        paid_entry = tk.Entry(right_tf, textvariable=self.paid_var, width=15)
        paid_entry.pack(anchor="e", pady=2)
        paid_entry.bind("<KeyRelease>", lambda e: self._calc())
        self.lbl_due = tk.Label(
            right_tf, text="المبلغ المستحق: 0.00", bg=c["bg"],
            fg=c["danger"], font=("Arial", 12, "bold"),
        )
        self.lbl_due.pack(anchor="e", pady=4)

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
            WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name
        """, (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        self.wh_combo["values"] = list(self._wh_map.keys())
        if self._wh_map:
            # Smart Default: Pick Finished Goods
            default_wh = list(self._wh_map.keys())[0]
            for name in self._wh_map.keys():
                if "تام" in name or "finished" in name.lower():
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

        # Payment terms
        cur.execute("""
            SELECT id, name FROM payment_terms
            WHERE company_id=? AND is_deleted=0 ORDER BY id
        """, (self.company_id,))
        self._term_map = {r["name"]: r["id"] for r in cur.fetchall()}

        # Journals
        cur.execute("""
            SELECT id, code, name FROM journals
            WHERE company_id=? AND is_deleted=0
              AND journal_type IN ('sale', 'general') ORDER BY code
        """, (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.journal_combo["values"] = list(self._journal_map.keys())
        if self._journal_map:
            _first = list(self._journal_map.keys())[0]
            for _k in self._journal_map.keys():
                if "SAL" in _k:
                    _first = _k
                    break
            self.journal_combo.set(_first)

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

        # Incoterms
        try:
            cur.execute("SELECT id, code, name FROM incoterms WHERE is_deleted=0 ORDER BY id")
            self._incoterm_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        except Exception:
            self._incoterm_map = {}
        self.incoterm_combo["values"] = [""] + list(self._incoterm_map.keys())

        conn.close()

    def _init_new(self):
        try:
            self.inv_no_var.set(generate_code_safe("sales_invoices", "SINV-", self.company_id, pad=4))
        except Exception:
            self.inv_no_var.set(f"SINV-{datetime.now().strftime('%Y%m%d%H%M%S')}")
        self._calc()

    def _on_customer_change(self):
        """يحمّل أذون التسليم المرحلة للعميل (غير المرتبطة بفاتورة)"""
        cid = self.cust_combo.get_selected_id()
        if not cid:
            self._customer_pricelist_id = None
            return
        conn = get_conn()
        cur = conn.cursor()
        
        # Fetch Pricelist ID
        cur.execute("SELECT pricelist_id FROM partners WHERE id=?", (cid,))
        _p_row = cur.fetchone()
        self._customer_pricelist_id = _p_row["pricelist_id"] if _p_row else None
        cur.execute("""
            SELECT id, note_no, note_date, status
            FROM receipt_notes
            WHERE company_id=? AND partner_id=? AND is_deleted=0
              AND status = 'posted'
              AND NOT EXISTS (
                  SELECT 1 FROM sales_invoices si
                  WHERE si.receipt_id = receipt_notes.id
                    AND si.is_deleted = 0
                    AND si.status IN ('posted', 'draft')
                    AND si.id != ?
              )
            ORDER BY id DESC
        """, (self.company_id, cid, self.invoice_id or -1))
        self._receipt_map = {"": None}
        for r in cur.fetchall():
            status_ar = {"draft": "مسودة", "posted": "مرحّل"}.get(r["status"], r["status"])
            label = f"{r['note_no']} ({r['note_date']}) - {status_ar}"
            self._receipt_map[label] = r["id"]
        conn.close()
        self.receipt_combo["values"] = list(self._receipt_map.keys())
        self.receipt_var.set("")

    def _load_receipts_for_customer(self, customer_id):
        """تحميل أذون التسليم للعميل — يشمل الإذن المرتبط بالفاتورة الحالية."""
        if not customer_id:
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, note_no, note_date, status
            FROM receipt_notes
            WHERE company_id=? AND partner_id=? AND is_deleted=0
              AND status IN ('posted', 'invoiced')
              AND (
                  NOT EXISTS (
                      SELECT 1 FROM sales_invoices si
                      WHERE si.receipt_id = receipt_notes.id
                        AND si.is_deleted = 0
                        AND si.status IN ('posted', 'draft')
                        AND si.id != ?
                  )
              )
            ORDER BY id DESC
        """, (self.company_id, customer_id, self.invoice_id or -1))
        rows = cur.fetchall()
        self._receipt_map = {"": None}
        for r in rows:
            status_ar = {"draft": "مسودة", "posted": "مرحّل", "invoiced": "مفوتر"}.get(r["status"], r["status"])
            label = f"{r['note_no']} ({r['note_date']}) - {status_ar}"
            self._receipt_map[label] = r["id"]
        conn.close()
        self.receipt_combo["values"] = list(self._receipt_map.keys())
        self.receipt_var.set("")

        # حدد الإذن الحالي للفاتورة (إن وُجد)
        if getattr(self, "_current_receipt_id", None):
            for label, rid in self._receipt_map.items():
                if rid == self._current_receipt_id:
                    self.receipt_var.set(label)
                    break

    def _on_receipt_change(self):
        label = self.receipt_combo.get()
        rid = self._receipt_map.get(label)
        if not rid:
            self._lock_fields_from_receipt(False)
            return
        if self.lines:
            if not messagebox.askyesno(
                "تأكيد", "استيراد السطور من إذن التسليم؟\nسيتم استبدال السطور الحالية.",
                parent=self,
            ):
                self.receipt_var.set("")
                return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT rnl.item_id, rnl.quantity, rnl.unit_price, rnl.serial_nos,
                   i.code, i.name, i.uom_id, i.price AS default_price, i.tax_id
            FROM receipt_note_lines rnl
            JOIN items i ON rnl.item_id = i.id
            WHERE rnl.note_id = ?
            ORDER BY rnl.line_no
        """, (rid,))
        self.lines = []
        for r in cur.fetchall():
            tax_ids = [r["tax_id"]] if r["tax_id"] else []
            self.lines.append({
                "item_id": r["item_id"],
                "code": r["code"],
                "name": r["name"],
                "description": "",
                "qty": float(r["quantity"] or 0),
                "uom_id": r["uom_id"],
                "price": float(r["unit_price"] or r["default_price"] or 0),
                "disc_pct": 0,
                "tax_ids": tax_ids,
                "tax_ids_json": json.dumps(tax_ids),
                "serial_nos": r["serial_nos"] or "",
                "is_vat_inclusive": 0,
            })
        conn.close()
        self._render_lines()
        self._calc()

    def _lock_fields_from_receipt(self, locked):
        """قفل/فتح الحقول عند الارتباط بإذن تسليم"""
        try:
            self.cust_combo.configure(state="disabled" if locked else "normal")
        except Exception:
            pass
        try:
            self.wh_combo.configure(state="disabled" if locked else "readonly")
        except Exception:
            pass
        for btn_attr in ("btn_add_line", "btn_edit_line", "btn_delete_line"):
            try:
                btn = getattr(self, btn_attr, None)
                if btn is not None:
                    btn.configure(state="disabled" if locked else "normal")
            except Exception:
                pass

    def _on_fpos_change(self):
        fpos_name = self.fpos_var.get()
        if not fpos_name:
            return

    def _load_invoice(self, iid):
        try:
            self._load_invoice_impl(iid)
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ في تحميل الفاتورة",
                f"فشل تحميل الفاتورة:\n{e}",
                parent=self,
            )

    def _load_invoice_impl(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM sales_invoices WHERE id=?", (iid,))
        inv = cur.fetchone()
        if not inv:
            conn.close()
            self.destroy()
            return

        self.inv_no_var.set(inv["invoice_no"] or "")
        self.date_var.set(inv["invoice_date"] or "")
        self.due_date_var.set(inv["due_date"] or "")
        self.pay_type_var.set(inv["payment_type"] or "cash")
        self.origin_var.set(inv["origin"] or "")
        self.payment_ref_var.set(inv["payment_method"] or "")
        self.currency_var.set(inv["currency"] or "EGP")
        self.exchange_rate_var.set(str(inv["exchange_rate"] or 1.0))

        # تحديد العميل أولاً
        if inv["partner_id"]:
            self.cust_combo.set_selected_id(inv["partner_id"])
            # تحميل أذون التسليم بناءً على partner_id مباشرة
            self._load_receipts_for_customer(inv["partner_id"])

        # تعبئة المخزن
        for k, v in self._wh_map.items():
            if v == inv["warehouse_id"]:
                self.wh_var.set(k)
                break

        if inv["sales_rep_id"]:
            for k, v in self._rep_map.items():
                if v == inv["sales_rep_id"]:
                    self.rep_var.set(k)
                    break

        if inv["journal_id"]:
            for k, v in self._journal_map.items():
                if v == inv["journal_id"]:
                    self.journal_var.set(k)
                    break

        if "fiscal_position_id" in inv.keys() and inv["fiscal_position_id"]:
            for k, v in self._fpos_map.items():
                if v == inv["fiscal_position_id"]:
                    self.fpos_var.set(k)
                    break

        self.paid_var.set(str(inv["paid_amount"] or 0))
        self.global_disc_var.set(str(inv["global_discount"] or 0) if "global_discount" in inv.keys() else "0")

        # تحديد إذن التسليم المرتبط بالفاتورة
        if inv["receipt_id"]:
            self._current_receipt_id = inv["receipt_id"]
            # تحديد الإذن في القائمة
            for label, rid in self._receipt_map.items():
                if rid == inv["receipt_id"]:
                    self.receipt_var.set(label)
                    break

        cur.execute("""
            SELECT sil.*, i.code AS item_code, i.name AS item_name
            FROM sales_invoice_lines sil
            JOIN items i ON sil.item_id = i.id
            WHERE sil.invoice_id=?
            ORDER BY sil.line_no
        """, (iid,))
        self.lines = []
        for row in cur.fetchall():
            tax_ids = []
            if "tax_ids_json" in row.keys() and row["tax_ids_json"]:
                try:
                    tax_ids = json.loads(row["tax_ids_json"])
                except Exception:
                    tax_ids = []
            elif row["tax_id"]:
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
                "from_receipt": bool(row["serial_nos"]) if "serial_nos" in row.keys() else False,
            })

        conn.close()

        self._render_lines()
        self._calc()
        self._load_journal_items(iid)
        self._update_smart_buttons(iid)

    def _load_journal_items(self, iid):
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
            WHERE je.source_type='sales_invoice' AND je.source_id=?
        """, (iid,))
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

    def _update_smart_buttons(self, iid):
        if not iid:
            self.lbl_payments_count.config(text="💰 Payments: 0")
            self.lbl_credit_notes.config(text="↩️ Credits: 0")
            return
        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT COUNT(*) AS cnt FROM collections
            WHERE invoice_id=? AND status='posted' AND is_deleted=0
        """, (iid,))
        pay_cnt = cur.fetchone()["cnt"]
        self.lbl_payments_count.config(text=f"💰 Payments: {pay_cnt}")

        cur.execute("""
            SELECT COUNT(*) AS cnt FROM sales_returns
            WHERE invoice_id=? AND status='posted' AND is_deleted=0
        """, (iid,))
        ret_cnt = cur.fetchone()["cnt"]
        self.lbl_credit_notes.config(text=f"↩️ Credits: {ret_cnt}")

        conn.close()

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
        base = line["qty"] * line["price"]
        disc_pct = line.get("disc_pct", 0)
        disc = base * (disc_pct / 100.0)
        return base - disc

    def _add_line(self):
        has_del = bool(self.receipt_var.get()) # لو فيه إذن تسليم مختار
        InvoiceLineDialog(
            self, self.company_id,
            self._item_map, self._uom_map, self._tax_map,
            self._on_line_saved,
            pricelist_id=self._customer_pricelist_id,
            has_delivery=has_del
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
            has_del = bool(self.receipt_var.get())
            InvoiceLineDialog(
                self, self.company_id,
                self._item_map, self._uom_map, self._tax_map,
                self._on_line_saved,
                edit_index=idx, initial=self.lines[idx],
                pricelist_id=self._customer_pricelist_id,
                has_delivery=has_del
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

    def _calc(self):
        untaxed = 0.0
        total_tax = 0.0
        tax_breakdown = {}

        # Fetch all taxes from DB once to save time
        conn = get_conn()
        cur = conn.cursor()
        
        for l in self.lines:
            line_dict = {
                "quantity": l["qty"],
                "unit_price": l["price"],
                "discount_percent": l.get("disc_pct", 0),
                "is_vat_inclusive": l.get("is_vat_inclusive", 0),
            }
            tax_ids = l.get("tax_ids", [])
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(line_dict, taxes)
            
            untaxed += calc["base_amount"]
            total_tax += calc["total_tax"]
            
            # Format breakdown for UI
            for br in calc["breakdown"]:
                tid = br["tax_id"]
                if tid not in tax_breakdown:
                    tax_breakdown[tid] = {"name": br["code"], "type": br["type"], "rate": br["rate"], "base": 0.0, "amount": 0.0}
                tax_breakdown[tid]["base"] += br["base"]
                tax_breakdown[tid]["amount"] += br["amount"]
                
        conn.close()

        total_wh = sum(v["amount"] for k, v in tax_breakdown.items() if v["type"] in ("withholding", "income"))
        total = untaxed + total_tax - total_wh
        
        try:
            g_disc = float(self.global_disc_var.get() or 0)
        except ValueError:
            g_disc = 0.0
            
        total = total - g_disc
        
        try:
            paid = float(self.paid_var.get() or 0)
        except ValueError:
            paid = 0.0
        due = total - paid

        self.lbl_untaxed.config(text=f"المبلغ قبل الضريبة: {untaxed:,.2f}")
        self.lbl_tax.config(text=f"إجمالي الضرائب: {total_tax:,.2f}")
        self.lbl_total.config(text=f"الإجمالي: {total:,.2f}")
        self.lbl_due.config(text=f"المبلغ المستحق: {due:,.2f}")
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

    def _action_register_payment(self):
        """فتح CollectionDialog مع تعبئة مسبقة"""
        if not self.invoice_id:
            messagebox.showinfo("تنبيه", "احفظ الفاتورة أولاً", parent=self)
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT status, partner_id, total_after_tax, paid_amount, "
            "remaining_amount FROM sales_invoices WHERE id=?",
            (self.invoice_id,)
        )
        row = cur.fetchone()
        conn.close()
        if not row:
            return
        if row["status"] != "posted":
            messagebox.showinfo("تنبيه", "الفاتورة يجب أن تكون مرحّلة أولاً", parent=self)
            return
        if (row["remaining_amount"] or 0) <= 0.01:
            messagebox.showinfo("تنبيه", "الفاتورة مدفوعة بالكامل", parent=self)
            return
        try:
            from modules.collections import CollectionDialog
            dlg = CollectionDialog(self.app, self.company_id, self.on_save)
            dlg.cust_combo.set_selected_id(row["partner_id"])
            dlg._on_customer_change()
            for label, iid in dlg._invoice_map.items():
                if iid == self.invoice_id:
                    dlg.invoice_var.set(label)
                    dlg._on_invoice_change()
                    break
            dlg.amount_var.set(str(row["remaining_amount"] or 0))
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)

    def _auto_post_collection_if_cash(self, inv_id):
        """إذا كانت الفاتورة نقدية، أنشئ قيد تحصيل تلقائي."""
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "SELECT payment_type, paid_amount, partner_id, invoice_date, invoice_no, journal_id FROM sales_invoices WHERE id=?",
                (inv_id,),
            )
            inv = cur.fetchone()
            if not inv:
                return
            if (inv["payment_type"] or "").lower() != "cash":
                return
            if float(inv["paid_amount"] or 0) <= 0.01:
                return
            from core.ui_helpers import generate_code_safe
            coll_no = generate_code_safe("collections", "COLL-", self.company_id, pad=4)
            cur.execute("""
                INSERT INTO collections
                (company_id, collection_no, collection_date, partner_id, invoice_id,
                 amount, currency, payment_type, payment_method, journal_id, status)
                VALUES (?, ?, ?, ?, ?, ?, 'EGP', 'cash', 'cash', ?, 'draft')
            """, (
                self.company_id, coll_no, inv["invoice_date"], inv["partner_id"],
                inv_id, float(inv["paid_amount"]), inv["journal_id"],
            ))
            coll_id = cur.lastrowid
            conn.commit()
        finally:
            conn.close()

        try:
            from core.accounting_engine import post_collection
            post_collection(coll_id, self.company_id)
            print(f"[AUTO] تحصيل نقدي {coll_no} رُحّل تلقائياً (ID={coll_id})")
        except Exception as e:
            print(f"[AUTO] فشل ترحيل التحصيل: {e}")

    def _action_save(self, status):
        self._save_impl(status)

    def _action_delete(self):
        """زر حذف: لا يعمل إلا في وضع المسودة"""
        if self.read_only:
            messagebox.showwarning("تنبيه", "لا يمكن حذف فاتورة مرحّلة. استخدم زر (عكس القيد).", parent=self)
            return
        if not self.invoice_id:
            self.destroy()
            return
        if not messagebox.askyesno("تأكيد", "حذف الفاتورة نهائياً (حذف منطقي)؟", parent=self):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            # إعادة حالة الإذن إلى 'posted' (إذا كانت مرتبطة)
            cur.execute("SELECT receipt_id FROM sales_invoices WHERE id=?", (self.invoice_id,))
            r = cur.fetchone()
            if r and r["receipt_id"]:
                cur.execute("UPDATE receipt_notes SET status='posted' WHERE id=?", (r["receipt_id"],))
            # حذف الفاتورة (منطقي)
            cur.execute("UPDATE sales_invoices SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?", (self.invoice_id,))
            conn.commit()
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
        finally:
            conn.close()

    def _action_reverse(self):
        if not self.invoice_id:
            return
        from tkinter import simpledialog
        pwd = simpledialog.askstring("موافقة المدير", "أدخل كلمة مرور المدير لعكس القيد:", show="*", parent=self)
        if not pwd:
            return
        if pwd != "admin":
            messagebox.showerror("خطأ", "كلمة المرور غير صحيحة.", parent=self)
            return
        if not messagebox.askyesno("تأكيد", "هل أنت متأكد من عكس قيد الفاتورة؟\nسيتم إنشاء قيد معاكس وإعادة الفاتورة لمسودة.", parent=self):
            return
        try:
            from core.accounting_engine import reverse_entry
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT journal_entry_id FROM sales_invoices WHERE id=?", (self.invoice_id,))
            row = cur.fetchone()
            conn.close()
            if not row or not row["journal_entry_id"]:
                messagebox.showerror("خطأ", "لا يوجد قيد مرتبط.", parent=self)
                return
            reverse_entry(row["journal_entry_id"], reason="عكس قيد فاتورة بيع", company_id=self.company_id)
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE sales_invoices SET status='draft' WHERE id=?", (self.invoice_id,))
            cur.execute("UPDATE item_serials SET status='in_stock' WHERE sales_invoice_id=?", (self.invoice_id,))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم عكس القيد بنجاح. الفاتورة الآن مسودة.", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)

    def _action_cancel(self):
        if not self.invoice_id:
            self.destroy()
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM sales_invoices WHERE id=?", (self.invoice_id,))
        r = cur.fetchone()
        conn.close()
        # زر "إلغاء" يغلق النافذة فقط (بدون حذف)
        self.destroy()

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

        # حساب الإجماليات بشكل موحد باستخدام محرك Odoo
        untaxed = 0.0
        total_tax = 0.0
        total_wh = 0.0
        
        conn = get_conn()
        cur = conn.cursor()
        
        for l in self.lines:
            line_dict = {
                "quantity": l["qty"],
                "unit_price": l["price"],
                "discount_percent": l.get("disc_pct", 0),
                "is_vat_inclusive": l.get("is_vat_inclusive", 0),
            }
            taxes = _load_taxes(cur, l.get("tax_ids", []))
            calc = _calculate_line_taxes(line_dict, taxes)
            
            untaxed += calc["base_amount"]
            total_tax += calc["total_tax"]
            
            for br in calc["breakdown"]:
                if br["type"] in ("withholding", "income"):
                    total_wh += br["amount"]
                    
        conn.close()

        total = untaxed + total_tax - total_wh
        
        # تطبيق الخصم الإضافي
        try:
            g_disc = float(self.global_disc_var.get() or 0)
        except ValueError:
            g_disc = 0.0
        total = total - g_disc

        try:
            paid = float(self.paid_var.get() or 0)
        except ValueError:
            paid = 0.0

        payment_type = self.pay_type_var.get()
        if payment_type == "cash" and paid == 0:
            paid = total
        due = total - paid

        wh_id = self._wh_map[self.wh_var.get()]
        rep_id = self._rep_map.get(self.rep_var.get())
        journal_id = self._journal_map.get(self.journal_var.get())
        receipt_id = self._receipt_map.get(self.receipt_var.get()) if hasattr(self, '_receipt_map') else None
        
        narration = self.narration_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.invoice_id:
                cur.execute("""
                    UPDATE sales_invoices SET
                        invoice_date=?, due_date=?, partner_id=?, warehouse_id=?,
                        sales_rep_id=?, journal_id=?, receipt_id=?,
                        payment_type=?, currency=?, exchange_rate=?,
                        total_before_discount=?, total_before_tax=?, total_tax=?,
                        total_after_tax=?, paid_amount=?, remaining_amount=?,
                        global_discount=?,
                        notes=?, internal_note=?, origin=?, status='draft',
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), self.due_date_var.get() or None,
                    cid, wh_id, rep_id, journal_id, receipt_id,
                    payment_type, self.currency_var.get(), float(self.exchange_rate_var.get() or 1.0),
                    untaxed + sum(l["qty"] * l["price"] * (l.get("disc_pct", 0) / 100.0) for l in self.lines),
                    untaxed, total_tax, total, paid, due, float(self.global_disc_var.get() or 0),
                    narration or None, self.payment_ref_var.get() or None,
                    self.origin_var.get() or None, self.invoice_id,
                ))
                inv_id = self.invoice_id
                cur.execute("DELETE FROM sales_invoice_lines WHERE invoice_id=?", (inv_id,))
            else:
                cur.execute("""
                    INSERT INTO sales_invoices
                    (company_id, invoice_no, invoice_date, due_date,
                     partner_id, warehouse_id, sales_rep_id, journal_id, receipt_id,
                     payment_type, currency, exchange_rate,
                     total_before_discount, total_before_tax, total_tax,
                     total_after_tax, paid_amount, remaining_amount,
                     global_discount, notes, internal_note, origin, status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, self.inv_no_var.get(),
                    self.date_var.get(), self.due_date_var.get() or None,
                    cid, wh_id, rep_id, journal_id, receipt_id,
                    payment_type, self.currency_var.get(), float(self.exchange_rate_var.get() or 1.0),
                    untaxed + sum(l["qty"] * l["price"] * (l.get("disc_pct", 0) / 100.0) for l in self.lines),
                    untaxed, total_tax, total, paid, due, float(self.global_disc_var.get() or 0),
                    narration or None, self.payment_ref_var.get() or None,
                    self.origin_var.get() or None,
                ))
                inv_id = cur.lastrowid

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
                    INSERT INTO sales_invoice_lines
                    (invoice_id, line_no, item_id, description, quantity, uom_id, unit_price,
                     cost_price, discount_percent, tax_id, tax_ids_json, tax_amount,
                     line_total, total_amount, serial_nos, warehouse_id, is_vat_inclusive, analytic_account_id)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    inv_id, idx, l["item_id"], l.get("description", ""),
                    l["qty"], l.get("uom_id"), l["price"],
                    0, l.get("disc_pct", 0), primary_tax_id, tax_ids_json, line_tax,
                    net_excl, line_total, l.get("serial_nos", ""), wh_id, is_vat_inc_val,
                    l.get("analytic_account_id"),
                ))

            if receipt_id:
                cur.execute("UPDATE receipt_notes SET status='invoiced' WHERE id=?", (receipt_id,))

            conn.commit()
            conn.close()

            if status == "posted":
                try:
                    post_sales_invoice(inv_id, self.company_id)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل بنجاح", parent=self)
                    self.destroy()
                    self.on_save()
                    return
                except Exception as e:
                    messagebox.showerror("خطأ في الترحيل", f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}", parent=self)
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
    
    def _split_serials(self, text):
        if not text:
            return []
        for sep in [",", ";", " "]:
            text = text.replace(sep, "\n")
        return [s.strip() for s in text.split("\n") if s.strip()]


# ============================================================
# INVOICE LINE DIALOG
# ============================================================
class InvoiceLineDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_map, uom_map, tax_map,
                 on_save, edit_index=None, initial=None, pricelist_id=None, has_delivery=False):
        super().__init__(parent)
        self.parent = parent
        self.company_id = company_id
        self.item_map = item_map
        self.uom_map = uom_map
        self.tax_map = tax_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}
        self._available_serials = []
        self._initial_serial_nos = self._split_serials(self.initial.get("serial_nos", ""))
        self._from_receipt = bool(self.initial.get("from_receipt", False))
        self.pricelist_id = pricelist_id
        self.has_delivery = has_delivery

        c = get_colors()
        self.title("تعديل بند" if edit_index is not None else "إضافة بند")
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

        tk.Label(f, text="الوصف:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=55, height=2)
        self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        if self.initial.get("description"):
            self.desc_text.insert("1.0", self.initial["description"])
        r += 1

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

        self.vat_inclusive_var = tk.IntVar(value=1 if self.initial.get("is_vat_inclusive") else 0)
        cb_vat = tk.Checkbutton(
            f, text="💰 السعر شامل الضريبة (VAT Inclusive)",
            variable=self.vat_inclusive_var, bg=c["bg"],
            font=("Arial", 10, "bold"),
            command=self._update_line_total,
        )
        cb_vat.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        r += 1

        self.lbl_line_total = tk.Label(
            f, text="إجمالي السطر: 0.00", bg=c["bg"], fg=c["primary"],
            font=("Arial", 12, "bold"),
        )
        self.lbl_line_total.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=8)
        r += 1

        tk.Label(f, text="الضرائب (Taxes):", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="ne", padx=5, pady=6)
        tax_frame = tk.Frame(f, bg=c["bg"])
        tax_frame.grid(row=r, column=1, columnspan=3, sticky="we", padx=5, pady=6)
        self.tax_listbox = tk.Listbox(
            tax_frame, selectmode="multiple", height=4, width=55,
            exportselection=False,
        )
        self.tax_listbox.pack(anchor="w", fill="x")
        self.tax_listbox.bind("<<ListboxSelect>>", lambda e: self._update_line_total_only())
        self._tax_items = []
        for tax_label, tax_info in self.tax_map.items():
            display = f"{tax_info['code']} ({tax_info['rate']}%) - {tax_label}"
            self._tax_items.append((tax_info["id"], display))
            self.tax_listbox.insert("end", display)
        r += 1


        tk.Label(f, text="مركز التكلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.analytic_var = tk.StringVar()
        self.analytic_combo = ttk.Combobox(f, textvariable=self.analytic_var, width=37)
        self.analytic_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        
        # === DIRECT DB FETCH (BULLETPROOF) ===
        self._analytic_map = {"": None}
        try:
            from core.db import get_conn
            _c = get_conn(); _cur = _c.cursor()
            _cur.execute("SELECT id, name FROM analytic_accounts WHERE company_id=1 AND is_deleted=0")
            _rows = _cur.fetchall()
            _c.close()
            _vals = [""]
            for _r in _rows:
                self._analytic_map[_r["name"]] = _r["id"]
                _vals.append(_r["name"])
            self.analytic_combo["values"] = _vals
        except Exception as e:
            print(f"[Analytic DB Error]: {e}")
        r += 1
        tk.Label(f, text="السيريالات:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="ne", padx=5, pady=6)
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
        make_button(serial_top, "🔄 إعادة تحميل", self._reload_serials, "info", 14).pack(side="left", padx=5)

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

    def _reload_serials(self):
        item_id = self.item_combo.get_selected_id()
        if item_id:
            for info in self.item_map.values():
                if info["id"] == item_id:
                    self._load_serials_for_item(item_id, info["has_serial"])
                    return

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
        # [Script 112] Apply Pricelist Logic
        if self.pricelist_id:
            try:
                from datetime import datetime
                today = datetime.now().strftime("%Y-%m-%d")
                qty = self._safe_float(self.qty_var.get())
                
                conn = get_conn()
                cur = conn.cursor()
                cur.execute("""
                    SELECT price, discount_pct, discount_val 
                    FROM pricelist_items 
                    WHERE pricelist_id=? AND item_id=? AND min_qty <= ?
                      AND (date_start IS NULL OR date_start <= ?)
                      AND (date_end IS NULL OR date_end >= ?)
                    ORDER BY min_qty DESC LIMIT 1
                """, (self.pricelist_id, item_id, qty, today, today))
                rule = cur.fetchone()
                conn.close()
                
                if rule:
                    if rule["price"] and rule["price"] > 0:
                        self.price_var.set(str(rule["price"]))
                    if rule["discount_pct"] and rule["discount_pct"] > 0:
                        self.disc_var.set(str(rule["discount_pct"]))
                    # (Discount Value logic can be added here if needed, but Odoo usually uses % or fixed price)
                else:
                    if not self.initial.get("price"):
                        self.price_var.set(str(item["price"] or 0))
            except Exception as e:
                print(f"Pricelist Error: {e}")
        else:
            if not self.initial.get("price"):
                self.price_var.set(str(item["price"] or 0))
        # UOM افتراضي إذا كان None
        if not self.initial.get("uom_id"):
            if item["uom_id"]:
                for k, v in self.uom_map.items():
                    if v == item["uom_id"]:
                        self.uom_var.set(k)
                        break
            else:
                # UOM افتراضي (أول عنصر في uom_map أو PCS)
                if self.uom_map:
                    first_key = list(self.uom_map.keys())[0]
                    self.uom_var.set(first_key)
        if not self.initial.get("description"):
            self.desc_text.delete("1.0", "end")
            self.desc_text.insert("1.0", item["name"])
        self._load_serials_for_item(item["id"], item["has_serial"])
        self._update_line_total()

    def _load_serials_for_item(self, item_id, has_serial):
        self.serials_listbox.delete(0, "end")
        self._available_serials = []

        if not has_serial:
            self.serial_hint.config(text="⚠️ هذا الصنف لا يحتاج سيريال", fg="orange")
            self.serials_listbox.config(state="disabled")
            self.lbl_serials_selected.config(text="سيريالات مختارة: 0")
            return

        self.serials_listbox.config(state="normal")
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, serial_no, status FROM item_serials
            WHERE company_id=? AND item_id=? AND is_deleted=0
              AND status IN ('in_stock', 'reserved')
            ORDER BY serial_no
        """, (self.company_id, item_id))
        rows = cur.fetchall()
        conn.close()

        initial_serials = set(self._initial_serial_nos)
        all_serials = []
        seen = set()
        for r in rows:
            all_serials.append({"id": r["id"], "serial_no": r["serial_no"], "status": r["status"]})
            seen.add(r["serial_no"])
        for sn in initial_serials:
            if sn not in seen:
                all_serials.append({"id": None, "serial_no": sn, "status": "sold"})
                seen.add(sn)

        if not all_serials:
            self.serial_hint.config(text="⚠️ لا توجد سيريالات متاحة", fg="red")
            return

        available_cnt = len([s for s in all_serials if s["status"] in ("in_stock", "reserved")])
        saved_cnt = len([s for s in all_serials if s["status"] == "sold"])
        self.serial_hint.config(
            text=f"✅ متاح {available_cnt} | محفوظ (sold) {saved_cnt}",
            fg="green" if available_cnt > 0 else "orange",
        )

        for r in all_serials:
            display = f"{r['serial_no']} [{r['status']}]"
            self._available_serials.append(r)
            self.serials_listbox.insert("end", display)

        self.update_idletasks()
        for i, ser in enumerate(self._available_serials):
            if ser["serial_no"] in initial_serials:
                self.serials_listbox.selection_set(i)
        self._update_serials_count()

    def _on_qty_change(self):
        self._update_line_total()
        qty = self._safe_float(self.qty_var.get())
        item_id = self.item_combo.get_selected_id()
        if item_id:
            item = None
            for info in self.item_map.values():
                if info["id"] == item_id:
                    item = info
                    break
            if item:
                if qty > item["stock"]:
                    self.lbl_stock.config(
                        text=f"⚠️ المخزون: {item['stock']:,.2f} (الكمية أكبر!)",
                        fg="red",
                    )
                else:
                    self.lbl_stock.config(
                        text=f"المخزون المتاح: {item['stock']:,.2f}",
                        fg="green",
                    )

    def _update_line_total_only(self):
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

        # Odoo 17 Logic: Tax on Tax
        vat_rate = sum(t["rate"] for t in selected_taxes if t["type"] == "vat")
        table_rate = sum(t["rate"] for t in selected_taxes if t["type"] == "table")
        total_rate_factor = (1 + vat_rate/100.0) * (1 + table_rate/100.0)

        total_tax = 0.0
        if self.vat_inclusive_var.get() and total_rate_factor > 1:
            # السعر شامل
            net_excl = net / total_rate_factor
            running_base = net_excl
            for t in selected_taxes:
                amt = running_base * (t["rate"] / 100.0)
                total_tax += amt
                if t["type"] == "table":
                    running_base += amt
            net = net_excl
        else:
            # السعر غير شامل
            running_base = net
            for t in selected_taxes:
                amt = running_base * (t["rate"] / 100.0)
                total_tax += amt
                if t["type"] == "table":
                    running_base += amt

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
        if not self._from_receipt and not self.has_delivery:
            if qty > item["stock"]:
                messagebox.showwarning(
                    "تنبيه",
                    f"الكمية ({qty}) أكبر من المخزون ({item['stock']:,.2f})",
                    parent=self,
                )
                return

        serial_nos = ""
        if item["has_serial"]:
            if self._from_receipt and self._initial_serial_nos:
                if len(self._initial_serial_nos) == int(qty):
                    serial_nos = "\n".join(self._initial_serial_nos)
                else:
                    messagebox.showwarning(
                        "تنبيه",
                        f"عدد السيريالات من الإذن ({len(self._initial_serial_nos)}) "
                        f"لا يساوي الكمية ({int(qty)})",
                        parent=self,
                    )
                    return
            else:
                selected_idxs = self.serials_listbox.curselection()
                if len(selected_idxs) != int(qty):
                    messagebox.showwarning(
                        "تنبيه",
                        f"يجب اختيار {int(qty)} سيريال (المختار: {len(selected_idxs)})",
                        parent=self,
                    )
                    return
                serial_nos = "\n".join(
                    self._available_serials[i]["serial_no"]
                    for i in selected_idxs
                )

        selected_taxes = []
        for idx in self.tax_listbox.curselection():
            selected_taxes.append(self._tax_items[idx][0])

        data = {
            "item_id": item_id, "code": item["code"], "name": item["name"],
            "description": self.desc_text.get("1.0", "end").strip(),
            "qty": qty, "uom_id": self.uom_map.get(self.uom_var.get()),
            "price": price, "disc_pct": disc_pct,
            "tax_ids": selected_taxes,
            "tax_ids_json": json.dumps(selected_taxes) if selected_taxes else None,
            "serial_nos": serial_nos,
            "is_vat_inclusive": self.vat_inclusive_var.get(),
            "from_receipt": self._from_receipt,
            "analytic_account_id": self._analytic_map.get(self.analytic_var.get()) if hasattr(self, "analytic_var") else None,
        }
        self.on_save(data, self.edit_index)
        self.destroy()
