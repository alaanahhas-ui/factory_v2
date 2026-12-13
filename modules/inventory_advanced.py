# -*- coding: utf-8 -*-
"""
Factory v3 — Advanced Inventory Module (v2.1 Odoo 17 + Reports)
================================================================
- تحويلات المخازن (Stock Moves)
- تسويات المخزون (Adjustments)
- تقارير المخازن المتقدمة (Restored)
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    bind_windows_shortcuts, attach_standard_events, generate_code_safe,
    build_standard_screen, enable_tab_drag_drop,
)
from core.widgets.searchable_combo import SearchableCombobox
from core.stock_engine import apply_stock_move


STATUS_LABELS = {
    'draft': 'مسودة',
    'posted': 'مرحل',
    'cancelled': 'ملغى'
}

class AdvancedInventoryModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="📦 المخازن المتقدمة", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # Tab 1: Internal Transfers
        t1 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t1, text="🔄 تحويلات المخازن")
        TransfersTab(self.app, self.company_id, t1).build()

        # Tab 2: Inventory Adjustments
        t2 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t2, text="⚖️ تسويات المخزون")
        AdjustmentsTab(self.app, self.company_id, t2).build()

        # Tab 3: Advanced Reports (RESTORED)
        try:
            from modules.inventory_reports import InventoryReportsModule
            t3 = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(t3, text="📊 تقارير المخازن")
            InventoryReportsModule(self.app).show(parent=t3)
        except Exception as e:
            t3 = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(t3, text="⚠️ تقارير المخازن")
            tk.Label(t3, text=f"خطأ في تحميل التقارير: {e}", bg=c["bg"], fg="red").pack(pady=50)

        enable_tab_drag_drop(self.notebook)

# ============================================================
# TAB 1: INTERNAL TRANSFERS
# ============================================================
class TransfersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        # [P04-INV] Fixed duplicate print button
        screen = build_standard_screen(
            self.parent, "🔄 تحويلات المخازن", self._refresh,
            self._add, self._edit, self._delete, self._print, self._post, None
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "رقم التحويل", "التاريخ", "من مخزن", "إلى مخزن", "الحالة")
        widths = [50, 120, 100, 200, 200, 100]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree, edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add, post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT it.id, it.trans_no, it.trans_date, it.status, it.trans_type,
                   w1.name AS from_wh, w2.name AS to_wh
            FROM inventory_transactions it
            LEFT JOIN warehouses w1 ON it.warehouse_id = w1.id
            LEFT JOIN warehouses w2 ON it.to_warehouse_id = w2.id
            WHERE it.company_id=? AND it.is_deleted=0 AND it.trans_type='transfer'
            ORDER BY it.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["trans_no"], row["trans_date"],
                row["from_wh"] or "-", row["to_wh"] or "-",
                STATUS_LABELS.get(row["status"], row["status"])
            ))
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} تحويل")

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    
    def _print(self):
        from printing.report_base import export_tree_to_pdf
        import os
        if self.tree:
            pdf_path = export_tree_to_pdf(self.tree, self.title, "inv_adv", self.company_id)
            if pdf_path: os.startfile(pdf_path)

    def _add(self): TransferDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid: return
        
        # Fetch status directly from DB to be absolutely sure
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM inventory_transactions WHERE id=?", (iid,))
        r = cur.fetchone()
        conn.close()
        
        read_only = bool(r and r["status"] == 'posted')
        if read_only:
            messagebox.showinfo("مراجعة فقط", "هذا التحويل مرحّل. سيتم فتحه للقراءة فقط.", parent=self.app)
            
        TransferDialog(self.app, self.company_id, self._refresh, trans_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف التحويل؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE inventory_transactions SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر تحويلاً أولاً", parent=self.app)
        try:
            post_internal_transfer(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

# ============================================================
# TAB 2: INVENTORY ADJUSTMENTS
# ============================================================
class AdjustmentsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        # [P04-INV] Fixed duplicate print button
        screen = build_standard_screen(
            self.parent, "⚖️ تسويات المخازن", self._refresh,
            self._add, self._edit, self._delete, self._print, self._post, None
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "رقم التسوية", "التاريخ", "المخزن", "النوع", "الحالة")
        widths = [50, 120, 100, 200, 100, 100]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree, edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add, post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT it.id, it.trans_no, it.trans_date, it.status, it.trans_type,
                   w.name AS wh_name
            FROM inventory_transactions it
            LEFT JOIN warehouses w ON it.warehouse_id = w.id
            WHERE it.company_id=? AND it.is_deleted=0 AND it.trans_type IN ('adjust', 'in', 'out')
            ORDER BY it.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            type_ar = {"adjust": "تسوية", "in": "دخول", "out": "خروج"}.get(row["trans_type"], row["trans_type"])
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["trans_no"], row["trans_date"],
                row["wh_name"] or "-", type_ar,
                STATUS_LABELS.get(row["status"], row["status"])
            ))
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} تسوية")

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    
    def _print(self):
        from printing.report_base import export_tree_to_pdf
        import os
        if self.tree:
            pdf_path = export_tree_to_pdf(self.tree, self.title, "inv_adv", self.company_id)
            if pdf_path: os.startfile(pdf_path)

    def _add(self):
        from modules.inventory import AdjustmentDialog
        AdjustmentDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid: return
        
        # Fetch status directly from DB to be absolutely sure
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM inventory_transactions WHERE id=?", (iid,))
        r = cur.fetchone()
        conn.close()
        
        read_only = bool(r and r["status"] == 'posted')
        if read_only:
            messagebox.showinfo("مراجعة فقط", "هذا التحويل مرحّل. سيتم فتحه للقراءة فقط.", parent=self.app)
            
        TransferDialog(self.app, self.company_id, self._refresh, trans_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف التسوية؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE inventory_transactions SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر تسوية أولاً", parent=self.app)
        try:
            post_inventory_adjustment(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

# ============================================================
# DIALOGS (Transfer & Adjustment)
# ============================================================
class TransferDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, trans_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.trans_id = trans_id
        self.read_only = read_only
        self._wh_map = {}
        self._item_map = {}
        self._items = []
        
        c = get_colors()
        setup_dynamic_window(self, "مراجعة تحويل" if read_only else ("تعديل تحويل" if trans_id else "تحويل مخازن جديد"), 800, 600)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._load_lookups()
        self._build(c)
        
        if trans_id:
            self._load_transfer(trans_id)

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name", (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        
        cur.execute("SELECT id, code, name, cost FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code", (self.company_id,))
        self._item_map = {f"{r['code']} - {r['name']}": {"id": r["id"], "cost": float(r["cost"] or 0)} for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)
        
        # CRITICAL FIX: Completely hide save buttons if read_only
        if not self.read_only:
            make_button(btn_frame, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
            make_button(btn_frame, "✅ حفظ وترحيل", lambda: self._save("posted"), "success", 16).pack(side="left", padx=10)
        else:
            tk.Label(btn_frame, text="⚠️ وضع المراجعة فقط (لا يمكن التعديل أو الترحيل)", bg=c["bg"], fg="red", font=("Arial", 12, "bold")).pack(side="left", padx=20)
            
        make_button(btn_frame, "❌ إغلاق", self.destroy, "danger", 14).pack(side="right", padx=10)

        hf = tk.LabelFrame(self, text=" بيانات التحويل ", bg=c["bg"], fg=c["primary"], padx=10, pady=8)
        hf.pack(fill="x", padx=20, pady=10)
        
        r = 0
        tk.Label(hf, text="رقم التحويل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.trans_no_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.trans_no_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        
        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        self.date_entry = tk.Entry(hf, textvariable=self.date_var, width=15, state="disabled" if self.read_only else "normal")
        self.date_entry.grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1
        
        tk.Label(hf, text="من مخزن *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.from_var = tk.StringVar()
        self.from_combo = ttk.Combobox(hf, textvariable=self.from_var, values=list(self._wh_map.keys()), state="disabled" if self.read_only else "readonly", width=20)
        self.from_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        
        tk.Label(hf, text="إلى مخزن *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.to_var = tk.StringVar()
        self.to_combo = ttk.Combobox(hf, textvariable=self.to_var, values=list(self._wh_map.keys()), state="disabled" if self.read_only else "readonly", width=20)
        self.to_combo.grid(row=r, column=3, sticky="w", padx=5, pady=6)

        tb = tk.Frame(self, bg=c["bg"])
        tb.pack(fill="x", padx=20, pady=5)
        tk.Label(tb, text="الأصناف", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(side="right", padx=5)
        
        if not self.read_only:
            self.btn_add = make_button(tb, "➕ إضافة", self._add_item, "success", 12)
            self.btn_add.pack(side="left", padx=5)
            self.btn_edit = make_button(tb, "✏️ تعديل الكمية", self._edit_item, "warning", 14)
            self.btn_edit.pack(side="left", padx=5)
            self.btn_del = make_button(tb, "🗑️ حذف", self._del_item, "danger", 12)
            self.btn_del.pack(side="left", padx=5)
        
        tree_frame = tk.Frame(self, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=20, pady=5)
        
        cols = ("#", "الصنف", "الكمية", "تكلفة الوحدة")
        self.tree = make_tree(tree_frame, cols, [40, 300, 100, 100], 10)
        self.tree.pack(fill="both", expand=True, side="right")
        
        if not self.read_only:
            self.tree.bind("<Double-1>", lambda e: self._edit_item())
        
        self._render_items()

    def _load_transfer(self, tid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM inventory_transactions WHERE id=?", (tid,))
        t = cur.fetchone()
        if t:
            self.trans_no_var.set(t["trans_no"])
            self.date_var.set(t["trans_date"])
            for k, v in self._wh_map.items():
                if v == t["warehouse_id"]: self.from_var.set(k)
                if v == t["to_warehouse_id"]: self.to_var.set(k)
                
        cur.execute("""
            SELECT itl.*, i.code, i.name 
            FROM inventory_transaction_lines itl
            JOIN items i ON itl.item_id = i.id
            WHERE itl.transaction_id=?
        """, (tid,))
        self._items = []
        for r in cur.fetchall():
            self._items.append({
                "item_id": r["item_id"], "item_label": f"{r['code']} - {r['name']}",
                "quantity": r["quantity"], "unit_cost": r["unit_cost"]
            })
        conn.close()
        self._render_items()

    def _render_items(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        for idx, itm in enumerate(self._items, 1):
            self.tree.insert("", "end", iid=str(idx), values=(
                idx, itm["item_label"], f"{itm['quantity']:,.2f}", f"{itm['unit_cost']:,.2f}"
            ))

    def _item_dialog(self, edit_idx=None, initial=None):
        initial = initial or {}
        
        # Get current warehouse IDs
        src_wh_id = self._wh_map.get(self.from_var.get())
        dest_wh_id = self._wh_map.get(self.to_var.get())
        
        dlg = tk.Toplevel(self); dlg.title("تعديل صنف" if edit_idx is not None else "إضافة صنف")
        dlg.geometry("450x350"); dlg.grab_set(); dlg.transient(self)
        c = get_colors()
        dlg.configure(bg=c["bg"])
        
        f = tk.Frame(dlg, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        
        tk.Label(f, text="الصنف:", bg=c["bg"]).pack(anchor="e", pady=5)
        item_var = tk.StringVar(value=initial.get("item_label", ""))
        item_cb = ttk.Combobox(f, textvariable=item_var, values=list(self._item_map.keys()), width=45, state="readonly")
        item_cb.pack(pady=5)
        
        # Stock Label
        lbl_stock = tk.Label(f, text="", bg=c["bg"], fg="blue", font=("Arial", 10, "bold"))
        lbl_stock.pack(pady=5)
        
        def update_stock(event=None):
            label = item_var.get()
            if not label or label not in self._item_map:
                lbl_stock.config(text="")
                return
            item_id = self._item_map[label]["id"]
            
            src_qty = 0.0
            dest_qty = 0.0
            
            conn = get_conn()
            cur = conn.cursor()
            if src_wh_id:
                cur.execute("SELECT quantity FROM warehouse_stock WHERE warehouse_id=? AND item_id=?", (src_wh_id, item_id))
                r = cur.fetchone()
                if r: src_qty = r["quantity"]
            if dest_wh_id:
                cur.execute("SELECT quantity FROM warehouse_stock WHERE warehouse_id=? AND item_id=?", (dest_wh_id, item_id))
                r = cur.fetchone()
                if r: dest_qty = r["quantity"]
            conn.close()
            
            lbl_stock.config(text=f"المتاح في المصدر: {src_qty:,.2f} | المتاح في المستلم: {dest_qty:,.2f}")
            
        item_cb.bind("<<ComboboxSelected>>", update_stock)
        
        tk.Label(f, text="الكمية:", bg=c["bg"]).pack(anchor="e", pady=5)
        qty_var = tk.StringVar(value=str(initial.get("quantity", 1)))
        tk.Entry(f, textvariable=qty_var, width=20).pack(pady=5)
        
        def save():
            label = item_var.get()
            if not label: return
            try: qty = float(qty_var.get())
            except: return
            
            # Auto-check stock
            if src_wh_id:
                item_id = self._item_map[label]["id"]
                conn = get_conn(); cur = conn.cursor()
                cur.execute("SELECT quantity FROM warehouse_stock WHERE warehouse_id=? AND item_id=?", (src_wh_id, item_id))
                r = cur.fetchone()
                conn.close()
                available = r["quantity"] if r else 0.0
                
                # If editing, we need to add back the original quantity
                old_qty = initial.get("quantity", 0) if edit_idx is not None else 0
                
                if qty > (available + old_qty + 0.01):
                    if not messagebox.askyesno("تحذير", f"الكمية المطلوبة ({qty}) أكبر من المتاح ({available + old_qty}). هل تريد المتابعة؟ (قد يفشل الترحيل)", parent=dlg):
                        return

            itm = self._item_map[label]
            new_data = {"item_id": itm["id"], "item_label": label, "quantity": qty, "unit_cost": itm["cost"]}
            
            if edit_idx is not None:
                self._items[edit_idx] = new_data
            else:
                self._items.append(new_data)
                
            self._render_items()
            dlg.destroy()
            
        make_button(f, "💾 حفظ", save, "success", 15).pack(pady=15)
        
        # Trigger initial update if item is already selected
        if item_var.get():
            update_stock()

    def _add_item(self):
        self._item_dialog()

    def _edit_item(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر سطراً أولاً", parent=self)
        idx = int(sel[0]) - 1
        self._item_dialog(edit_idx=idx, initial=self._items[idx])

    def _del_item(self):
        sel = self.tree.selection()
        if not sel: return
        if messagebox.askyesno("تأكيد", "حذف هذا السطر؟", parent=self):
            del self._items[int(sel[0])-1]
            self._render_items()

    def _save(self, status):
        if self.read_only: return
        
        from_wh = self.from_var.get()
        to_wh = self.to_var.get()
        if not from_wh or not to_wh: return messagebox.showwarning("تنبيه", "اختر المخازن", parent=self)
        if from_wh == to_wh: return messagebox.showwarning("تنبيه", "لا يمكن التحويل لنفس المخزن", parent=self)
        if not self._items: return messagebox.showwarning("تنبيه", "أضف أصنافاً", parent=self)
            
        from_id = self._wh_map[from_wh]; to_id = self._wh_map[to_wh]
        
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.trans_id:
                tid = self.trans_id
                cur.execute("UPDATE inventory_transactions SET trans_date=?, warehouse_id=?, to_warehouse_id=? WHERE id=?", (self.date_var.get(), from_id, to_id, tid))
                cur.execute("DELETE FROM inventory_transaction_lines WHERE transaction_id=?", (tid,))
            else:
                if not self.trans_no_var.get():
                    from core.ui_helpers import generate_code_safe
                    self.trans_no_var.set(generate_code_safe("inventory_transactions", "TRF-", self.company_id, pad=4))
                cur.execute("INSERT INTO inventory_transactions (company_id, trans_no, trans_date, warehouse_id, to_warehouse_id, status) VALUES (?,?,?,?,?,'draft')", (self.company_id, self.trans_no_var.get(), self.date_var.get(), from_id, to_id))
                tid = cur.lastrowid
                
            for itm in self._items:
                cur.execute("INSERT INTO inventory_transaction_lines (transaction_id, item_id, quantity, unit_cost) VALUES (?,?,?,?)", (tid, itm["item_id"], itm["quantity"], itm["unit_cost"]))
            
            conn.commit()
            conn.close()
            
            if status == "posted":
                try:
                    post_internal_transfer(tid, self.company_id)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل بنجاح", parent=self)
                except Exception as e:
                    messagebox.showerror("خطأ في الترحيل", str(e), parent=self)
                    self.on_save() # Refresh anyway
                    self.destroy()
                    return
                    
            self.destroy()
            self.on_save()
        except Exception as e:
            if conn: conn.rollback(); conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


def post_internal_transfer(trans_id, company_id):
    from core.db import get_conn
    from core.stock_engine import apply_stock_move
    
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM inventory_transactions WHERE id=?", (trans_id,))
        t = cur.fetchone()
        if not t or t["status"] == "posted": return
        
        cur.execute("SELECT * FROM inventory_transaction_lines WHERE transaction_id=?", (trans_id,))
        lines = cur.fetchall()
        
        for line in lines:
            # Move out from source
            apply_stock_move(
                company_id=company_id, item_id=line["item_id"], 
                source_warehouse_id=t["warehouse_id"], dest_warehouse_id=None,
                quantity=line["quantity"], unit_cost=line["unit_cost"], 
                move_type="out", reference_type="inventory_transfer", 
                reference_id=trans_id, reference_no=t["trans_no"], 
                move_date=t["trans_date"], conn=conn,
                create_je=False
            )
            # Move in to destination
            apply_stock_move(
                company_id=company_id, item_id=line["item_id"], 
                source_warehouse_id=None, dest_warehouse_id=t["to_warehouse_id"],
                quantity=line["quantity"], unit_cost=line["unit_cost"], 
                move_type="in", reference_type="inventory_transfer", 
                reference_id=trans_id, reference_no=t["trans_no"], 
                move_date=t["trans_date"], conn=conn,
                create_je=False
            )
            
        cur.execute("UPDATE inventory_transactions SET status='posted' WHERE id=?", (trans_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise Exception(str(e))
    finally:
        conn.close()
