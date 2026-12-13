# -*- coding: utf-8 -*-
"""
Factory v3 — Sales Orders Module (v1.0 — Odoo 17 Style)
========================================================
دورة البيع الكاملة (Sales Pipeline):

1. Quotation (draft)  → عرض سعر
2. Sent               → أُرسل للعميل
3. Sale (confirmed)   → مؤكد
4. Delivery           → أذون تسليم (Receipt Notes)
5. Invoice            → فواتير بيع
6. Done               → مُسلَّم ومُفوتر بالكامل
7. Cancel             → ملغى

الميزات:
- Backorder handling (تسليم جزئي)
- Conversion: Quotation → Order
- One-click: Confirm → Create Delivery
- One-click: Create Invoice
- Pricelist integration
- Tax engine (uses accounting_engine._calculate_line_taxes)

Author: Factory v3 Team
Date: 2026-11-11
Version: 1.0
"""
import json
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, bind_windows_shortcuts,
    attach_standard_events, generate_code_safe, build_standard_screen,
    setup_dynamic_window,
)
from core.widgets.searchable_combo import SearchableCombobox
from core.accounting_engine import _calculate_line_taxes, _load_taxes


# ============================================================
# CONSTANTS
# ============================================================
STATE_LABELS = {
    "draft":    "عرض سعر",
    "sent":     "مُرسل",
    "sale":     "أمر بيع مؤكد",
    "done":     "مكتمل",
    "cancel":   "ملغى",
}

INVOICE_STATUS_LABELS = {
    "no":          "غير مفوتر",
    "to invoice":  "بانتظار الفاتورة",
    "invoiced":    "مفوتر",
}

DELIVERY_STATUS_LABELS = {
    "no":       "لا يوجد",
    "pending":  "بانتظار التسليم",
    "partial":  "تسليم جزئي",
    "done":     "تم التسليم",
}


# ============================================================
# MAIN MODULE
# ============================================================
class SalesOrdersModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame
        SalesOrdersTab(self.app, self.company_id, parent).build()


# ============================================================
# LIST TAB
# ============================================================
class SalesOrdersTab:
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
            self.parent, "📝 أوامر البيع (Sales Orders)",
            self._refresh, self._add, self._edit, self._delete,
            None, None, self._on_search,
            extra_buttons=[
                ("✅ تأكيد الأمر", self._action_confirm, "success"),
                ("📦 إنشاء تسليم", self._action_create_delivery, "info"),
                ("🧾 إنشاء فاتورة", self._action_create_invoice, "warning"),
            ],
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = (
            "م", "رقم الأمر", "التاريخ", "العميل",
            "الإجمالي", "الحالة", "التسليم", "الفاتورة",
        )
        widths = [50, 120, 100, 220, 120, 100, 100, 100]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        # تلوين حسب الحالة
        self.tree.tag_configure("draft", foreground="#7f8c8d")
        self.tree.tag_configure("sent", foreground="#3498db")
        self.tree.tag_configure("sale", foreground="#2ecc71")
        self.tree.tag_configure("done", foreground="#27ae60")
        self.tree.tag_configure("cancel", foreground="#e74c3c")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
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
            SELECT so.id, so.order_no, so.order_date, so.total_amount,
                   so.state, so.invoice_status, so.delivery_status,
                   p.name AS partner_name
            FROM sales_orders so
            LEFT JOIN partners p ON so.partner_id = p.id
            WHERE so.company_id=? AND so.is_deleted=0
            ORDER BY so.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} أمر بيع")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert(
                "", "end", iid=row["id"],
                values=(
                    row["id"], row["order_no"] or "",
                    row["order_date"] or "",
                    row["partner_name"] or "-",
                    f"{row['total_amount'] or 0:,.2f}",
                    STATE_LABELS.get(row["state"], row["state"]),
                    DELIVERY_STATUS_LABELS.get(row["delivery_status"], row["delivery_status"]),
                    INVOICE_STATUS_LABELS.get(row["invoice_status"], row["invoice_status"]),
                ),
                tags=(row["state"],) if row["state"] else (),
            )

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["order_no"]).lower()
            or v in str(r["partner_name"] or "").lower()
            or v in str(r["order_date"]).lower()
        ]
        self._render(filtered)

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_row(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM sales_orders WHERE id=?", (iid,))
        r = cur.fetchone()
        conn.close()
        return dict(r) if r else None

    def _add(self):
        SalesOrderDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر أمر بيع أولاً", parent=self.app)
            return
        order = self._get_row(iid)
        if order["state"] in ("done", "cancel"):
            messagebox.showwarning("تنبيه",
                f"لا يمكن تعديل أمر بحالة: {STATE_LABELS.get(order['state'])}",
                parent=self.app)
            return
        read_only = order["state"] == "sale"
        SalesOrderDialog(self.app, self.company_id, self._refresh,
                         order_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر أمر بيع أولاً", parent=self.app)
            return
        order = self._get_row(iid)
        if order["state"] in ("sale", "done"):
            messagebox.showwarning("تنبيه",
                "لا يمكن حذف أمر مؤكد أو مُنجز. استخدم (إلغاء) بدلاً من ذلك.",
                parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف أمر البيع؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE sales_orders SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?",
                (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _action_confirm(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر أمر بيع أولاً", parent=self.app)
            return
        order = self._get_row(iid)
        if order["state"] not in ("draft", "sent"):
            messagebox.showwarning("تنبيه",
                f"لا يمكن تأكيد أمر بحالة: {STATE_LABELS.get(order['state'])}",
                parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد", "تأكيد أمر البيع؟\nسيتم تثبيت الأسعار والكميات.",
            parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE sales_orders
                SET state='sale', confirmed_at=CURRENT_TIMESTAMP,
                    delivery_status='pending',
                    invoice_status='to invoice',
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
            messagebox.showinfo("تم", "تم تأكيد أمر البيع", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

    def _action_create_delivery(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر أمر بيع أولاً", parent=self.app)
        order = self._get_row(iid)
        if order["state"] != "sale": return messagebox.showwarning("تنبيه", "أكد الأمر أولاً", parent=self.app)
        if order["delivery_status"] == "done": return messagebox.showinfo("تنبيه", "تم التسليم بالفعل", parent=self.app)

        try:
            from modules.sales_orders_integration import create_delivery_from_order
            from modules.receipt_notes import ReceiptNoteDialog
            receipt_id = create_delivery_from_order(iid, self.company_id)
            # نمرر so_id هنا عشان نمنع اختيار أوامر تانية
            dlg = ReceiptNoteDialog(self.app, self.company_id, self._refresh, note_id=receipt_id, so_id=iid)
            dlg.focus()
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)

    def _action_create_invoice(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر أمر بيع أولاً", parent=self.app)
        order = self._get_row(iid)
        if order["state"] != "sale": return messagebox.showwarning("تنبيه", "أكد الأمر أولاً", parent=self.app)
        if order["invoice_status"] == "invoiced": return messagebox.showinfo("تنبيه", "الأمر مفوتر بالكامل", parent=self.app)

        try:
            from modules.sales_orders_integration import create_invoice_from_order
            from modules.sales_invoices import SalesInvoiceDialog
            invoice_id = create_invoice_from_order(iid, self.company_id)
            dlg = SalesInvoiceDialog(self.app, self.company_id, self._refresh, invoice_id=invoice_id)
            dlg.focus()
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# DIALOG: SALES ORDER
# ============================================================
class SalesOrderDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, order_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.order_id = order_id
        self.read_only = read_only
        self.lines = []

        # Lookup maps
        self._cust_map = {}
        self._rep_map = {}
        self._wh_map = {}
        self._item_map = {}
        self._uom_map = {}
        self._tax_map = {}
        self._journal_map = {}

        c = get_colors()
        self.title("تعديل أمر بيع" if order_id else "أمر بيع جديد")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.90), 1500)
        h = min(int(sh * 0.88), 950)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        self._load_data()
        if order_id:
            self._load_order(order_id)
        else:
            self._init_new()

    def _build(self, c):
        # Bottom buttons
        btn_frame = tk.Frame(self, bg=c["bg"], height=70)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)

        if not self.read_only:
            make_button(btn_frame, "💾 حفظ كمسودة",
                        lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
            make_button(btn_frame, "📤 حفظ وإرسال",
                        lambda: self._save("sent"), "info", 16).pack(side="left", padx=10)
            make_button(btn_frame, "✅ حفظ وتأكيد",
                        lambda: self._save("sale"), "success", 16).pack(side="left", padx=10)
        else:
            tk.Label(btn_frame, text="⚠️ أمر مؤكد — وضع المراجعة فقط",
                     bg=c["bg"], fg="red", font=("Arial", 12, "bold")).pack(side="left", padx=10)
        make_button(btn_frame, "✖️ إغلاق", self.destroy, "danger", 12).pack(side="right", padx=10)

        # Main
        main = tk.Frame(self, bg=c["bg"])
        main.pack(fill="both", expand=True, padx=10, pady=5)

        # Header
        hf = tk.LabelFrame(main, text=" بيانات أمر البيع ",
                            bg=c["bg"], fg=c["primary"], padx=10, pady=8)
        hf.pack(fill="x", padx=10, pady=5)

        # Row 0: Order No + Order Date + Validity
        tk.Label(hf, text="رقم الأمر:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.order_no_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.order_no_var, width=18,
                 state="readonly").grid(row=0, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="تاريخ الأمر *:", bg=c["bg"]).grid(row=0, column=2, sticky="e", padx=5, pady=4)
        self.order_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(hf, textvariable=self.order_date_var, width=15).grid(row=0, column=3, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="صالح حتى:", bg=c["bg"]).grid(row=0, column=4, sticky="e", padx=5, pady=4)
        self.validity_var = tk.StringVar(value=(datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d"))
        tk.Entry(hf, textvariable=self.validity_var, width=15).grid(row=0, column=5, sticky="w", padx=5, pady=4)

        # Row 1: Customer + Warehouse
        tk.Label(hf, text="العميل *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.cust_combo = SearchableCombobox(hf, width=32)
        self.cust_combo.grid(row=1, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        self.cust_combo.bind("<<ComboboxSelected>>", lambda e: self._on_customer_change())

        tk.Label(hf, text="المخزن *:", bg=c["bg"]).grid(row=1, column=3, sticky="e", padx=5, pady=4)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(hf, textvariable=self.wh_var, state="readonly", width=22)
        self.wh_combo.grid(row=1, column=4, columnspan=2, sticky="w", padx=5, pady=4)

        # Row 2: Sales Rep + Payment Type
        tk.Label(hf, text="المندوب:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=4)
        self.rep_var = tk.StringVar()
        self.rep_combo = ttk.Combobox(hf, textvariable=self.rep_var, state="readonly", width=30)
        self.rep_combo.grid(row=2, column=1, columnspan=2, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="طريقة الدفع:", bg=c["bg"]).grid(row=2, column=3, sticky="e", padx=5, pady=4)
        self.pay_type_var = tk.StringVar(value="credit")
        p_frame = tk.Frame(hf, bg=c["bg"])
        p_frame.grid(row=2, column=4, columnspan=2, sticky="w", padx=5, pady=4)
        tk.Radiobutton(p_frame, text="نقدي", variable=self.pay_type_var,
                       value="cash", bg=c["bg"]).pack(side="right", padx=5)
        tk.Radiobutton(p_frame, text="آجل", variable=self.pay_type_var,
                       value="credit", bg=c["bg"]).pack(side="right", padx=5)

        # Row 3: Reference + Notes
        tk.Label(hf, text="مرجع العميل:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=4)
        self.client_ref_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.client_ref_var, width=30).grid(
            row=3, column=1, columnspan=2, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المصدر (Origin):", bg=c["bg"]).grid(row=3, column=3, sticky="e", padx=5, pady=4)
        self.origin_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.origin_var, width=30).grid(
            row=3, column=4, columnspan=2, sticky="w", padx=5, pady=4)

        # Toolbar
        tb = tk.Frame(main, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=5)
        tk.Label(tb, text="بنود الأمر", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 11, "bold")).pack(side="right", padx=5)

        if not self.read_only:
            self.btn_add = make_button(tb, "➕ إضافة صنف", self._add_line, "success", 14)
            self.btn_add.pack(side="left", padx=3)
            self.btn_edit = make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12)
            self.btn_edit.pack(side="left", padx=3)
            self.btn_del = make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12)
            self.btn_del.pack(side="left", padx=3)

        # Tree
        # 1. الملاحظات (نرصها الأول عشان متختفيش)
        nf = tk.LabelFrame(main, text=" ملاحظات ", bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        nf.pack(side="bottom", fill="x", padx=10, pady=5)
        self.notes_text = tk.Text(nf, height=3)
        self.notes_text.pack(fill="x")

        # 2. الإجماليات
        totals = tk.Frame(main, bg=c["bg"])
        totals.pack(side="bottom", fill="x", padx=10, pady=5)
        tf = tk.LabelFrame(totals, text=" الإجماليات ",
                            bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        tf.pack(fill="both", expand=True)

        row_disc = tk.Frame(tf, bg=c["bg"])
        row_disc.pack(side="left", padx=15)
        tk.Label(row_disc, text="خصم إضافي:", bg=c["bg"], font=("Arial", 10)).pack(side="right", padx=5)
        self.global_disc_var = tk.StringVar(value="0")
        disc_entry = tk.Entry(row_disc, textvariable=self.global_disc_var, width=12, font=("Arial", 10))
        disc_entry.pack(side="right")
        disc_entry.bind("<KeyRelease>", lambda e: self._calc())
        self.global_disc_var.trace_add("write", lambda *a: self._calc())

        self.lbl_untaxed = tk.Label(tf, text="قبل الضريبة: 0.00",
                                     bg=c["bg"], anchor="e", font=("Arial", 10))
        self.lbl_untaxed.pack(side="right", padx=15)
        self.lbl_tax = tk.Label(tf, text="الضريبة: 0.00",
                                 bg=c["bg"], anchor="e", font=("Arial", 10))
        self.lbl_tax.pack(side="right", padx=15)
        self.lbl_total = tk.Label(tf, text="الإجمالي: 0.00",
                                   bg=c["bg"], anchor="e", fg=c["primary"],
                                   font=("Arial", 14, "bold"))
        self.lbl_total.pack(side="right", padx=15)

        # 3. الجدول (ياخد باقي المساحة)
        tree_frame = tk.Frame(main, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الصنف", "الكمية", "الوحدة", "السعر",
                "خصم %", "الضرائب", "المجموع", "مُسلَّم", "مُفوتر")
        widths = [35, 200, 70, 70, 90, 60, 130, 100, 70, 70]
        self.tree = make_tree(tree_frame, cols, widths, 10)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_line())

    def _load_data(self):
        conn = get_conn()
        cur = conn.cursor()

        # Customers
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND is_active=1
              AND type IN ('customer', 'both') ORDER BY name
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
            self.wh_var.set(list(self._wh_map.keys())[0])

        # Sales reps
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND type='sales_rep' ORDER BY name
        """, (self.company_id,))
        self._rep_map = {"": None}
        for r in cur.fetchall():
            self._rep_map[r["name"]] = r["id"]
        self.rep_combo["values"] = list(self._rep_map.keys())

        # Items
        cur.execute("""
            SELECT id, code, name, has_serial, stock, uom_id, price, tax_id
            FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY code
        """, (self.company_id,))
        self._item_map = {}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self._item_map[label] = {
                "id": r["id"], "code": r["code"], "name": r["name"],
                "uom_id": r["uom_id"], "price": float(r["price"] or 0),
                "default_tax_id": r["tax_id"],
            }

        # UOMs
        cur.execute("SELECT id, code, name FROM uoms WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._uom_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}

        # Taxes
        cur.execute("""
            SELECT id, code, name, rate, tax_type FROM taxes
            WHERE company_id=? AND is_deleted=0 ORDER BY id
        """, (self.company_id,))
        self._tax_map = {
            f"{r['name']} ({r['rate']}%)": {
                "id": r["id"], "code": r["code"],
                "rate": float(r["rate"]), "type": r["tax_type"],
            }
            for r in cur.fetchall()
        }

        # Journals
        cur.execute("""
            SELECT id, code, name FROM journals
            WHERE company_id=? AND is_deleted=0
              AND journal_type IN ('sale', 'general') ORDER BY code
        """, (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}

        conn.close()

    def _init_new(self):
        try:
            self.order_no_var.set(generate_code_safe(
                "sales_orders", "SO-", self.company_id, pad=4))
        except Exception:
            self.order_no_var.set(f"SO-{datetime.now().strftime('%Y%m%d%H%M%S')}")

    def _on_customer_change(self):
        cid = self.cust_combo.get_selected_id()
        if not cid:
            return
        # تحميل pricelist العميل
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT pricelist_id FROM partners WHERE id=?", (cid,))
        r = cur.fetchone()
        self._pricelist_id = r["pricelist_id"] if r else None
        conn.close()

    def _load_order(self, oid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM sales_orders WHERE id=?", (oid,))
        o = cur.fetchone()
        if not o:
            conn.close()
            self.destroy()
            return

        self.order_no_var.set(o["order_no"] or "")
        self.order_date_var.set(o["order_date"] or "")
        self.validity_var.set(o["validity_date"] or "")
        self.pay_type_var.set(o["payment_type"] or "credit")
        self.global_disc_var.set(str(o["global_discount"] or 0) if "global_discount" in o.keys() else "0")
        self.client_ref_var.set(o["client_order_ref"] or "")
        self.origin_var.set(o["origin"] or "")
        self.notes_text.insert("1.0", o["notes"] or "")

        if o["partner_id"]:
            self.cust_combo.set_selected_id(o["partner_id"])
        if o["warehouse_id"]:
            for k, v in self._wh_map.items():
                if v == o["warehouse_id"]:
                    self.wh_var.set(k)
                    break
        if o["sales_rep_id"]:
            for k, v in self._rep_map.items():
                if v == o["sales_rep_id"]:
                    self.rep_var.set(k)
                    break

        # Load lines
        cur.execute("""
            SELECT sol.*, i.code AS item_code, i.name AS item_name
            FROM sales_order_lines sol
            JOIN items i ON sol.item_id = i.id
            WHERE sol.order_id=? ORDER BY sol.line_no
        """, (oid,))
        self.lines = []
        for row in cur.fetchall():
            tax_ids = []
            if row["tax_ids_json"]:
                try:
                    tax_ids = json.loads(row["tax_ids_json"])
                except Exception:
                    tax_ids = []
            if not tax_ids and row["tax_id"]:
                tax_ids = [row["tax_id"]]

            self.lines.append({
                "item_id": row["item_id"],
                "item_label": f"{row['item_code']} - {row['item_name']}",
                "quantity": float(row["quantity"] or 0),
                "qty_delivered": float(row["qty_delivered"] or 0),
                "qty_invoiced": float(row["qty_invoiced"] or 0),
                "uom_id": row["uom_id"],
                "unit_price": float(row["unit_price"] or 0),
                "discount_percent": float(row["discount_percent"] or 0),
                "tax_ids": tax_ids,
                "is_vat_inclusive": int(row["is_vat_inclusive"] or 0),
                "analytic_account_id": row["analytic_account_id"],
                "description": row["description"] or "",
            })
        conn.close()
        self._render_lines()
        self._calc()

    def _render_lines(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for idx, l in enumerate(self.lines, 1):
            subtotal = self._line_subtotal(l)
            uom_name = self._uom_name(l.get("uom_id"))
            tax_labels = self._tax_labels(l.get("tax_ids", []))
            self.tree.insert("", "end", iid=str(idx), values=(
                idx, l["item_label"],
                f"{l['quantity']:,.2f}",
                uom_name,
                f"{l['unit_price']:,.2f}",
                f"{l.get('discount_percent', 0):.2f}%",
                tax_labels,
                f"{subtotal:,.2f}",
                f"{l.get('qty_delivered', 0):,.2f}",
                f"{l.get('qty_invoiced', 0):,.2f}",
            ))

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
        base = line["quantity"] * line["unit_price"]
        disc = base * (line.get("discount_percent", 0) / 100.0)
        return base - disc

    def _add_line(self):
        SOLineDialog(self, self._item_map, self._uom_map, self._tax_map,
                     self._on_line_saved)

    def _edit_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            SOLineDialog(self, self._item_map, self._uom_map, self._tax_map,
                         self._on_line_saved, edit_index=idx,
                         initial=self.lines[idx])

    def _on_line_saved(self, data, edit_index=None):
        if edit_index is not None:
            self.lines[edit_index] = data
        else:
            self.lines.append(data)
        self._render_lines()
        self._calc()

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self):
            del self.lines[idx]
            self._render_lines()
            self._calc()

    def _calc(self):
        untaxed = 0.0
        total_tax = 0.0
        total = 0.0
        for l in self.lines:
            # نستخدم محرك الضرائب المركزي
            line_dict = {
                "quantity": l["quantity"],
                "unit_price": l["unit_price"],
                "discount_percent": l.get("discount_percent", 0),
                "is_vat_inclusive": l.get("is_vat_inclusive", 0),
            }
            taxes = []
            for tid in l.get("tax_ids", []):
                for k, v in self._tax_map.items():
                    if v["id"] == tid:
                        taxes.append({
                            "id": v["id"], "code": v["code"],
                            "tax_type": v["type"], "rate": v["rate"],
                        })
                        break
            calc = _calculate_line_taxes(line_dict, taxes)
            untaxed += calc["base_amount"]
            total_tax += calc["total_tax"]
            total += calc["gross_amount"]

        try:
            g_disc = float(self.global_disc_var.get() or 0)
        except ValueError:
            g_disc = 0.0
            
        total = total - g_disc
        
        self.lbl_untaxed.config(text=f"قبل الضريبة: {untaxed:,.2f}")
        self.lbl_tax.config(text=f"الضريبة: {total_tax:,.2f}")
        self.lbl_total.config(text=f"الإجمالي: {total:,.2f} (بعد خصم إضافي {g_disc:,.2f})")

    def _save(self, target_state):
        cid = self.cust_combo.get_selected_id()
        if not cid:
            messagebox.showwarning("تنبيه", "اختر العميل", parent=self)
            return
        if not self.wh_var.get() or self.wh_var.get() not in self._wh_map:
            messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
            return
        if not self.lines:
            messagebox.showwarning("تنبيه", "أضف صنفاً واحداً على الأقل", parent=self)
            return

        # حساب الإجماليات
        untaxed = 0.0
        total_tax = 0.0
        total = 0.0
        for l in self.lines:
            line_dict = {
                "quantity": l["quantity"],
                "unit_price": l["unit_price"],
                "discount_percent": l.get("discount_percent", 0),
                "is_vat_inclusive": l.get("is_vat_inclusive", 0),
            }
            taxes = []
            for tid in l.get("tax_ids", []):
                for k, v in self._tax_map.items():
                    if v["id"] == tid:
                        taxes.append({
                            "id": v["id"], "code": v["code"],
                            "tax_type": v["type"], "rate": v["rate"],
                        })
                        break
            calc = _calculate_line_taxes(line_dict, taxes)
            untaxed += calc["base_amount"]
            total_tax += calc["total_tax"]
            total += calc["gross_amount"]

        wh_id = self._wh_map[self.wh_var.get()]
        rep_id = self._rep_map.get(self.rep_var.get())
        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.order_id:
                cur.execute("""
                    UPDATE sales_orders SET
                        order_date=?, validity_date=?, partner_id=?,
                        sales_rep_id=?, warehouse_id=?, payment_type=?,
                        client_order_ref=?, origin=?, notes=?,
                        untaxed_amount=?, tax_amount=?, total_amount=?,
                        global_discount=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.order_date_var.get(), self.validity_var.get() or None,
                    cid, rep_id, wh_id, self.pay_type_var.get(),
                    self.client_ref_var.get() or None,
                    self.origin_var.get() or None,
                    notes or None,
                    untaxed, total_tax, total, float(self.global_disc_var.get() or 0), self.order_id,
                ))
                oid = self.order_id
                cur.execute("DELETE FROM sales_order_lines WHERE order_id=?", (oid,))
            else:
                cur.execute("""
                    INSERT INTO sales_orders
                    (company_id, order_no, order_date, validity_date, partner_id,
                     sales_rep_id, warehouse_id, payment_type,
                     client_order_ref, origin, notes,
                     untaxed_amount, tax_amount, total_amount, global_discount, state)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, self.order_no_var.get(),
                    self.order_date_var.get(),
                    self.validity_var.get() or None,
                    cid, rep_id, wh_id, self.pay_type_var.get(),
                    self.client_ref_var.get() or None,
                    self.origin_var.get() or None,
                    notes or None,
                    untaxed, total_tax, total, float(self.global_disc_var.get() or 0), "draft",
                ))
                oid = cur.lastrowid

            # Insert lines
            for idx, l in enumerate(self.lines, 1):
                tax_ids = l.get("tax_ids", [])
                line_dict = {
                    "quantity": l["quantity"],
                    "unit_price": l["unit_price"],
                    "discount_percent": l.get("discount_percent", 0),
                    "is_vat_inclusive": l.get("is_vat_inclusive", 0),
                }
                taxes = []
                for tid in tax_ids:
                    for k, v in self._tax_map.items():
                        if v["id"] == tid:
                            taxes.append({
                                "id": v["id"], "code": v["code"],
                                "tax_type": v["type"], "rate": v["rate"],
                            })
                            break
                calc = _calculate_line_taxes(line_dict, taxes)
                primary_tax = tax_ids[0] if tax_ids else None
                tax_json = json.dumps(tax_ids) if tax_ids else None

                cur.execute("""
                    INSERT INTO sales_order_lines
                    (order_id, line_no, item_id, description, quantity,
                     qty_delivered, qty_invoiced, uom_id, unit_price,
                     discount_percent, tax_id, tax_ids_json, tax_amount,
                     price_subtotal, price_total, is_vat_inclusive,
                     analytic_account_id, sequence)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    oid, idx, l["item_id"],
                    l.get("description", ""),
                    l["quantity"],
                    l.get("qty_delivered", 0),
                    l.get("qty_invoiced", 0),
                    l.get("uom_id"),
                    l["unit_price"],
                    l.get("discount_percent", 0),
                    primary_tax, tax_json,
                    calc["total_tax"],
                    calc["base_amount"],
                    calc["gross_amount"],
                    1 if l.get("is_vat_inclusive") else 0,
                    l.get("analytic_account_id"),
                    idx * 10,
                ))

            # Update state if requested
            if target_state == "sale":
                cur.execute("""
                    UPDATE sales_orders SET
                        state='sale',
                        delivery_status='pending',
                        invoice_status='to invoice',
                        confirmed_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (oid,))
            elif target_state == "sent":
                cur.execute("UPDATE sales_orders SET state='sent' WHERE id=?", (oid,))

            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ بنجاح", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# LINE DIALOG
# ============================================================
class SOLineDialog(tk.Toplevel):
    def __init__(self, parent, item_map, uom_map, tax_map, on_save,
                 edit_index=None, initial=None):
        super().__init__(parent)
        self.item_map = item_map
        self.uom_map = uom_map
        self.tax_map = tax_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        setup_dynamic_window(
            self,
            "تعديل سطر" if edit_index is not None else "إضافة سطر",
            700, 600,
        )
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        # Item
        tk.Label(f, text="الصنف *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=50)
        self.item_combo.set_items([
            (info["id"], label) for label, info in self.item_map.items()
        ])
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        # Description
        tk.Label(f, text="الوصف:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=50, height=2)
        self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        # Quantity + UOM
        tk.Label(f, text="الكمية *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("quantity", 1)))
        tk.Entry(f, textvariable=self.qty_var, width=15).grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.uom_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.uom_var,
                     values=list(self.uom_map.keys()),
                     state="readonly", width=22).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        # Price + Discount
        tk.Label(f, text="السعر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.price_var = tk.StringVar(value=str(self.initial.get("unit_price", 0)))
        tk.Entry(f, textvariable=self.price_var, width=15).grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="الخصم %:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.disc_var = tk.StringVar(value=str(self.initial.get("discount_percent", 0)))
        tk.Entry(f, textvariable=self.disc_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        # VAT Inclusive
        self.vat_inc_var = tk.IntVar(value=self.initial.get("is_vat_inclusive", 0))
        tk.Checkbutton(
            f, text="💰 السعر شامل الضريبة",
            variable=self.vat_inc_var, bg=c["bg"],
        ).grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        r += 1

        # Taxes
        tk.Label(f, text="الضرائب:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="ne", padx=5, pady=6)
        self.tax_listbox = tk.Listbox(f, selectmode="multiple", height=4, width=50,
                                       exportselection=False)
        self.tax_listbox.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self._tax_items = []
        for label, info in self.tax_map.items():
            display = f"{info['code']} ({info['rate']}%) - {label}"
            self._tax_items.append((info["id"], display))
            self.tax_listbox.insert("end", display)
        r += 1

        # Buttons
        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=4, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        # Preload
        if self.initial.get("item_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["item_id"]:
                    self.item_combo.set(label)
                    break
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]:
                    self.uom_var.set(k)
                    break
        if self.initial.get("description"):
            self.desc_text.insert("1.0", self.initial["description"])
        selected_taxes = set(self.initial.get("tax_ids", []))
        for i, (tid, _) in enumerate(self._tax_items):
            if tid in selected_taxes:
                self.tax_listbox.selection_set(i)

    def _on_item_change(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            return
        for info in self.item_map.values():
            if info["id"] == iid:
                if not self.initial.get("unit_price"):
                    self.price_var.set(str(info.get("price", 0)))
                if not self.initial.get("uom_id") and info.get("uom_id"):
                    for k, v in self.uom_map.items():
                        if v == info["uom_id"]:
                            self.uom_var.set(k)
                            break
                # Default tax
                if not self.initial.get("tax_ids") and info.get("default_tax_id"):
                    for i, (tid, _) in enumerate(self._tax_items):
                        if tid == info["default_tax_id"]:
                            self.tax_listbox.selection_set(i)
                            break
                break

    def _save(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
            return
        try:
            qty = float(self.qty_var.get() or 0)
            price = float(self.price_var.get() or 0)
            disc = float(self.disc_var.get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "قيم غير صحيحة", parent=self)
            return
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية > 0", parent=self)
            return

        selected_tax_ids = [self._tax_items[i][0] for i in self.tax_listbox.curselection()]

        label = ""
        for lbl, info in self.item_map.items():
            if info["id"] == iid:
                label = lbl
                break

        data = {
            "item_id": iid,
            "item_label": label,
            "quantity": qty,
            "uom_id": self.uom_map.get(self.uom_var.get()),
            "unit_price": price,
            "discount_percent": disc,
            "tax_ids": selected_tax_ids,
            "is_vat_inclusive": self.vat_inc_var.get(),
            "description": self.desc_text.get("1.0", "end").strip(),
            "qty_delivered": self.initial.get("qty_delivered", 0),
            "qty_invoiced": self.initial.get("qty_invoiced", 0),
        }
        self.on_save(data, self.edit_index)
        self.destroy()