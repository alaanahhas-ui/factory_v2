# -*- coding: utf-8 -*-
"""
Factory v3 — Receipt Notes Module (v6.0 — Clean)
=================================================
- read_only كامل للسندات المرحّلة
- _action_reverse (عكس القيد)
- إصلاحات المسافات والترميز
"""
import json
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, bind_windows_shortcuts,
    attach_standard_events, generate_code_safe, build_standard_screen,
)
from core.widgets.searchable_combo import SearchableCombobox
from core.accounting_engine import post_receipt_note


STATUS_LABELS = {
    "draft": "مسودة",
    "posted": "مرحّل",
    "invoiced": "مفوتر",
    "cancelled": "ملغى",
}


class ReceiptNotesModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        ReceiptNotesTab(self.app, self.company_id, parent).build()


# ============================================================
# TAB: قائمة الأذون
# ============================================================
class ReceiptNotesTab:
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
            self.parent, "📄 أذون التسليم",
            self._refresh, self._add, self._edit, self._delete,
            self._print, self._post, self._on_search,
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = ("ID", "رقم الإذن", "التاريخ", "العميل", "المخزن", "الحالة")
        widths = [50, 120, 100, 200, 150, 100]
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
            SELECT r.id, r.note_no, r.note_date, r.status,
                   p.name AS partner_name, w.name AS wh_name
            FROM receipt_notes r
            LEFT JOIN partners p ON r.partner_id = p.id
            LEFT JOIN warehouses w ON r.warehouse_id = w.id
            WHERE r.company_id=? AND r.is_deleted=0
            ORDER BY r.id DESC
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()
        self._all_rows = [dict(r) for r in rows]
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} إذن")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["note_no"] or "", row["note_date"] or "",
                row["partner_name"] or "-", row["wh_name"] or "-",
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["note_no"]).lower()
            or v in str(r["partner_name"] or "").lower()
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
        cur.execute("SELECT status FROM receipt_notes WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _add(self):
        ReceiptNoteDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إذناً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        read_only = status in ("posted", "cancelled", "invoiced")
        if read_only:
            messagebox.showinfo(
                "مراجعة فقط",
                "هذا الإذن مرحّل. سيتم فتحه للقراءة فقط.",
                parent=self.app,
            )
        ReceiptNoteDialog(
            self.app, self.company_id, self._refresh,
            note_id=iid, read_only=read_only,
        )

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إذناً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status in ("posted", "cancelled", "invoiced"):
            messagebox.showwarning("تنبيه", "لا يمكن حذف إذن مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الإذن؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE receipt_notes SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?",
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
            messagebox.showinfo("تنبيه", "اختر إذناً أولاً", parent=self.app)
            return
        status = self._get_status(iid)
        if status == "posted":
            messagebox.showinfo("تنبيه", "الإذن مرحّل بالفعل", parent=self.app)
            return
        if status in ("cancelled",):
            messagebox.showwarning("تنبيه", "لا يمكن ترحيل إذن ملغى", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "ترحيل الإذن محاسبياً ومخزّنياً؟", parent=self.app):
            return
        try:
            post_receipt_note(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

    def _print(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إذناً أولاً", parent=self.app)
            return
        try:
            from printing.receipt_note_pdf import preview_receipt_note
            preview_receipt_note(iid, self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)


# ============================================================
# DIALOG: إذن تسليم (add / edit / read-only)
# ============================================================
class ReceiptNoteDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, note_id=None, read_only=False, so_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.note_id = note_id
        self.read_only = read_only
        self.so_id = so_id
        self.lines = []

        self._cust_map = {}
        self._wh_map = {}
        self._item_map = {}
        self._uom_map = {}

        c = get_colors()
        self.title("مراجعة إذن تسليم" if read_only else ("تعديل إذن تسليم" if note_id else "إذن تسليم جديد"))
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.85), 1200)
        h = min(int(sh * 0.85), 850)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        self._load_data()
        if note_id:
            self._load_note(note_id)
        else:
            self._init_new()

    def _build(self, c):
        # ═══════════════════════════════════════════════════
        # شريط الأزرار السفلي
        # ═══════════════════════════════════════════════════
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)

        if not self.read_only:
            make_button(
                btn_frame, "💾 حفظ كمسودة",
                lambda: self._save_impl("draft"), "primary", 16,
            ).pack(side="left", padx=10)
            make_button(
                btn_frame, "✅ تأكيد (Post)",
                lambda: self._save_impl("posted"), "success", 16,
            ).pack(side="left", padx=10)
        else:
            tk.Label(
                btn_frame,
                text="⚠️ وضع المراجعة فقط (لا يمكن التعديل)",
                bg=c["bg"], fg="red", font=("Arial", 12, "bold"),
            ).pack(side="left", padx=10)
            make_button(
                btn_frame, "🔄 عكس القيد",
                self._action_reverse, "warning", 18,
            ).pack(side="left", padx=10)
        make_button(btn_frame, "❌ إغلاق", self.destroy, "danger", 14).pack(side="left", padx=10)

        # ═══════════════════════════════════════════════════
        # المحتوى الرئيسي
        # ═══════════════════════════════════════════════════
        main = tk.Frame(self, bg=c["bg"])
        main.pack(fill="both", expand=True, padx=10, pady=5)

        hf = tk.LabelFrame(
            main, text=" بيانات الإذن ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=8,
        )
        hf.pack(fill="x", padx=10, pady=5)

        # Row 0: العميل + رقم الإذن
        tk.Label(hf, text="العميل *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=0, column=0, sticky="e", padx=5, pady=4)
        self.cust_combo = SearchableCombobox(hf, width=32)
        self.cust_combo.grid(row=0, column=1, columnspan=3, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="رقم الإذن:", bg=c["bg"]).grid(row=0, column=4, sticky="e", padx=5, pady=4)
        self.note_no_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.note_no_var, width=18, state="readonly").grid(
            row=0, column=5, sticky="w", padx=5, pady=4)

        # Row 1: التاريخ + المخزن
        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(hf, textvariable=self.date_var, width=18).grid(
            row=1, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المخزن *:", bg=c["bg"]).grid(row=1, column=2, sticky="e", padx=5, pady=4)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(hf, textvariable=self.wh_var, state="readonly", width=20)
        self.wh_combo.grid(row=1, column=3, sticky="w", padx=5, pady=4)

        # Row 2: عنوان التسليم
        tk.Label(hf, text="عنوان التسليم:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=4)
        self.address_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.address_var, width=50).grid(
            row=2, column=1, columnspan=3, sticky="w", padx=5, pady=4)

        # Row 3: المندوب + السيارة
        tk.Label(hf, text="اسم المندوب:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=4)
        self.driver_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.driver_var, width=18).grid(
            row=3, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="رقم السيارة:", bg=c["bg"]).grid(row=3, column=2, sticky="e", padx=5, pady=4)
        self.vehicle_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.vehicle_var, width=20).grid(
            row=3, column=3, sticky="w", padx=5, pady=4)

        # ═══════════════════════════════════════════════════
        # أدوات السطور
        # ═══════════════════════════════════════════════════
                # --- SALES_ORDER_INTEGRATION ---
        so_frame = tk.Frame(main, bg=c["bg"])
        so_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(so_frame, text="📌 أمر البيع (Sales Order):", bg=c["bg"], fg=c["primary"], font=("Arial", 10, "bold")).pack(side="right", padx=5)
        self.so_var = tk.StringVar()
        self.so_combo = ttk.Combobox(so_frame, textvariable=self.so_var, state="readonly", width=40)
        self.so_combo.pack(side="right", padx=5)
        self.so_combo.bind("<<ComboboxSelected>>", lambda e: self._on_so_change())
        make_button(so_frame, "🔄 سحب بنود الأمر", self._pull_so_lines, "info", 18).pack(side="right", padx=5)
        # --- END SALES_ORDER_INTEGRATION ---

        tb = tk.Frame(main, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=5)
        tk.Label(tb, text="الأصناف", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(
            side="right", padx=5)

        if not self.read_only:
            make_button(tb, "➕ إضافة صنف", self._add_line, "success", 14).pack(side="left", padx=3)
            make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12).pack(side="left", padx=3)
            make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12).pack(side="left", padx=3)

        tree_frame = tk.Frame(main, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الصنف", "الكمية", "الوحدة", "السعر", "الإجمالي", "السيريالات")
        widths = [35, 250, 80, 80, 100, 100, 300]
        self.tree = make_tree(tree_frame, cols, widths, 10)
        self.tree.pack(fill="both", expand=True, side="right")
        if not self.read_only:
            self.tree.bind("<Double-1>", lambda e: self._edit_line())

        # ═══════════════════════════════════════════════════
        # تفعيل read_only على الحقول
        # ═══════════════════════════════════════════════════
        if self.read_only:
            self._disable_inputs()

    def _disable_inputs(self):
        """تعطيل كل الحقول في وضع المراجعة"""
        try:
            self.cust_combo.configure(state="disabled")
        except Exception:
            pass
        try:
            self.wh_combo.configure(state="disabled")
        except Exception:
            pass
        # Iterate عبر جميع widgets لتجنب مشاكل معينة
        for widget in self.winfo_children():
            self._disable_recursive(widget)

    def _disable_recursive(self, widget):
        try:
            cls = widget.winfo_class()
            if cls in ("Entry", "TEntry", "Text"):
                try:
                    widget.configure(state="disabled")
                except Exception:
                    pass
            elif cls == "TCombobox":
                try:
                    widget.configure(state="disabled")
                except Exception:
                    pass
        except Exception:
            pass
        try:
            for child in widget.winfo_children():
                self._disable_recursive(child)
        except Exception:
            pass

    # ═══════════════════════════════════════════════════════
    # تحميل البيانات
    # ═══════════════════════════════════════════════════════
    def _load_data(self):
        conn = get_conn()
        cur = conn.cursor()

        # 1. العملاء
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND is_active=1
              AND type IN ('customer', 'both')
            ORDER BY name
        """, (self.company_id,))
        customers = cur.fetchall()
        self._cust_map = {r["name"]: r["id"] for r in customers}
        self.cust_combo.set_items([(r["id"], r["name"]) for r in customers])

        # 2. المخازن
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
                if "تام" in name or "finished" in name.lower():
                    default_wh = name
                    break
            self.wh_combo.set(default_wh)

        # 3. الأصناف
        cur.execute("""
            SELECT id, code, name, has_serial, stock, uom_id, price, cost, tax_id
            FROM items
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY code
        """, (self.company_id,))
        self._item_map = {}
        for r in cur.fetchall():
            self._item_map[f"{r['code']} - {r['name']}"] = {
                "id": r["id"], "code": r["code"], "name": r["name"],
                "has_serial": int(r["has_serial"] or 0),
                "stock": float(r["stock"] or 0),
                "uom_id": r["uom_id"],
                "price": float(r["price"] or 0),
                "cost": float(r["cost"] or 0),
                "tax_id": r["tax_id"],
            }

        # 4. الوحدات
        cur.execute("""
            SELECT id, code, name FROM uoms
            WHERE company_id=? AND is_deleted=0 ORDER BY id
        """, (self.company_id,))
        self._uom_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}

        self._load_so_orders()
        conn.close()

    def _init_new(self):
        try:
            self.note_no_var.set(generate_code_safe("receipt_notes", "RCPT-", self.company_id, pad=4))
        except Exception:
            self.note_no_var.set(f"RCPT-{datetime.now().strftime('%Y%m%d%H%M%S')}")

    def _load_note(self, nid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM receipt_notes WHERE id=?", (nid,))
        n = cur.fetchone()
        if not n:
            conn.close()
            self.destroy()
            return

        self.note_no_var.set(n["note_no"] or "")
        self.date_var.set(n["note_date"] or "")
        self.address_var.set(n["delivery_address"] or "")
        self.driver_var.set(n["driver_name"] or "")
        self.vehicle_var.set(n["vehicle_no"] or "")

        # 1. العميل
        if n["partner_id"]:
            cur.execute(
                "SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 "
                "AND type IN ('customer', 'both') ORDER BY name",
                (self.company_id,),
            )
            customers = cur.fetchall()
            self._cust_map = {r["name"]: r["id"] for r in customers}
            self.cust_combo.set_items([(r["id"], r["name"]) for r in customers])
            self.cust_combo.set_selected_id(n["partner_id"])

        # 2. المخزن
        for k, v in self._wh_map.items():
            if v == n["warehouse_id"]:
                self.wh_var.set(k)
                break

        # 3. الوحدات
        cur.execute(
            "SELECT id, code, name FROM uoms WHERE company_id=? AND is_deleted=0 ORDER BY id",
            (self.company_id,),
        )
        self._uom_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}

        # 4. الأصناف
        cur.execute(
            "SELECT id, code, name, has_serial, stock, uom_id, price, cost, tax_id "
            "FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code",
            (self.company_id,),
        )
        self._item_map = {}
        for r in cur.fetchall():
            self._item_map[f"{r['code']} - {r['name']}"] = {
                "id": r["id"], "code": r["code"], "name": r["name"],
                "has_serial": int(r["has_serial"] or 0),
                "stock": float(r["stock"] or 0),
                "uom_id": r["uom_id"],
                "price": float(r["price"] or 0),
                "cost": float(r["cost"] or 0),
                "tax_id": r["tax_id"],
            }

        # 5. السطور
        cur.execute("""
            SELECT rnl.*, i.code AS item_code, i.name AS item_name
            FROM receipt_note_lines rnl
            JOIN items i ON rnl.item_id = i.id
            WHERE rnl.note_id=?
        """, (nid,))
        self.lines = []
        for row in cur.fetchall():
            self.lines.append({
                "item_id": row["item_id"],
                "code": row["item_code"],
                "name": row["item_name"],
                "qty": float(row["quantity"] or 0),
                "uom_id": row["uom_id"],
                "price": float(row["unit_price"] or 0),
                "serial_nos": row["serial_nos"] or "",
            })

        conn.close()
        self._render_lines()

    def _on_so_change(self):
        so_label = self.so_var.get()
        if not so_label or so_label == "":
            return
        if self.lines:
            if not messagebox.askyesno("تأكيد", "سيتم مسح السطور الحالية واستبدالها بسطور أمر البيع. متابعة؟", parent=self):
                self.so_var.set("")
                return
        self._pull_so_lines()

    def _pull_so_lines(self):
        so_label = self.so_var.get()
        if not so_label: return
        
        so_id = self._so_map.get(so_label)
        if not so_id: return
        
        conn = get_conn()
        cur = conn.cursor()
        
        cur.execute("SELECT * FROM sales_order_lines WHERE order_id=? AND quantity > qty_delivered", (so_id,))
        so_lines = cur.fetchall()
        
        cur.execute("SELECT * FROM sales_orders WHERE id=?", (so_id,))
        so = cur.fetchone()
        
        lines_data = []
        for l in so_lines:
            cur.execute("SELECT code, name FROM items WHERE id=?", (l["item_id"],))
            itm = cur.fetchone()
            item_name = f"{itm['code']} - {itm['name']}" if itm else "صنف غير معروف"
            
            qty = float(l["quantity"]) - float(l["qty_delivered"] or 0)
            price = float(l["unit_price"] or 0)
            
            lines_data.append({
                "item_id": l["item_id"],
                "name": item_name,
                "qty": qty,
                "price": price,
                "uom_id": l["uom_id"],
                "serial_nos": l["serial_nos"] or ""
            })
        
        conn.close()

        if not lines_data:
            return messagebox.showwarning("تنبيه", "لا توجد كميات متبقية للتسليم في هذا الأمر", parent=self)

        self.lines = lines_data
        
        self.cust_combo.set_selected_id(so["partner_id"])
        if so["warehouse_id"]:
            for k, v in self._wh_map.items():
                if v == so["warehouse_id"]:
                    self.wh_var.set(k)
                    break
        
        self._render_lines()

    def _load_so_orders(self):
        if self.so_id:
            # إذا كان قادم من أمر بيع محدد، نعرضه فقط ونقفله
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT order_no FROM sales_orders WHERE id=?", (self.so_id,))
            row = cur.fetchone()
            conn.close()
            if row:
                self._so_map = {row["order_no"]: self.so_id}
                self.so_combo["values"] = [row["order_no"]]
                self.so_var.set(row["order_no"])
                self.so_combo.config(state="disabled")
            return

        # الكود القديم (لو فتحناه يدوياً)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, order_no FROM sales_orders
            WHERE company_id=? AND is_deleted=0 AND state IN ('draft', 'sent', 'sale') AND delivery_status IN ('no', 'pending', 'partial')
        """, (self.company_id,))
        self._so_map = {"": None}
        for r in cur.fetchall():
            self._so_map[r["order_no"]] = r["id"]
        self.so_combo["values"] = list(self._so_map.keys())
        conn.close()

    def _render_lines(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for idx, line in enumerate(self.lines, 1):
            uom_name = "-"
            for k, v in self._uom_map.items():
                if v == line.get("uom_id"):
                    uom_name = k.split(" - ")[0]
                    break
            self.tree.insert("", "end", iid=str(idx), values=(
                idx, line["name"], f"{line['qty']:,.2f}", uom_name,
                f"{line['price']:,.2f}", f"{line['qty']*line['price']:,.2f}",
                line.get("serial_nos", "").replace("\n", ", ")[:50],
            ))

    def _add_line(self):
        # [FIX] فلترة الأصناف حسب المخزن المختار
        filtered_items = self._get_items_for_selected_wh()
        ReceiptNoteLineDialog(
            self, filtered_items, self._uom_map, self._on_line_saved,
            parent_dialog=self,
        )

    def _get_items_for_selected_wh(self):
        """يرجع item_map مفلتر حسب المخزن المختار.
        لو المخزن فارغ أو لا يوجد stock → يرجع كل الأصناف (fallback)."""
        wh_name = self.wh_var.get() if hasattr(self, "wh_var") else ""
        if not wh_name or wh_name not in self._wh_map:
            return self._item_map

        wh_id = self._wh_map[wh_name]
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT i.id, i.code, i.name, i.has_serial, i.uom_id, i.price, i.cost, i.tax_id,
                       COALESCE(ws.quantity, 0) AS wh_stock
                FROM items i
                JOIN warehouse_stock ws ON ws.item_id = i.id
                WHERE ws.warehouse_id = ?
                  AND i.company_id = ?
                  AND i.is_deleted = 0 AND i.is_active = 1
                  AND ws.quantity > 0
                ORDER BY i.code
            """, (wh_id, self.company_id))
            rows = cur.fetchall()
        finally:
            conn.close()

        filtered = {}
        for r in rows:
            label = f"{r['code']} - {r['name']}"
            filtered[label] = {
                "id": r["id"], "code": r["code"], "name": r["name"],
                "has_serial": int(r["has_serial"] or 0),
                "stock": float(r["wh_stock"] or 0),
                "uom_id": r["uom_id"],
                "price": float(r["price"] or 0),
                "cost": float(r["cost"] or 0),
                "tax_id": r["tax_id"],
            }
        # لو لا يوجد stock في المخزن → fallback لكل الأصناف (لتجنب حظر المستخدم)
        if not filtered:
            print(f"[WARN] لا توجد أصناف بمخزون في المخزن {wh_id} — عرض كل الأصناف")
            return self._item_map
        return filtered

    def _edit_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            ReceiptNoteLineDialog(
                self, self._item_map, self._uom_map, self._on_line_saved,
                edit_index=idx, initial=self.lines[idx],
                parent_dialog=self,
            )

    def _on_line_saved(self, data, edit_index=None):
        # تحقق من التكرار
        if edit_index is None:
            for line in self.lines:
                if line["item_id"] == data["item_id"]:
                    messagebox.showwarning(
                        "تنبيه", "هذا الصنف موجود بالفعل في الإذن", parent=self)
                    return
        if edit_index is not None:
            self.lines[edit_index] = data
        else:
            self.lines.append(data)
        self._render_lines()

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self):
            del self.lines[idx]
            self._render_lines()

    # ═══════════════════════════════════════════════════════
    # عكس القيد
    # ═══════════════════════════════════════════════════════
    def _action_reverse(self):
        if not self.note_id:
            return
        from tkinter import simpledialog
        pwd = simpledialog.askstring(
            "موافقة المدير", "أدخل كلمة مرور المدير:", show="*", parent=self)
        if not pwd or pwd != "admin":
            messagebox.showerror("خطأ", "كلمة المرور غير صحيحة.", parent=self)
            return
        msg = "عكس قيد الإذن؟\nسيتم إرجاع السيريالات إلى المخزون."
        if not messagebox.askyesno("تأكيد", msg, parent=self):
            return
        try:
            from core.accounting_engine import reverse_entry
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT journal_entry_id FROM receipt_notes WHERE id=?", (self.note_id,))
            row = cur.fetchone()
            conn.close()
            if not row or not row["journal_entry_id"]:
                messagebox.showerror("خطأ", "لا يوجد قيد مرتبط.", parent=self)
                return
            reverse_entry(
                row["journal_entry_id"],
                reason="عكس قيد إذن تسليم",
                company_id=self.company_id,
            )
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE receipt_notes SET status='draft' WHERE id=?", (self.note_id,))
            cur.execute(
                "UPDATE item_serials SET status='in_stock' WHERE receipt_note_id=?",
                (self.note_id,),
            )
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم عكس القيد. الإذن الآن مسودة.", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)

    # ═══════════════════════════════════════════════════════
    # الحفظ
    # ═══════════════════════════════════════════════════════
    def _save_impl(self, status):
        if self.read_only:
            return
        cid = self.cust_combo.get_selected_id()
        if not cid:
            return messagebox.showwarning("تنبيه", "اختر العميل", parent=self)
        if not self.wh_var.get() or self.wh_var.get() not in self._wh_map:
            return messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
        if not self.lines:
            return messagebox.showwarning("تنبيه", "أضف صنفاً واحداً على الأقل", parent=self)

        wh_id = self._wh_map[self.wh_var.get()]
        
        conn = get_conn()
        cur = conn.cursor()

        try:
            # التحقق من تكرار رقم الإذن (إذا كان جديداً)
            if not self.note_id:
                cur.execute("SELECT id FROM receipt_notes WHERE company_id=? AND note_no=?", (self.company_id, self.note_no_var.get()))
                if cur.fetchone():
                    # إذا كان الرقم موجوداً، نضيف suffix عشوائي
                    import random
                    new_no = f"RCPT-{datetime.now().strftime('%H%M%S')}-{random.randint(100,999)}"
                    self.note_no_var.set(new_no)

            # تحقق من المخزون
            for l in self.lines:
                item_id = l["item_id"]
                qty = l["qty"]
                cur.execute(
                    "SELECT COALESCE(ws.quantity, 0) AS wh_stock "
                    "FROM warehouse_stock ws WHERE ws.warehouse_id = ? AND ws.item_id = ?",
                    (wh_id, item_id),
                )
                row = cur.fetchone()
                available = row["wh_stock"] if row else 0
                if available < qty - 0.01:
                    conn.close()
                    return messagebox.showwarning(
                        "المخزون غير كافٍ",
                        f"الصنف: {l['name']}\nالمتاح: {available:,.2f}\nالمطلوب: {qty:,.2f}",
                        parent=self,
                    )

            # حفظ الإذن
            if self.note_id:
                cur.execute("""
                    UPDATE receipt_notes SET
                        note_date=?, partner_id=?, warehouse_id=?,
                        delivery_address=?, driver_name=?, vehicle_no=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), cid, wh_id,
                    self.address_var.get() or None,
                    self.driver_var.get() or None,
                    self.vehicle_var.get() or None,
                    self.note_id,
                ))
                nid = self.note_id
                cur.execute("DELETE FROM receipt_note_lines WHERE note_id=?", (nid,))
            else:
                cur.execute("""
                    INSERT INTO receipt_notes
                    (company_id, note_no, note_date, partner_id, warehouse_id,
                     delivery_address, driver_name, vehicle_no, status)
                    VALUES (?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, self.note_no_var.get(), self.date_var.get(),
                    cid, wh_id,
                    self.address_var.get() or None,
                    self.driver_var.get() or None,
                    self.vehicle_var.get() or None,
                ))
                nid = cur.lastrowid

            for idx, l in enumerate(self.lines, 1):
                cur.execute("""
                    INSERT INTO receipt_note_lines
                    (note_id, line_no, item_id, quantity, uom_id, unit_price, serial_nos)
                    VALUES (?,?,?,?,?,?,?)
                """, (
                    nid, idx, l["item_id"], l["qty"],
                    l.get("uom_id"), l["price"], l.get("serial_nos", ""),
                ))

            conn.commit()
            
            if status == "posted":
                # 1. تأكيد أن الإذن في حالة مسودة (للسماح للمحرك بإنشاء القيد)
                cur.execute("UPDATE receipt_notes SET status='draft' WHERE id=?", (nid,))
                conn.commit()
                
                # 2. استدعاء المحرك لإنشاء القيد وخصم المخزون
                try:
                    post_receipt_note(nid, self.company_id)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل بنجاح", parent=self)
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    messagebox.showerror(
                        "خطأ في الترحيل",
                        f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}",
                        parent=self,
                    )
            else:
                messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self)

            conn.close()
            self.destroy()
            self.on_save()
            
        except Exception as e:
            try: conn.rollback()
            except: pass
            try: conn.close()
            except: pass
            messagebox.showerror("خطأ", str(e), parent=self)

# ============================================================
# DIALOG: سطر الإذن
# ============================================================
class ReceiptNoteLineDialog(tk.Toplevel):
    def __init__(self, parent, item_map, uom_map, on_save,
                 edit_index=None, initial=None, parent_dialog=None):
        super().__init__(parent)
        self.item_map = item_map
        self.uom_map = uom_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}
        self.parent_dialog = parent_dialog
        self._initial_serial_nos = self._split_serials(self.initial.get("serial_nos", ""))

        c = get_colors()
        self.title("تعديل صنف" if edit_index is not None else "إضافة صنف")
        self.geometry("700x500")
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
        self.item_combo = SearchableCombobox(f, width=45)
        self.item_combo.set_items([(info["id"], label) for label, info in self.item_map.items()])
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        self.lbl_stock = tk.Label(
            f, text="المخزون المتاح: -", bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9, "italic"))
        self.lbl_stock.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=2)
        r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("qty", 1)))
        self.qty_entry = tk.Entry(f, textvariable=self.qty_var, width=15)
        self.qty_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="السعر:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.price_var = tk.StringVar(value=str(self.initial.get("price", 0)))
        tk.Entry(f, textvariable=self.price_var, width=15).grid(
            row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        # قسم السيريالات
        self.serial_frame = tk.LabelFrame(
            f, text=" السيريالات ", bg=c["bg"], fg=c["primary"], padx=10, pady=10)
        self.serial_frame.grid(row=r, column=0, columnspan=4, sticky="we", padx=5, pady=10)

        self.serial_text = tk.Text(
            self.serial_frame, width=50, height=5, state="disabled", bg="#f0f0f0")
        self.serial_text.pack(side="right", fill="both", expand=True)

        btn_frame = tk.Frame(self.serial_frame, bg=c["bg"])
        btn_frame.pack(side="left", fill="y", padx=10)
        make_button(
            btn_frame, "🔍 اختيار السيريالات", self._open_serial_picker, "info", 18
        ).pack(pady=20)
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
                    self._on_item_change()
                    break
        if self.initial.get("serial_nos"):
            self._initial_serial_nos = self._split_serials(self.initial["serial_nos"])
            self.qty_var.set(str(len(self._initial_serial_nos)))
            self._update_serial_text()

    def _on_item_change(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id:
            return
        for info in self.item_map.values():
            if info["id"] == item_id:
                self.lbl_stock.config(
                    text=f"المخزون المتاح: {info['stock']:,.2f}",
                    fg="green" if info["stock"] > 0 else "red",
                )
                if not self.initial.get("price"):
                    self.price_var.set(str(info["price"]))
                if not info["has_serial"]:
                    self.qty_entry.config(state="normal")
                    self.serial_frame.grid_remove()
                else:
                    self.qty_entry.config(state="readonly")
                    self.serial_frame.grid()
                break

    def _open_serial_picker(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id:
            return messagebox.showwarning("تنبيه", "اختر الصنف أولاً", parent=self)
        item_info = None
        for info in self.item_map.values():
            if info["id"] == item_id:
                item_info = info
                break
        if not item_info:
            return messagebox.showwarning("تنبيه", "الصنف غير موجود", parent=self)
        if not item_info["has_serial"]:
            return messagebox.showinfo(
                "تنبيه", "هذا الصنف لا يتطلب سيريالات.", parent=self)

        # محاولة جلب wh_id من الأب (بأمان)
        wh_id = None
        try:
            pd = self.parent_dialog
            if pd is not None and hasattr(pd, "wh_var") and hasattr(pd, "_wh_map"):
                wh_name = pd.wh_var.get()
                if wh_name:
                    wh_id = pd._wh_map.get(wh_name)
        except Exception:
            wh_id = None

        picker = SerialPickerDialog(
            self, item_id, self._initial_serial_nos, self._on_serials_selected)
        picker._wh_id = wh_id

    def _on_serials_selected(self, serials):
        self._initial_serial_nos = serials
        self.qty_var.set(str(len(serials)))
        self._update_serial_text()

    def _update_serial_text(self):
        self.serial_text.config(state="normal")
        self.serial_text.delete("1.0", "end")
        self.serial_text.insert("1.0", "\n".join(self._initial_serial_nos))
        self.serial_text.config(state="disabled")

    def _split_serials(self, text):
        if not text:
            return []
        for sep in [",", ";", " "]:
            text = text.replace(sep, "\n")
        return [s.strip() for s in text.split("\n") if s.strip()]

    def _save(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id:
            return messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
        item_info = None
        for info in self.item_map.values():
            if info["id"] == item_id:
                item_info = info
                break
        if not item_info:
            return messagebox.showwarning("تنبيه", "الصنف غير موجود", parent=self)

        serials = self._initial_serial_nos
        qty = len(serials) if item_info["has_serial"] else self._safe_float(self.qty_var.get())

        if qty <= 0:
            return messagebox.showwarning("تنبيه", "الكمية يجب أن تكون أكبر من صفر", parent=self)

        if qty > item_info["stock"] + 0.01:
            return messagebox.showwarning(
                "المخزون غير كافٍ",
                f"المتاح: {item_info['stock']:,.2f}\nالمطلوب: {qty:,.2f}",
                parent=self,
            )

        if item_info["has_serial"] and not serials:
            return messagebox.showwarning("تنبيه", "يجب اختيار السيريالات أولاً", parent=self)

        if item_info["has_serial"] and len(serials) != int(qty):
            return messagebox.showwarning(
                "تنبيه",
                f"عدد السيريالات ({len(serials)}) لا يساوي الكمية ({int(qty)})",
                parent=self,
            )

        data = {
            "item_id": item_id,
            "code": item_info["code"],
            "name": item_info["name"],
            "qty": qty,
            "uom_id": item_info["uom_id"],
            "price": self._safe_float(self.price_var.get()),
            "serial_nos": "\n".join(serials),
        }
        self.on_save(data, self.edit_index)
        self.destroy()

    def _safe_float(self, text):
        try:
            return float(str(text).replace(",", "") or 0)
        except Exception:
            return 0.0


# ============================================================
# DIALOG: اختيار السيريالات
# ============================================================
class SerialPickerDialog(tk.Toplevel):
    def __init__(self, parent, item_id, initial_serials, on_save):
        super().__init__(parent)
        self.parent = parent
        self.item_id = item_id
        self.on_save = on_save
        self.company_id = getattr(parent, "company_id", 1)

        self.initial_serials = set(initial_serials)
        self.all_available = []
        self._wh_id = None

        c = get_colors()
        self.title("اختيار السيريالات")
        self.geometry("600x600")
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        self._build(c)
        self._load_serials()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=15, pady=15)

        search_frame = tk.Frame(f, bg=c["bg"])
        search_frame.pack(fill="x", pady=5)
        tk.Label(search_frame, text="🔍 بحث:", bg=c["bg"], font=("Arial", 10, "bold")).pack(
            side="right", padx=5)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self._render())
        tk.Entry(search_frame, textvariable=self.search_var, width=30).pack(
            side="right", padx=5)

        tree_frame = tk.Frame(f, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, pady=10)

        cols = ("اختيار", "السيريال", "الحالة")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="extended")
        self.tree.heading("اختيار", text="اختيار")
        self.tree.heading("السيريال", text="رقم السيريال")
        self.tree.heading("الحالة", text="الحالة")
        self.tree.column("اختيار", width=50, anchor="center")
        self.tree.column("السيريال", width=250, anchor="center")
        self.tree.column("الحالة", width=100, anchor="center")
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.bind("<Double-1>", lambda e: self._toggle_select())

        btn = tk.Frame(f, bg=c["bg"])
        btn.pack(fill="x", pady=10)
        make_button(btn, "✅ تأكيد الاختيار", self._save, "success", 18).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)
        make_button(btn, "☑️ تحديد الكل", self._select_all, "info", 15).pack(side="left", padx=10)
        make_button(btn, "☐ إلغاء التحديد", self._deselect_all, "info", 15).pack(side="left", padx=10)

        self.lbl_status = tk.Label(f, text="", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"))
        self.lbl_status.pack(fill="x", pady=5)

    def _load_serials(self):
        conn = get_conn()
        cur = conn.cursor()
        wh_id = getattr(self, "_wh_id", None)
        if wh_id:
            cur.execute("""
                SELECT id, serial_no, status, warehouse_id FROM item_serials
                WHERE company_id=? AND item_id=? AND is_deleted=0
                  AND status IN ('in_stock', 'reserved')
                  AND (warehouse_id=? OR warehouse_id IS NULL)
                ORDER BY serial_no
            """, (self.company_id, self.item_id, wh_id))
        else:
            cur.execute("""
                SELECT id, serial_no, status, warehouse_id FROM item_serials
                WHERE company_id=? AND item_id=? AND is_deleted=0
                  AND status IN ('in_stock', 'reserved')
                ORDER BY serial_no
            """, (self.company_id, self.item_id))
        self.all_available = [dict(r) for r in cur.fetchall()]
        conn.close()

        if not self.all_available:
            messagebox.showwarning(
                "لا توجد سيريالات",
                "لا توجد سيريالات متاحة لهذا الصنف.\n\n"
                "الحل:\n"
                "1. اذهب إلى (المخازن → السيريالات)\n"
                "2. أضف سيريالاً لهذا الصنف\n"
                "3. تأكد أن حالته = in_stock\n"
                "4. تأكد أن المخزن يطابق مخزن الإذن.",
                parent=self,
            )
        self._render()

    def _render(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        search = self.search_var.get().strip().lower()
        filtered = [r for r in self.all_available if not search or search in r["serial_no"].lower()]
        for r in filtered:
            mark = "☑️" if r["serial_no"] in self.initial_serials else "☐"
            self.tree.insert("", "end", iid=r["id"], values=(mark, r["serial_no"], r["status"]))
        self.lbl_status.config(
            text=f"المختار: {len(self.initial_serials)} | المتاح: {len(self.all_available)}")

    def _toggle_select(self):
        sel = self.tree.selection()
        if not sel:
            return
        for iid in sel:
            serial_no = self.tree.item(iid, "values")[1]
            if serial_no in self.initial_serials:
                self.initial_serials.remove(serial_no)
            else:
                self.initial_serials.add(serial_no)
        self._render()

    def _select_all(self):
        for r in self.all_available:
            self.initial_serials.add(r["serial_no"])
        self._render()

    def _deselect_all(self):
        self.initial_serials.clear()
        self._render()

    def _save(self):
        self.on_save(list(self.initial_serials))
        self.destroy()
