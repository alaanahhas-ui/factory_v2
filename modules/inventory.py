# -*- coding: utf-8 -*-
"""
Factory v3 — Inventory Module (v5.0 FINAL — Odoo 17 Complete)
==============================================================
Tabs (11):
  1. المخازن (Warehouses)
  2. حركات (Stock Moves — with Traceability)
  3. أرصدة (On Hand)
  4. استلامات (Receipts — Odoo)
  5. تسليمات (Deliveries — Odoo)
  6. تحويلات (Internal Transfers — Odoo)
  7. تسويات (Adjustments — Odoo)
  8. مواقع (Stock Locations — Odoo)
  9. إعادة الطلب (Reorder Rules — Odoo)
  10. أصناف (Items)
  11. أرصدة مخازن (Stock by Warehouse)
  12. Excel
  13. تقارير (Reports)
"""
import os
import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, make_label,
    setup_dynamic_window, bind_windows_shortcuts,
    attach_standard_events, generate_code_safe,
    build_standard_screen,
)


# ============================================================
# HELPERS
# ============================================================
def _state_ar(state):
    if not state:
        return "-"
    mapping = {
        "draft": "مسودة", "waiting": "بانتظار", "confirmed": "مؤكد",
        "assigned": "جاهز", "ready": "جاهز", "in_progress": "قيد التنفيذ",
        "progress": "قيد التنفيذ", "done": "مكتمل", "completed": "مكتمل",
        "posted": "مرحّل", "cancelled": "ملغى", "cancel": "ملغى",
    }
    return mapping.get(str(state).lower(), state)


MOVE_TYPE_LABELS = {
    "in": "دخول", "out": "خروج", "transfer": "تحويل",
    "adjustment": "تسوية", "scrap": "هالك",
}

WAREHOUSE_TYPE_LABELS = {
    "main": "رئيسي", "returns": "مرتجعات",
    "under_inspection": "تحت الفحص", "branch": "فرع",
    "production_floor": "أرضية إنتاج","finished_goods": "منتج تام",
}

LOCATION_USAGE_LABELS = {
    "internal": "داخلي", "view": "عرض", "supplier": "مورد",
    "customer": "عميل", "inventory": "مخزون", "production": "إنتاج",
    "transit": "عبور",
}


# ============================================================
# MAIN MODULE
# ============================================================
def _label_to_key(label, mapping):
    """Convert Arabic label back to English key."""
    for k, v in mapping.items():
        if v == label:
            return k
    return label


class InventoryModule:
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
        tk.Label(header, text="🏬 المخازن", bg=c["primary"], fg="white",
                 font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        style = ttk.Style()
        try:
            style.configure("Inv.TNotebook.Tab", font=("Arial", 9), padding=[6, 2])
        except Exception:
            pass

        notebook = ttk.Notebook(parent, style="Inv.TNotebook")
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # 1. المخازن
        tab_wh = tk.Frame(notebook, bg=c["bg"])
        notebook.add(tab_wh, text="🏬 المخازن")
        WarehousesTab(self.app, self.company_id, tab_wh).build()

        # 2. حركات
        tab_moves = tk.Frame(notebook, bg=c["bg"])
        notebook.add(tab_moves, text="📦 حركات")
        StockMovesTab(self.app, self.company_id, tab_moves).build()

        # 3. أرصدة
        tab_onhand = tk.Frame(notebook, bg=c["bg"])
        notebook.add(tab_onhand, text="📊 أرصدة")
        OnHandTab(self.app, self.company_id, tab_onhand).build()

        # 4. استلامات
        try:
            tab_rec = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_rec, text="📥 استلامات")
            ReceiptsTab(self.app, self.company_id, tab_rec).build()
        except Exception as e:
            print(f"[INV] ReceiptsTab: {e}")

        # 5. تسليمات
        try:
            tab_del = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_del, text="📤 تسليمات")
            DeliveriesTab(self.app, self.company_id, tab_del).build()
        except Exception as e:
            print(f"[INV] DeliveriesTab: {e}")

        # 6. تحويلات
        try:
            tab_int = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_int, text="🔄 تحويلات")
            InternalTransfersTab(self.app, self.company_id, tab_int).build()
        except Exception as e:
            print(f"[INV] InternalTransfersTab: {e}")

        # 7. تسويات
        try:
            tab_adj = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_adj, text="⚖️ تسويات")
            AdjustmentsTabV2(self.app, self.company_id, tab_adj).build()
        except Exception as e:
            print(f"[INV] AdjustmentsTabV2: {e}")

        # 7b. جرد (FIX_16B)
        try:
            tab_count = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_count, text="📋 جرد")
            InventoryCountTab(self.app, self.company_id, tab_count).build()
        except Exception as e:
            print(f"[INV] InventoryCountTab: {e}")

        # 8. مواقع
        try:
            tab_locs = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_locs, text="🗺️ مواقع")
            LocationsTab(self.app, self.company_id, tab_locs).build()
        except Exception as e:
            print(f"[INV] LocationsTab: {e}")

        # 9. إعادة الطلب
        try:
            tab_rules = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_rules, text="⚙️ إعادة الطلب")
            ReorderRulesTab(self.app, self.company_id, tab_rules).build()
        except Exception as e:
            print(f"[INV] ReorderRulesTab: {e}")

        # 10. أصناف
        try:
            from modules.items import ItemsModule
            tab_items = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_items, text="📦 أصناف")
            ItemsModule(self.app).show(parent=tab_items)
        except Exception as e:
            print(f"[INV] ItemsModule: {e}")

        # 11. أرصدة مخازن
        try:
            from modules.stock_by_warehouse import StockByWarehouseTab
            tab_whr = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_whr, text="📊 أرصدة مخازن")
            StockByWarehouseTab(self.app, self.company_id, tab_whr).build()
        except Exception as e:
            print(f"[INV] StockByWarehouseTab: {e}")

        # 12. Excel
        try:
            from modules.inventory_excel_io import show_all as show_excel_io
            tab_ex = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_ex, text="📤📥 Excel")
            show_excel_io(tab_ex, self.app, self.company_id)
        except Exception as e:
            print(f"[INV] Excel: {e}")

        # 13. تقارير
        try:
            from modules.inventory_reports import InventoryReportsModule
            tab_rep = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab_rep, text="📊 تقارير")
            InventoryReportsModule(self.app).show(parent=tab_rep)
        except Exception as e:
            print(f"[INV] Reports: {e}")


# ============================================================
# TAB 1: WAREHOUSES
# ============================================================
class WarehousesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "➕ مخزن جديد", self._add, "success", 16).pack(side="right", padx=3)
        make_button(bar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(bar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الكود", "الاسم", "النوع", "الموقع", "نشط")
        self.tree = make_tree(tf, cols, [50, 100, 220, 120, 180, 60], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM warehouses WHERE company_id=? AND is_deleted=0 ORDER BY code",
                    (self.company_id,))
        for r in cur.fetchall():
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["code"], r["name"],
                WAREHOUSE_TYPE_LABELS.get(r["warehouse_type"], r["warehouse_type"]),
                r["location"] or "-",
                "✓" if r["is_active"] else "✗"))
        conn.close()

    def _add(self): WarehouseDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر مخزناً", parent=self.app)
        WarehouseDialog(self.app, self.company_id, self._refresh, int(sel[0]))
    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE warehouses SET is_deleted=1 WHERE id=?", (int(sel[0]),))
            conn.commit(); conn.close(); self._refresh()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self.app)


class WarehouseDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, wh_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id
        self.on_save = on_save; self.wh_id = wh_id
        c = get_colors()
        self.title("تعديل مخزن" if wh_id else "مخزن جديد")
        self.geometry("700x550"); self.configure(bg=c["bg"])
        self.transient(app); self.grab_set()
        self._build(c)
        # Auto-generate code (if not editing)
        if not self.wh_id:
            try:
                self.code_var.set(generate_code_safe('warehouses', 'WH-', self.company_id, pad=3))
            except Exception:
                self.code_var.set('WH-' + datetime.now().strftime('%H%M%S'))
        if wh_id: self._load()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        r = 0
        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25).grid(row=r, column=1, sticky="w", padx=5)
        tk.Label(f, text="النوع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5)
        self.type_var = tk.StringVar(value="main")
        ttk.Combobox(f, textvariable=self.type_var,
                     values=list(WAREHOUSE_TYPE_LABELS.values()),
                     state="readonly", width=20).grid(row=r, column=3, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="الاسم *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_var, width=55).grid(row=r, column=1, columnspan=3, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="الموقع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.location_var = tk.StringVar()
        tk.Entry(f, textvariable=self.location_var, width=55).grid(row=r, column=1, columnspan=3, sticky="w", padx=5)
        r += 1
        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=10)
        bf = tk.Frame(self, bg=c["bg"]); bf.pack(fill="x", pady=10)
        make_button(bf, "💾 حفظ", self._save, "success", 16).pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger", 12).pack(side="right", padx=10)

    def _load(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM warehouses WHERE id=?", (self.wh_id,))
        w = cur.fetchone()
        if w:
            self.code_var.set(w["code"] or "")
            self.name_var.set(w["name"] or "")
            self.type_var.set(WAREHOUSE_TYPE_LABELS.get(w["warehouse_type"], w["warehouse_type"]))
            self.location_var.set(w["location"] or "")
            self.active_var.set(int(w["is_active"] or 1))
        conn.close()

    def _save(self):
        if not self.code_var.get() or not self.name_var.get():
            return messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
        
        # Convert Arabic label to key
        type_key = self.type_var.get()
        for k, v in WAREHOUSE_TYPE_LABELS.items():
            if v == type_key:
                type_key = k
                break
        
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.wh_id:
                cur.execute("""UPDATE warehouses SET code=?, name=?, warehouse_type=?,
                    location=?, is_active=?, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                    (self.code_var.get(), self.name_var.get(), type_key,
                     self.location_var.get() or None, self.active_var.get(), self.wh_id))
            else:
                cur.execute("""INSERT INTO warehouses
                    (company_id, code, name, warehouse_type, location, is_active)
                    VALUES (?,?,?,?,?,?)""",
                    (self.company_id, self.code_var.get(), self.name_var.get(),
                     type_key, self.location_var.get() or None,
                     self.active_var.get()))
            conn.commit(); conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            if self.on_save:
                self.on_save()
        except Exception as e:
            conn.rollback(); conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 2: STOCK MOVES (with Traceability)
# ============================================================
class StockMovesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)
        tk.Label(bar, text="💡 نقرة مزدوجة = تتبع",
                 bg=c["bg"], fg=c["text_muted"],
                 font=("Arial", 9, "italic")).pack(side="left", padx=10)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("ID", "التاريخ", "النوع", "الصنف", "المستودع", "الكمية",
                "سعر الوحدة", "الإجمالي", "المرجع")
        self.tree = make_tree(tf, cols,
                              [50, 100, 90, 220, 140, 90, 90, 100, 130], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._trace())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT sm.*, i.name AS item_name, i.code AS item_code,
                          w.name AS wh_name
            FROM stock_moves sm
            LEFT JOIN items i ON sm.item_id = i.id
            LEFT JOIN warehouses w ON sm.warehouse_id = w.id
            WHERE sm.company_id=? AND sm.is_deleted=0
            ORDER BY sm.id DESC LIMIT 1000""", (self.company_id,))
        for r in cur.fetchall():
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["move_date"] or "",
                MOVE_TYPE_LABELS.get(r["move_type"], r["move_type"]),
                f"{r['item_code'] or ''} - {r['item_name'] or ''}",
                r["wh_name"] or "-",
                f"{r['quantity'] or 0:,.2f}",
                f"{r['unit_cost'] or 0:,.2f}",
                f"{r['total_cost'] or 0:,.2f}",
                r["reference_no"] or r["reference_type"] or "-"))
        conn.close()

    def _trace(self):
        sel = self.tree.selection()
        if sel:
            MoveTraceWindow(self.app, self.company_id, int(sel[0]))


# ============================================================
# TAB 3: ON HAND
# ============================================================
class OnHandTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الكود", "الصنف", "المخزون", "التكلفة", "القيمة", "الحد الأدنى")
        self.tree = make_tree(tf, cols, [50, 120, 260, 100, 100, 120, 100], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT id, code, name, stock, cost, min_stock
            FROM items
            WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code""",
            (self.company_id,))
        for r in cur.fetchall():
            stock = float(r["stock"] or 0)
            cost = float(r["cost"] or 0)
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["code"], r["name"],
                f"{stock:,.2f}", f"{cost:,.2f}", f"{stock*cost:,.2f}",
                f"{r['min_stock'] or 0:,.2f}"))
        conn.close()


# ============================================================
# ItemLineDialog
# ============================================================
class ItemLineDialog(tk.Toplevel):
    def __init__(self, parent, item_map, initial=None, on_save=None, current_warehouse_id=None):
        super().__init__(parent)
        self.item_map = item_map
        self.current_warehouse_id = current_warehouse_id
        self.on_save = on_save
        init = initial or {}
        self.title("تعديل صنف" if initial else "إضافة صنف")
        self.geometry("480x280"); self.grab_set(); self.transient(parent)
        c = get_colors(); self.configure(bg=c["bg"])

        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(f, text="الصنف:", bg=c["bg"], font=("Arial", 10, "bold")).pack(anchor="e", pady=4)
        self.iv = tk.StringVar(value=init.get("label", ""))
        cb = ttk.Combobox(f, textvariable=self.iv, values=list(item_map.keys()),
                          state="readonly", width=48)
        cb.pack(pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_item())

        self.stock_lbl = tk.Label(f, text="", bg=c["bg"], fg="blue", font=("Arial", 9, "bold"))
        self.stock_lbl.pack(anchor="e", pady=2)

        tk.Label(f, text="الكمية:", bg=c["bg"]).pack(anchor="e", pady=4)
        self.qv = tk.StringVar(value=str(init.get("qty", 1)))
        tk.Entry(f, textvariable=self.qv, width=20).pack(pady=4)

        tk.Label(f, text="سعر الوحدة:", bg=c["bg"]).pack(anchor="e", pady=4)
        self.cv = tk.StringVar(value=str(init.get("cost", 0)))
        tk.Entry(f, textvariable=self.cv, width=20).pack(pady=4)

        bf = tk.Frame(self, bg=c["bg"]); bf.pack(fill="x", pady=10)
        make_button(bf, "💾 حفظ", self._ok, "success", 14).pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger", 12).pack(side="right", padx=10)

        if initial:
            self._on_item()

    def _on_item(self):
        if self.iv.get() in self.item_map:
            item_info = self.item_map[self.iv.get()]
            self.cv.set(str(item_info["cost"]))
            # Fetch stock
            if self.current_warehouse_id:
                try:
                    from core.db import get_conn
                    conn = get_conn(); cur = conn.cursor()
                    cur.execute("SELECT quantity FROM warehouse_stock WHERE company_id=? AND warehouse_id=? AND item_id=?",
                                (1, self.current_warehouse_id, item_info["id"]))
                    row = cur.fetchone()
                    conn.close()
                    qty = row["quantity"] if row else 0
                    self.stock_lbl.config(text=f"المتاح في المخزن: {qty:,.2f}")
                except Exception as e:
                    self.stock_lbl.config(text=f"خطأ في جلب الرصيد: {e}")
            else:
                self.stock_lbl.config(text="")

    def _ok(self):
        if not self.iv.get():
            return messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
        try:
            qty = float(self.qv.get()); cost = float(self.cv.get())
        except Exception:
            return messagebox.showwarning("تنبيه", "أرقام غير صحيحة", parent=self)
        if self.on_save:
            self.on_save({
                "item_id": self.item_map[self.iv.get()]["id"],
                "label": self.iv.get(), "qty": qty, "cost": cost,
            })
        self.destroy()


# ============================================================
# PickingForm (Odoo 17 style)
# ============================================================
class PickingForm(tk.Toplevel):
    def __init__(self, app=None, company_id=1, on_save=None, pick_type="internal", picking_id=None):

        if app is None: app = tk.Toplevel()
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.pick_type = pick_type
        self.picking_id = picking_id
        self.read_only = False
        self._items = []; self._wh_map = {}; self._item_map = {}
        self._partner_map = {}; self._loc_map = {}

        c = get_colors()
        title_map = {"incoming": "استلام", "outgoing": "تسليم", "internal": "تحويل داخلي"}
        self.title(("تعديل " if picking_id else "جديد ") + title_map[pick_type])
        self.geometry("1100x700"); self.configure(bg=c["bg"])
        self.transient(app); self.grab_set()

        self._load_lookups()
        self._build(c)
        if picking_id:
            self._load_picking()
            self._apply_read_only()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0",
                    (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}

        cur.execute("SELECT id, code, name, cost FROM items WHERE company_id=? AND is_deleted=0",
                    (self.company_id,))
        self._item_map = {f"{r['code']} - {r['name']}":
                          {"id": r["id"], "cost": float(r["cost"] or 0)}
                          for r in cur.fetchall()}

        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 ORDER BY name",
                    (self.company_id,))
        self._partner_map = {"": None}
        for r in cur.fetchall():
            self._partner_map[r["name"]] = r["id"]

        try:
            cur.execute("SELECT id, code, name FROM stock_locations WHERE company_id=? AND is_deleted=0 ORDER BY code",
                        (self.company_id,))
            self._loc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        except Exception:
            self._loc_map = {}
        conn.close()

    def _build(self, c):
        h = tk.Frame(self, bg=c["primary"], height=55)
        h.pack(fill="x"); h.pack_propagate(False)
        self.lbl_name = tk.Label(h, text="— جديد —", bg=c["primary"],
                                  fg="white", font=("Arial", 14, "bold"))
        self.lbl_name.pack(side="right", padx=15, pady=10)
        self.lbl_state = tk.Label(h, text="مسودة", bg=c["primary"],
                                   fg="white", font=("Arial", 11, "bold"))
        self.lbl_state.pack(side="left", padx=15, pady=10)

        hf = tk.Frame(self, bg=c["bg"]); hf.pack(fill="x", padx=20, pady=10)
        r = 0
        # # FIX_20: internal transfer without partner/warehouse for internal: "من مخزن" and "إلى مخزن"
        if self.pick_type == "internal":
            tk.Label(hf, text="من مخزن:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=4)
            self.wh_var = tk.StringVar()
            ttk.Combobox(hf, textvariable=self.wh_var, values=list(self._wh_map.keys()),
                         state="readonly", width=32).grid(row=r, column=1, sticky="w", padx=5)
            tk.Label(hf, text="إلى مخزن:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=2, sticky="e", padx=5)
            self.to_wh_var = tk.StringVar()
            ttk.Combobox(hf, textvariable=self.to_wh_var, values=list(self._wh_map.keys()),
                         state="readonly", width=32).grid(row=r, column=3, sticky="w", padx=5)
            r += 1
            tk.Label(hf, text="التاريخ:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
            self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
            tk.Entry(hf, textvariable=self.date_var, width=15).grid(row=r, column=1, sticky="w", padx=5)
            tk.Label(hf, text="المرجع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5)
            self.origin_var = tk.StringVar()
            tk.Entry(hf, textvariable=self.origin_var, width=15).grid(row=r, column=3, sticky="w", padx=5)
        else:
            # incoming/outgoing: keep partner and warehouse
            pl = "المورد" if self.pick_type == "incoming" else "العميل"
            tk.Label(hf, text=pl + ":", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=4)
            self.partner_var = tk.StringVar()
            ttk.Combobox(hf, textvariable=self.partner_var, values=list(self._partner_map.keys()),
                         state="readonly", width=32).grid(row=r, column=1, sticky="w", padx=5)
            tk.Label(hf, text="التاريخ:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5)
            self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
            tk.Entry(hf, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5)
            r += 1
            tk.Label(hf, text="المستودع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
            self.wh_var = tk.StringVar()
            ttk.Combobox(hf, textvariable=self.wh_var, values=list(self._wh_map.keys()),
                         state="readonly", width=32).grid(row=r, column=1, sticky="w", padx=5)
            tk.Label(hf, text="المرجع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5)
            self.origin_var = tk.StringVar()
            tk.Entry(hf, textvariable=self.origin_var, width=15).grid(row=r, column=3, sticky="w", padx=5)

        ibar = tk.Frame(self, bg=c["bg"]); ibar.pack(fill="x", padx=20, pady=(15, 5))
        make_button(ibar, "➕ إضافة صنف", self._add_item, "success", 14).pack(side="right", padx=3)
        make_button(ibar, "✏️ تعديل", self._edit_item, "warning", 12).pack(side="right", padx=3)
        make_button(ibar, "🗑️ حذف", self._del_item, "danger", 12).pack(side="right", padx=3)

        tf = tk.Frame(self, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=20, pady=5)
        cols = ("#", "الصنف", "الكمية", "سعر الوحدة", "الإجمالي")
        self.items_tree = make_tree(tf, cols, [40, 380, 100, 120, 120], 10)
        self.items_tree.pack(fill="both", expand=True, side="right")
        self.items_tree.bind("<Double-1>", lambda e: self._edit_item())

        bf = tk.Frame(self, bg=c["bg"]); bf.pack(fill="x", pady=12)
        self.btn_save_draft = make_button(bf, "💾 حفظ كمسودة", lambda: self._save("draft"),
                    "primary", 16)
        self.btn_save_draft.pack(side="right", padx=6)
        self.btn_save_post = make_button(bf, "✅ حفظ وترحيل", lambda: self._save("posted"),
                    "success", 16)
        self.btn_save_post.pack(side="right", padx=6)
        self.btn_cancel = make_button(bf, "❌ إلغاء", self.destroy, "danger", 12)
        self.btn_cancel.pack(side="left", padx=6)

    def _apply_read_only(self):
        if not self.read_only:
            return
        try:
            self.btn_save_draft.config(state="disabled")
            self.btn_save_post.config(state="disabled")
        except Exception:
            pass
        c = get_colors()
        msg = tk.Frame(self, bg="#FFF3CD")
        msg.pack(fill="x", padx=20, pady=(5, 0))
        tk.Label(msg,
                 text="⚠️ هذا المستند تم ترحيله — للقراءة فقط",
                 bg="#FFF3CD", fg="#856404",
                 font=("Arial", 10, "bold")).pack(side="right", padx=10, pady=8)

    def _load_picking(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM stock_pickings WHERE id=?", (self.picking_id,))
        p = cur.fetchone()
        if not p:
            conn.close(); self.destroy(); return
        if (p["state"] or "").lower() in ("done", "posted", "completed", "cancelled", "cancel"):
            self.read_only = True
        self.lbl_name.config(text=p["name"])
        self.lbl_state.config(text=_state_ar(p["state"]))
        self.date_var.set(p["scheduled_date"] or "")
        self.origin_var.set(p["origin"] or "")
        if p["partner_name"]:
            self.partner_var.set(p["partner_name"])
        for n, wid in self._wh_map.items():
            if wid == p["warehouse_id"]:
                self.wh_var.set(n); break

        cur.execute("""SELECT sml.item_id, sml.quantity,
                          COALESCE(sml.unit_cost, i.cost, 0) AS unit_cost,
                          i.name, i.code
            FROM stock_move_lines sml
            JOIN items i ON sml.item_id = i.id
            WHERE sml.picking_id=?""", (self.picking_id,))
        for r in cur.fetchall():
            self._items.append({
                "item_id": r["item_id"],
                "label": f"{r['code']} - {r['name']}",
                "qty": float(r["quantity"] or 0),
                "cost": float(r["unit_cost"] or 0),
            })
        self._render_items()
        conn.close()

    def _add_item(self):
        wh_id = None
        if self.pick_type == "internal":
            wh_name = self.wh_var.get()
            if wh_name:
                wh_id = self._wh_map.get(wh_name)
        else:
            wh_name = self.wh_var.get()
            if wh_name:
                wh_id = self._wh_map.get(wh_name)
        
        dlg = ItemLineDialog(self, self._item_map, on_save=self._add_item_cb, current_warehouse_id=wh_id)
        self.wait_window(dlg)

    def _add_item_cb(self, data):
        self._items.append(data); self._render_items()

    def _edit_item(self):
        sel = self.items_tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        dlg = ItemLineDialog(self, self._item_map, initial=self._items[idx],
                             on_save=lambda d: self._edit_item_cb(idx, d))
        self.wait_window(dlg)

    def _edit_item_cb(self, idx, data):
        self._items[idx] = data; self._render_items()

    def _del_item(self):
        sel = self.items_tree.selection()
        if not sel: return
        del self._items[int(sel[0]) - 1]
        self._render_items()

    def _render_items(self):
        for r in self.items_tree.get_children(): self.items_tree.delete(r)
        for i, it in enumerate(self._items, 1):
            tot = it["qty"] * it["cost"]
            self.items_tree.insert("", "end", iid=str(i), values=(
                i, it["label"], f"{it['qty']:,.2f}",
                f"{it['cost']:,.2f}", f"{tot:,.2f}"))

    def _save(self, state):
        if self.read_only:
            return messagebox.showwarning("تنبيه", "هذا المستند مرحّل — لا يمكن التعديل", parent=self)
        if self.pick_type == "internal":
            src_name = self.wh_var.get()
            dst_name = self.to_wh_var.get()
            if not src_name or not dst_name:
                return messagebox.showwarning("تنبيه", "اختر من مخزن وإلى مخزن", parent=self)
            if src_name == dst_name:
                return messagebox.showwarning("تنبيه", "لا يمكن التحويل من وإلى نفس المخزن", parent=self)
            src_id = self._wh_map[src_name]
            dst_id = self._wh_map[dst_name]
        else:
            if not self.wh_var.get() or not self._items:
                return messagebox.showwarning("تنبيه", "اختر المستودع وأضف أصنافاً", parent=self)
            src_id = None
            dst_id = self._wh_map[self.wh_var.get()]

        if not self._items:
            return messagebox.showwarning("تنبيه", "أضف أصنافاً أولاً", parent=self)

        conn = get_conn(); cur = conn.cursor()
        try:
            from core.stock_engine import apply_stock_move
            from core.ui_helpers import generate_code_safe

            today = datetime.now().strftime("%Y-%m-%d")
            ref_no = generate_code_safe("stock_moves", "INT-", self.company_id, 5) if self.pick_type == "internal" else self.lbl_name.cget("text")

            for it in self._items:
                if self.pick_type == "internal":
                    apply_stock_move(
                        company_id=self.company_id,
                        item_id=it["item_id"],
                        source_warehouse_id=src_id,
                        dest_warehouse_id=dst_id,
                        quantity=it["qty"],
                        unit_cost=it["cost"],
                        move_type="transfer",
                        reference_type="internal_transfer",
                        reference_id=0,
                        reference_no=ref_no,
                        move_date=today,
                        notes=f"تحويل داخلي من {src_name} إلى {dst_name}",
                        conn=conn,
                        create_je=False,
                    )
                elif self.pick_type == "incoming":
                    apply_stock_move(
                        company_id=self.company_id,
                        item_id=it["item_id"],
                        source_warehouse_id=None,
                        dest_warehouse_id=dst_id,
                        quantity=it["qty"],
                        unit_cost=it["cost"],
                        move_type="in",
                        reference_type="stock_picking",
                        reference_id=0,
                        reference_no=ref_no,
                        move_date=today,
                        notes=f"استلام - {ref_no}",
                        conn=conn,
                        create_je=False,
                    )
                else:  # outgoing
                    apply_stock_move(
                        company_id=self.company_id,
                        item_id=it["item_id"],
                        source_warehouse_id=dst_id,
                        dest_warehouse_id=None,
                        quantity=it["qty"],
                        unit_cost=it["cost"],
                        move_type="out",
                        reference_type="stock_picking",
                        reference_id=0,
                        reference_no=ref_no,
                        move_date=today,
                        notes=f"تسليم - {ref_no}",
                        conn=conn,
                        create_je=False,
                    )

            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self)
            self.destroy()
            if self.on_save:
                self.on_save()
        except Exception as e:
            try: conn.rollback(); conn.close()
            except: pass
            messagebox.showerror("خطأ", str(e), parent=self)


class PickingTraceWindow(tk.Toplevel):
    def __init__(self, app, company_id, picking_id):
        super().__init__(app)
        self.title(f"تتبع الحركة #{picking_id}")
        self.geometry("820x520"); self.transient(app)
        c = get_colors(); self.configure(bg=c["bg"])

        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=10, pady=10)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM stock_pickings WHERE id=?", (picking_id,))
        pick = cur.fetchone()

        f1 = tk.Frame(nb); nb.add(f1, text="📋 بيانات")
        if pick:
            info = "الرقم: {}\nالحالة: {}\nالتاريخ: {}\nالمرجع: {}\nالشريك: {}\nJE ID: {}".format(
                pick["name"], _state_ar(pick["state"]),
                pick["scheduled_date"] or "-", pick["origin"] or "-",
                pick["partner_name"] or "-", pick["journal_entry_id"] or "-")
            tk.Label(f1, text=info, bg=c["bg"], justify="right",
                     font=("Courier", 11)).pack(padx=20, pady=20, anchor="e")

        f2 = tk.Frame(nb); nb.add(f2, text="📦 الحركات")
        cur.execute("""SELECT sm.*, i.name AS item_name
            FROM stock_moves sm JOIN items i ON sm.item_id = i.id
            WHERE sm.picking_id=?""", (picking_id,))
        t2 = make_tree(f2, ("الصنف", "الكمية", "التكلفة", "الإجمالي"),
                       [250, 100, 100, 100], 10)
        t2.pack(fill="both", expand=True, side="right")
        for m in cur.fetchall():
            t2.insert("", "end", values=(
                m["item_name"], f"{m['quantity']:,.2f}",
                f"{m['unit_cost']:,.2f}", f"{m['total_cost']:,.2f}"))

        f3 = tk.Frame(nb); nb.add(f3, text="📒 القيد")
        if pick and pick["journal_entry_id"]:
            cur.execute("""SELECT jl.debit, jl.credit, coa.name AS acc_name
                FROM journal_lines jl
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE jl.entry_id=?""", (pick["journal_entry_id"],))
            t3 = make_tree(f3, ("الحساب", "مدين", "دائن"), [300, 100, 100], 10)
            t3.pack(fill="both", expand=True, side="right")
            for jl in cur.fetchall():
                t3.insert("", "end", values=(
                    jl["acc_name"],
                    f"{jl['debit']:,.2f}", f"{jl['credit']:,.2f}"))
        conn.close()


# ============================================================
# ReceiptsTab
# ============================================================
class ReceiptsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "➕ استلام جديد", self._add, "success", 16).pack(side="right", padx=3)
        make_button(bar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(bar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(bar, "✅ ترحيل", self._post, "primary", 12).pack(side="right", padx=3)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الرقم", "التاريخ", "المورد", "المستودع", "المرجع", "الحالة", "JE")
        self.tree = make_tree(tf, cols, [50, 150, 100, 200, 120, 120, 100, 60], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._trace())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT sp.*, w.name AS wh_name
            FROM stock_pickings sp
            LEFT JOIN stock_picking_types spt ON sp.picking_type_id = spt.id
            LEFT JOIN warehouses w ON sp.warehouse_id = w.id
            WHERE sp.company_id=? AND spt.code_type='incoming' AND sp.is_deleted=0
            ORDER BY sp.id DESC LIMIT 500""", (self.company_id,))
        for r in cur.fetchall():
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["name"], r["scheduled_date"] or "",
                r["partner_name"] or "-", r["wh_name"] or "-",
                r["origin"] or "-", _state_ar(r["state"]),
                "✓" if r["journal_entry_id"] else "-"))
        conn.close()

    def _add(self): PickingForm(self.app, self.company_id, None, "incoming")
    def _edit(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر", parent=self.app)
        PickingForm(self.app, self.company_id, self._refresh, "incoming", int(sel[0]))
    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if self._is_posted(int(sel[0])):
            return messagebox.showwarning("تنبيه",
                "لا يمكن حذف مستند مرحّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE stock_pickings SET is_deleted=1 WHERE id=?", (int(sel[0]),))
            conn.commit(); conn.close(); self._refresh()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self.app)
    def _is_posted(self, pick_id):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT state FROM stock_pickings WHERE id=?", (pick_id,))
        r = cur.fetchone()
        conn.close()
        if not r: return False
        return (r["state"] or "").lower() in ("done", "posted", "completed", "cancelled", "cancel")
    def _post(self):
        sel = self.tree.selection()
        if not sel: return
        try:
            from core.accounting_engine import post_stock_picking
            post_stock_picking(int(sel[0]), self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app); self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)
    def _trace(self):
        sel = self.tree.selection()
        if sel: PickingTraceWindow(self.app, self.company_id, int(sel[0]))


# ============================================================
# DeliveriesTab
# ============================================================
class DeliveriesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "➕ تسليم جديد", self._add, "success", 16).pack(side="right", padx=3)
        make_button(bar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(bar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(bar, "✅ ترحيل", self._post, "primary", 12).pack(side="right", padx=3)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الرقم", "التاريخ", "العميل", "المستودع", "المرجع", "الحالة", "JE")
        self.tree = make_tree(tf, cols, [50, 150, 100, 200, 120, 120, 100, 60], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._trace())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT sp.*, w.name AS wh_name
            FROM stock_pickings sp
            LEFT JOIN stock_picking_types spt ON sp.picking_type_id = spt.id
            LEFT JOIN warehouses w ON sp.warehouse_id = w.id
            WHERE sp.company_id=? AND spt.code_type='outgoing' AND sp.is_deleted=0
            ORDER BY sp.id DESC LIMIT 500""", (self.company_id,))
        for r in cur.fetchall():
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["name"], r["scheduled_date"] or "",
                r["partner_name"] or "-", r["wh_name"] or "-",
                r["origin"] or "-", _state_ar(r["state"]),
                "✓" if r["journal_entry_id"] else "-"))
        conn.close()

    def _add(self): PickingForm(self.app, self.company_id, None, "outgoing")
    def _edit(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر", parent=self.app)
        PickingForm(self.app, self.company_id, self._refresh, "outgoing", int(sel[0]))
    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if self._is_posted(int(sel[0])):
            return messagebox.showwarning("تنبيه",
                "لا يمكن حذف مستند مرحّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE stock_pickings SET is_deleted=1 WHERE id=?", (int(sel[0]),))
            conn.commit(); conn.close(); self._refresh()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self.app)
    def _is_posted(self, pick_id):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT state FROM stock_pickings WHERE id=?", (pick_id,))
        r = cur.fetchone()
        conn.close()
        if not r: return False
        return (r["state"] or "").lower() in ("done", "posted", "completed", "cancelled", "cancel")
    def _post(self):
        sel = self.tree.selection()
        if not sel: return
        try:
            from core.accounting_engine import post_stock_picking
            post_stock_picking(int(sel[0]), self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app); self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)
    def _trace(self):
        sel = self.tree.selection()
        if sel: PickingTraceWindow(self.app, self.company_id, int(sel[0]))


# ============================================================
# InternalTransfersTab
# ============================================================
class InternalTransfersTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "➕ تحويل جديد", self._add, "success", 16).pack(side="right", padx=3)
        make_button(bar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(bar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(bar, "✅ ترحيل", self._post, "primary", 12).pack(side="right", padx=3)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الرقم", "التاريخ", "من مخزن", "إلى مخزن", "الحالة", "JE")
        self.tree = make_tree(tf, cols, [50, 150, 100, 160, 160, 100, 60], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._trace())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT sp.*, w1.name AS from_wh, w2.name AS to_wh
            FROM stock_pickings sp
            LEFT JOIN stock_picking_types spt ON sp.picking_type_id = spt.id
            LEFT JOIN stock_locations sl1 ON sp.src_location_id = sl1.id
            LEFT JOIN stock_locations sl2 ON sp.dest_location_id = sl2.id
            LEFT JOIN warehouses w1 ON sl1.warehouse_id = w1.id
            LEFT JOIN warehouses w2 ON sl2.warehouse_id = w2.id
            WHERE sp.company_id=? AND spt.code_type='internal' AND sp.is_deleted=0
            ORDER BY sp.id DESC LIMIT 500""", (self.company_id,))
        for r in cur.fetchall():
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["name"], r["scheduled_date"] or "",
                r["from_wh"] or "-", r["to_wh"] or "-",
                _state_ar(r["state"]), "✓" if r["journal_entry_id"] else "-"))
        conn.close()

    def _add(self): PickingForm(self.app, self.company_id, None, "internal", None)
    def _edit(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر", parent=self.app)
        PickingForm(self.app, self.company_id, self._refresh, "internal", int(sel[0]))
    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if self._is_posted(int(sel[0])):
            return messagebox.showwarning("تنبيه",
                "لا يمكن حذف مستند مرحّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE stock_pickings SET is_deleted=1 WHERE id=?", (int(sel[0]),))
            conn.commit(); conn.close(); self._refresh()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self.app)
    def _is_posted(self, pick_id):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT state FROM stock_pickings WHERE id=?", (pick_id,))
        r = cur.fetchone()
        conn.close()
        if not r: return False
        return (r["state"] or "").lower() in ("done", "posted", "completed", "cancelled", "cancel")
    def _post(self):
        sel = self.tree.selection()
        if not sel: return
        try:
            from core.accounting_engine import post_stock_picking
            post_stock_picking(int(sel[0]), self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app); self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)
    def _trace(self):
        sel = self.tree.selection()
        if sel: PickingTraceWindow(self.app, self.company_id, int(sel[0]))


# ============================================================
# AdjustmentsTabV2
# ============================================================
class AdjustmentsTabV2:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "➕ تسوية جديدة", self._add, "success", 16).pack(side="right", padx=3)
        make_button(bar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(bar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(bar, "✅ ترحيل", self._post, "primary", 12).pack(side="right", padx=3)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الرقم", "التاريخ", "المستودع", "الحالة", "JE")
        self.tree = make_tree(tf, cols, [50, 150, 100, 200, 100, 60], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._trace())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT it.*, w.name AS wh_name
            FROM inventory_transactions it
            LEFT JOIN warehouses w ON it.warehouse_id = w.id
            WHERE it.company_id=? AND it.trans_type='adjust' AND it.is_deleted=0
            ORDER BY it.id DESC LIMIT 500""", (self.company_id,))
        for r in cur.fetchall():
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["trans_no"], r["trans_date"],
                r["wh_name"] or "-", _state_ar(r["status"]),
                "✓" if r["journal_entry_id"] else "-"))
        conn.close()

    def _add(self): AdjustmentForm(self.app, self.company_id, self._refresh)
    def _edit(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر تسوية", parent=self.app)
        AdjustmentForm(self.app, self.company_id, self._refresh, int(sel[0]))
    def _trace(self):
        sel = self.tree.selection()
        if sel:
            AdjustmentTraceWindow(self.app, self.company_id, int(sel[0]))
    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if self._is_posted(int(sel[0])):
            return messagebox.showwarning("تنبيه",
                "لا يمكن حذف مستند مرحّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE inventory_transactions SET is_deleted=1 WHERE id=?", (int(sel[0]),))
            conn.commit(); conn.close(); self._refresh()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self.app)
    def _is_posted(self, adj_id):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM inventory_transactions WHERE id=?", (adj_id,))
        r = cur.fetchone()
        conn.close()
        if not r: return False
        return (r["status"] or "").lower() in ("posted", "done", "completed")
    def _post(self):
        sel = self.tree.selection()
        if not sel: return
        try:
            from core.accounting_engine import post_inventory_adjustment
            post_inventory_adjustment(int(sel[0]), self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app); self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


class AdjustmentForm(tk.Toplevel):
    def __init__(self, app, company_id, on_save, adjustment_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.adjustment_id = adjustment_id
        self.read_only = False
        self._items = []
        self._wh_map = {}
        self._item_map = {}

        c = get_colors()
        self.title("تعديل تسوية" if adjustment_id else "تسوية جديدة")
        self.geometry("1050x650")
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._load_lookups()
        self._build(c)

        if adjustment_id:
            self._load_adjustment()
            self._apply_read_only()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0",
                    (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}

        cur.execute("SELECT id, code, name, cost, stock FROM items WHERE company_id=? AND is_deleted=0",
                    (self.company_id,))
        self._item_map = {f"{r['code']} - {r['name']}":
                          {"id": r["id"], "cost": float(r["cost"] or 0),
                           "stock": float(r["stock"] or 0)}
                          for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        # Header bar (أزرق)
        h = tk.Frame(self, bg=c["primary"], height=55)
        h.pack(fill="x"); h.pack_propagate(False)
        self.lbl_name = tk.Label(h, text="— جديد —", bg=c["primary"],
                                  fg="white", font=("Arial", 14, "bold"))
        self.lbl_name.pack(side="right", padx=15, pady=10)
        self.lbl_state = tk.Label(h, text="مسودة", bg=c["primary"],
                                   fg="white", font=("Arial", 11, "bold"))
        self.lbl_state.pack(side="left", padx=15, pady=10)

        # Header fields
        hf = tk.Frame(self, bg=c["bg"]); hf.pack(fill="x", padx=20, pady=10)
        tk.Label(hf, text="المستودع:", bg=c["bg"],
                 font=("Arial", 10, "bold")).pack(side="right", padx=5)
        self.wh_var = tk.StringVar()
        ttk.Combobox(hf, textvariable=self.wh_var,
                     values=list(self._wh_map.keys()),
                     state="readonly", width=30).pack(side="right", padx=5)

        tk.Label(hf, text="التاريخ:", bg=c["bg"]).pack(side="right", padx=(20, 5))
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(hf, textvariable=self.date_var, width=15).pack(side="right", padx=5)

        # Items toolbar
        ibar = tk.Frame(self, bg=c["bg"]); ibar.pack(fill="x", padx=20, pady=(15, 5))
        make_button(ibar, "➕ إضافة صنف", self._add_item, "success", 14).pack(side="right", padx=3)
        make_button(ibar, "✏️ تعديل", self._edit_item, "warning", 12).pack(side="right", padx=3)
        make_button(ibar, "🗑️ حذف", self._del_item, "danger", 12).pack(side="right", padx=3)

        # Items tree
        tf = tk.Frame(self, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=20, pady=5)
        cols = ("#", "الصنف", "المتاح (On Hand)", "العد (Counted)", "الفرق", "التكلفة")
        self.items_tree = make_tree(tf, cols, [40, 300, 130, 130, 100, 100], 10)
        self.items_tree.pack(fill="both", expand=True, side="right")
        self.items_tree.bind("<Double-1>", lambda e: self._edit_item())

        # Footer
        bf = tk.Frame(self, bg=c["bg"]); bf.pack(fill="x", pady=12)
        self.btn_save_draft = make_button(bf, "💾 حفظ كمسودة",
                                          lambda: self._save("draft"),
                                          "primary", 16)
        self.btn_save_draft.pack(side="right", padx=6)
        self.btn_save_post = make_button(bf, "✅ حفظ وترحيل",
                                         lambda: self._save("posted"),
                                         "success", 16)
        self.btn_save_post.pack(side="right", padx=6)
        self.btn_cancel = make_button(bf, "❌ إلغاء", self.destroy, "danger", 12)
        self.btn_cancel.pack(side="left", padx=6)

    def _load_adjustment(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM inventory_transactions WHERE id=?",
                    (self.adjustment_id,))
        a = cur.fetchone()
        if not a:
            conn.close()
            messagebox.showwarning("تنبيه", "التسوية غير موجودة", parent=self)
            self.destroy(); return

        # Check state → read_only
        status = (a["status"] or "").lower()
        if status in ("posted", "done", "completed"):
            self.read_only = True

        # Header
        self.lbl_name.config(text=a["trans_no"] or "—")
        self.lbl_state.config(text=_state_ar(a["status"]))
        self.date_var.set(a["trans_date"] or datetime.now().strftime("%Y-%m-%d"))

        # Warehouse
        for n, wid in self._wh_map.items():
            if wid == a["warehouse_id"]:
                self.wh_var.set(n); break

        # Lines
        cur.execute("""SELECT itl.*, i.name AS item_name, i.code AS item_code,
                          i.stock AS cur_stock
            FROM inventory_transaction_lines itl
            JOIN items i ON itl.item_id = i.id
            WHERE itl.transaction_id=?""", (self.adjustment_id,))
        rows = cur.fetchall()

        for r in rows:
            diff = float(r["quantity"] or 0)
            cur_stock = float(r["cur_stock"] or 0)
            if self.read_only:
                onh = cur_stock - diff
            else:
                onh = cur_stock
            self._items.append({
                "item_id": r["item_id"],
                "label": f"{r['item_code']} - {r['item_name']}",
                "on_hand": onh,
                "counted": onh + diff,
                "diff": diff,
                "cost": float(r["unit_cost"] or 0),
            })
        self._render()
        conn.close()

    def _apply_read_only(self):
        if not self.read_only:
            return
        # إخفاء أزرار الحفظ
        try:
            self.btn_save_draft.pack_forget()
            self.btn_save_post.pack_forget()
        except Exception:
            pass

        # Disable tree editing buttons
        # (لا نعطل زر التعديل في الـ toolbar حالياً — سنضيف شرط في _save)

        # رسالة في الـ footer
        try:
            c = get_colors()
            bf = self.btn_cancel.master
            tk.Label(bf,
                     text="⚠️ هذا المستند تم ترحيله — للقراءة فقط",
                     bg=c["bg"], fg="#856404",
                     font=("Arial", 11, "bold")).pack(side="right", padx=15)
        except Exception:
            pass

    def _add_item(self):
        if self.read_only:
            return messagebox.showwarning("تنبيه", "القراءة فقط", parent=self)
        dlg = AdjustmentLineDialog(self, self._item_map, on_save=self._add_cb)
        self.wait_window(dlg)

    def _add_cb(self, data):
        self._items.append(data); self._render()

    def _edit_item(self):
        if self.read_only:
            return messagebox.showwarning("تنبيه", "القراءة فقط", parent=self)
        sel = self.items_tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        dlg = AdjustmentLineDialog(self, self._item_map,
                                    initial=self._items[idx],
                                    on_save=lambda d: self._edit_cb(idx, d))
        self.wait_window(dlg)

    def _edit_cb(self, idx, data):
        self._items[idx] = data; self._render()

    def _del_item(self):
        if self.read_only:
            return messagebox.showwarning("تنبيه", "القراءة فقط", parent=self)
        sel = self.items_tree.selection()
        if not sel: return
        del self._items[int(sel[0]) - 1]
        self._render()

    def _render(self):
        for r in self.items_tree.get_children(): self.items_tree.delete(r)
        for i, it in enumerate(self._items, 1):
            self.items_tree.insert("", "end", iid=str(i), values=(
                i, it["label"], f"{it['on_hand']:,.2f}",
                f"{it['counted']:,.2f}", f"{it['diff']:+,.2f}",
                f"{it['cost']:,.2f}"))

    def _save(self, state):
        if self.read_only:
            return messagebox.showwarning("تنبيه",
                "هذه التسوية مرحّلة — لا يمكن التعديل", parent=self)

        if not self.wh_var.get() or not self._items:
            return messagebox.showwarning("تنبيه",
                "اختر المستودع وأضف أصنافاً", parent=self)

        wh_id = self._wh_map[self.wh_var.get()]
        conn = get_conn(); cur = conn.cursor()
        try:
            # حفظ دايماً بحالة 'draft' أولاً (عشان post_inventory_adjustment تقبل الترحيل)
            initial_status = 'draft'

            if self.adjustment_id:
                cur.execute("""UPDATE inventory_transactions SET
                    trans_date=?, warehouse_id=?, status=?
                    WHERE id=?""",
                    (self.date_var.get(), wh_id, initial_status, self.adjustment_id))
                adj_id = self.adjustment_id
                cur.execute("DELETE FROM inventory_transaction_lines WHERE transaction_id=?",
                            (adj_id,))
            else:
                name = generate_code_safe("inventory_transactions", "ADJ-",
                                           self.company_id, 4)
                cur.execute("""INSERT INTO inventory_transactions
                    (company_id, trans_no, trans_date, trans_type,
                     warehouse_id, status)
                    VALUES (?,?,?, 'adjust', ?, ?)""",
                    (self.company_id, name, self.date_var.get(), wh_id, initial_status))
                adj_id = cur.lastrowid
                self.lbl_name.config(text=name)

            for it in self._items:
                cur.execute("""INSERT INTO inventory_transaction_lines
                    (transaction_id, item_id, quantity, unit_cost, total_cost)
                    VALUES (?,?,?,?,?)""",
                    (adj_id, it["item_id"], it["diff"], it["cost"],
                     it["diff"] * it["cost"]))

            conn.commit()

            # الترحيل بعد الحفظ بـ draft
            if state == "posted":
                from core.accounting_engine import post_inventory_adjustment
                post_inventory_adjustment(adj_id, self.company_id)

            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            try: conn.rollback()
            except: pass
            try: conn.close()
            except: pass
            messagebox.showerror("خطأ", str(e), parent=self)



class AdjustmentLineDialog(tk.Toplevel):
    def __init__(self, parent, item_map, initial=None, on_save=None):
        super().__init__(parent)
        self.item_map = item_map; self.on_save = on_save
        init = initial or {}
        self.title("تعديل صنف" if initial else "إضافة صنف")
        self.geometry("500x320"); self.grab_set(); self.transient(parent)
        c = get_colors(); self.configure(bg=c["bg"])

        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(f, text="الصنف:", bg=c["bg"], font=("Arial", 10, "bold")).pack(anchor="e", pady=4)
        self.iv = tk.StringVar(value=init.get("label", ""))
        cb = ttk.Combobox(f, textvariable=self.iv, values=list(item_map.keys()),
                          state="readonly", width=48)
        cb.pack(pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_item())

        tk.Label(f, text="المتاح (On Hand):", bg=c["bg"]).pack(anchor="e", pady=4)
        self.onh_var = tk.StringVar(value=str(init.get("on_hand", 0)))
        tk.Entry(f, textvariable=self.onh_var, width=20, state="readonly").pack(pady=4)

        tk.Label(f, text="العد الفعلي:", bg=c["bg"]).pack(anchor="e", pady=4)
        self.cnt_var = tk.StringVar(value=str(init.get("counted", 0)))
        tk.Entry(f, textvariable=self.cnt_var, width=20).pack(pady=4)

        self.diff_lbl = tk.Label(f, text="الفرق: 0.00", bg=c["bg"],
                                  fg="blue", font=("Arial", 11, "bold"))
        self.diff_lbl.pack(pady=4)
        self.cnt_var.trace_add("write", lambda *a: self._calc_diff())

        bf = tk.Frame(self, bg=c["bg"]); bf.pack(fill="x", pady=10)
        make_button(bf, "💾 حفظ", self._ok, "success", 14).pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger", 12).pack(side="right", padx=10)

    def _on_item(self):
        if self.iv.get() in self.item_map:
            onh = self.item_map[self.iv.get()]["stock"]
            self.onh_var.set(str(onh))
            self.cnt_var.set(str(onh))
            self._calc_diff()

    def _calc_diff(self):
        try:
            onh = float(self.onh_var.get() or 0)
            cnt = float(self.cnt_var.get() or 0)
            diff = cnt - onh
            self.diff_lbl.config(text=f"الفرق: {diff:+,.2f}",
                                  fg=("green" if diff > 0 else ("red" if diff < 0 else "blue")))
        except Exception:
            self.diff_lbl.config(text="الفرق: 0.00")

    def _ok(self):
        if not self.iv.get():
            return messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
        try:
            counted = float(self.cnt_var.get())
        except Exception:
            return messagebox.showwarning("تنبيه", "رقم غير صحيح", parent=self)
        onh = self.item_map[self.iv.get()]["stock"]
        diff = counted - onh
        if self.on_save:
            self.on_save({
                "item_id": self.item_map[self.iv.get()]["id"],
                "label": self.iv.get(),
                "on_hand": onh, "counted": counted, "diff": diff,
                "cost": self.item_map[self.iv.get()]["cost"],
            })
        self.destroy()


# ============================================================
# LocationsTab
# ============================================================
class LocationsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "➕ موقع جديد", self._add, "success", 16).pack(side="right", padx=3)
        make_button(bar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(bar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)
        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الكود", "الاسم", "المستودع", "النوع", "نشط")
        self.tree = make_tree(tf, cols, [50, 180, 240, 150, 120, 60], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT sl.*, w.name AS wh_name,
                          COALESCE(sl.usage, 'internal') AS usage
            FROM stock_locations sl
            LEFT JOIN warehouses w ON sl.warehouse_id = w.id
            WHERE sl.company_id=? AND sl.is_deleted=0 ORDER BY sl.code""",
            (self.company_id,))
        for r in cur.fetchall():
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["code"], r["name"], r["wh_name"] or "-",
                LOCATION_USAGE_LABELS.get(r["usage"], r["usage"]),
                "✓" if r["is_active"] else "✗"))
        conn.close()

    def _add(self): LocationForm(self.app, self.company_id, self._refresh)
    def _edit(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر موقعاً", parent=self.app)
        LocationForm(self.app, self.company_id, self._refresh, int(sel[0]))
    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE stock_locations SET is_deleted=1 WHERE id=?", (int(sel[0]),))
            conn.commit(); conn.close(); self._refresh()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self.app)


class LocationForm(tk.Toplevel):
    def __init__(self, app, company_id, on_save, loc_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id
        self.on_save = on_save; self.loc_id = loc_id; self._wh_map = {}
        c = get_colors()
        self.title("تعديل موقع" if loc_id else "موقع جديد")
        self.geometry("600x480"); self.configure(bg=c["bg"])
        self.transient(app); self.grab_set()
        self._load_lookups(); self._build(c)
        if loc_id: self._load_location()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0",
                    (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        r = 0
        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=30).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="الاسم *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_var, width=40).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="المستودع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.wh_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.wh_var, values=list(self._wh_map.keys()),
                     state="readonly", width=30).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="النوع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.usage_var = tk.StringVar(value="internal")
        ttk.Combobox(f, textvariable=self.usage_var,
                     values=list(LOCATION_USAGE_LABELS.values()),
                     state="readonly", width=30).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        self.scrap_var = tk.IntVar(value=0)
        tk.Checkbutton(f, text="موقع هوالك", variable=self.scrap_var,
                       bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1
        self.return_var = tk.IntVar(value=0)
        tk.Checkbutton(f, text="موقع مرتجعات", variable=self.return_var,
                       bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var,
                       bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5)
        bf = tk.Frame(self, bg=c["bg"]); bf.pack(fill="x", pady=10)
        make_button(bf, "💾 حفظ", self._save, "success", 16).pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger", 12).pack(side="right", padx=10)

    def _load_location(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM stock_locations WHERE id=?", (self.loc_id,))
        l = cur.fetchone()
        if not l: conn.close(); self.destroy(); return
        self.code_var.set(l["code"] or "")
        self.name_var.set(l["name"] or "")
        for n, wid in self._wh_map.items():
            if wid == l["warehouse_id"]: self.wh_var.set(n); break
        self.usage_var.set(LOCATION_USAGE_LABELS.get(l["usage"] or "internal", "داخلي"))
        self.scrap_var.set(int(l["is_scrap"] or 0))
        self.return_var.set(int(l["is_return"] or 0))
        self.active_var.set(int(l["is_active"] or 1))
        conn.close()

    def _save(self):
        if not self.code_var.get() or not self.name_var.get():
            return messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
        wh_id = self._wh_map.get(self.wh_var.get())
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.loc_id:
                cur.execute("""UPDATE stock_locations SET code=?, name=?,
                    warehouse_id=?, usage=?, is_scrap=?, is_return=?, is_active=?
                    WHERE id=?""",
                    (self.code_var.get(), self.name_var.get(), wh_id,
                     _label_to_key(self.usage_var.get(), LOCATION_USAGE_LABELS), self.scrap_var.get(),
                     self.return_var.get(), self.active_var.get(), self.loc_id))
            else:
                cur.execute("""INSERT INTO stock_locations
                    (company_id, code, name, warehouse_id, usage,
                     is_scrap, is_return, is_active) VALUES (?,?,?,?,?,?,?,?)""",
                    (self.company_id, self.code_var.get(),
                     self.name_var.get(), wh_id, _label_to_key(self.usage_var.get(), LOCATION_USAGE_LABELS),
                     self.scrap_var.get(), self.return_var.get(),
                     self.active_var.get()))
            conn.commit(); conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            if self.on_save:
                self.on_save()
        except Exception as e:
            conn.rollback(); conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# ReorderRulesTab
# ============================================================
class ReorderRulesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "➕ قاعدة جديدة", self._add, "success", 16).pack(side="right", padx=3)
        make_button(bar, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(bar, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)
        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الصنف", "المستودع", "الحد الأدنى", "الحد الأقصى",
                "مضاعف", "المسار", "أيام")
        self.tree = make_tree(tf, cols, [50, 220, 130, 100, 100, 80, 120, 80], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT op.*, i.code AS item_code, i.name AS item_name,
                          w.name AS wh_name
            FROM stock_warehouse_orderpoints op
            LEFT JOIN items i ON op.item_id = i.id
            LEFT JOIN warehouses w ON op.warehouse_id = w.id
            WHERE op.company_id=? AND op.is_deleted=0 ORDER BY i.code""",
            (self.company_id,))
        for r in cur.fetchall():
            route_ar = {"buy": "شراء", "manufacture": "تصنيع"}.get(
                r["route_type"] or "buy", r["route_type"])
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], f"{r['item_code']} - {r['item_name']}",
                r["wh_name"] or "-",
                f"{r['product_min_qty'] or 0:,.2f}",
                f"{r['product_max_qty'] or 0:,.2f}",
                f"{r['qty_multiple'] or 1:,.0f}",
                route_ar, f"{r['lead_days'] or 0:,.0f}"))
        conn.close()

    def _add(self): ReorderRuleForm(self.app, self.company_id, self._refresh)
    def _edit(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر قاعدة", parent=self.app)
        ReorderRuleForm(self.app, self.company_id, self._refresh, int(sel[0]))
    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE stock_warehouse_orderpoints SET is_deleted=1 WHERE id=?",
                        (int(sel[0]),))
            conn.commit(); conn.close(); self._refresh()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self.app)


class ReorderRuleForm(tk.Toplevel):
    def __init__(self, app, company_id, on_save, rule_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id
        self.on_save = on_save; self.rule_id = rule_id
        self._wh_map = {}; self._item_map = {}
        c = get_colors()
        self.title("تعديل قاعدة" if rule_id else "قاعدة جديدة")
        self.geometry("650x500"); self.configure(bg=c["bg"])
        self.transient(app); self.grab_set()
        self._load_lookups(); self._build(c)
        if rule_id: self._load_rule()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0",
                    (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        cur.execute("SELECT id, code, name FROM items WHERE company_id=? AND is_deleted=0 ORDER BY code",
                    (self.company_id,))
        self._item_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        r = 0
        tk.Label(f, text="الصنف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.item_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.item_var, values=list(self._item_map.keys()),
                     state="readonly", width=40).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="المستودع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.wh_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.wh_var, values=list(self._wh_map.keys()),
                     state="readonly", width=30).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="الحد الأدنى:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.min_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.min_var, width=20).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="الحد الأقصى:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.max_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.max_var, width=20).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="مضاعف الكمية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.qm_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.qm_var, width=20).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="المسار:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.route_var = tk.StringVar(value="buy")
        ttk.Combobox(f, textvariable=self.route_var, values=["شراء", "تصنيع"],
                     state="readonly", width=20).grid(row=r, column=1, sticky="w", padx=5)
        r += 1
        tk.Label(f, text="أيام التوريد:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5)
        self.lead_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.lead_var, width=20).grid(row=r, column=1, sticky="w", padx=5)
        bf = tk.Frame(self, bg=c["bg"]); bf.pack(fill="x", pady=10)
        make_button(bf, "💾 حفظ", self._save, "success", 16).pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger", 12).pack(side="right", padx=10)

    def _load_rule(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM stock_warehouse_orderpoints WHERE id=?", (self.rule_id,))
        r = cur.fetchone()
        if not r: conn.close(); self.destroy(); return
        for lbl, iid in self._item_map.items():
            if iid == r["item_id"]: self.item_var.set(lbl); break
        for n, wid in self._wh_map.items():
            if wid == r["warehouse_id"]: self.wh_var.set(n); break
        self.min_var.set(str(r["product_min_qty"] or 0))
        self.max_var.set(str(r["product_max_qty"] or 0))
        self.qm_var.set(str(r["qty_multiple"] or 1))
        self.route_var.set({"buy": "شراء", "manufacture": "تصنيع"}.get(r["route_type"] or "buy", "شراء"))
        self.lead_var.set(str(r["lead_days"] or 0))
        conn.close()

    def _save(self):
        if not self.item_var.get():
            return messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
        item_id = self._item_map[self.item_var.get()]
        wh_id = self._wh_map.get(self.wh_var.get())
        try:
            minq = float(self.min_var.get() or 0)
            maxq = float(self.max_var.get() or 0)
            qm = float(self.qm_var.get() or 1)
            lead = float(self.lead_var.get() or 0)
        except Exception:
            return messagebox.showwarning("تنبيه", "قيم رقمية غير صحيحة", parent=self)
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.rule_id:
                cur.execute("""UPDATE stock_warehouse_orderpoints SET
                    item_id=?, warehouse_id=?, product_min_qty=?, product_max_qty=?,
                    qty_multiple=?, route_type=?, lead_days=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?""",
                    (item_id, wh_id, minq, maxq, qm,
                     _label_to_key(self.route_var.get(), {"buy": "شراء", "manufacture": "تصنيع"}), lead, self.rule_id))
            else:
                cur.execute("""INSERT INTO stock_warehouse_orderpoints
                    (company_id, item_id, warehouse_id, product_min_qty,
                     product_max_qty, qty_multiple, route_type, lead_days)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (self.company_id, item_id, wh_id, minq, maxq,
                     qm, _label_to_key(self.route_var.get(), {"buy": "شراء", "manufacture": "تصنيع"}), lead))
            conn.commit(); conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# MoveTraceWindow
# ============================================================
class MoveTraceWindow(tk.Toplevel):
    def __init__(self, app, company_id, move_id):
        super().__init__(app)
        self.title(f"تتبع الحركة #{move_id}")
        self.geometry("820x520"); self.transient(app)
        c = get_colors(); self.configure(bg=c["bg"])
        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=10, pady=10)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT sm.*, i.name AS item_name, i.code AS item_code,
                          w.name AS wh_name
            FROM stock_moves sm
            LEFT JOIN items i ON sm.item_id = i.id
            LEFT JOIN warehouses w ON sm.warehouse_id = w.id
            WHERE sm.id=?""", (move_id,))
        m = cur.fetchone()

        f1 = tk.Frame(nb); nb.add(f1, text="📋 بيانات")
        if m:
            info = ("الصنف: {} - {}\nالنوع: {}\nالمستودع: {}\nالتاريخ: {}\n"
                    "الكمية: {:,.2f}\nسعر الوحدة: {:,.2f}\nالإجمالي: {:,.2f}\n"
                    "المرجع: {}\nJE: {}").format(
                m["item_code"], m["item_name"], m["move_type"],
                m["wh_name"] or "-", m["move_date"],
                m["quantity"] or 0, m["unit_cost"] or 0, m["total_cost"] or 0,
                m["reference_no"] or m["reference_type"] or "-",
                m["journal_entry_id"] or "-")
            tk.Label(f1, text=info, bg=c["bg"], justify="right",
                     font=("Courier", 11)).pack(padx=20, pady=20, anchor="e")

        f2 = tk.Frame(nb); nb.add(f2, text="📦 الحركة الأصلية")
        if m and m["picking_id"]:
            cur.execute("""SELECT sp.*, w.name AS wh_name
                FROM stock_pickings sp
                LEFT JOIN warehouses w ON sp.warehouse_id = w.id
                WHERE sp.id=?""", (m["picking_id"],))
            p = cur.fetchone()
            if p:
                info2 = ("الرقم: {}\nالحالة: {}\nالتاريخ: {}\n"
                         "المرجع: {}\nالشريك: {}").format(
                    p["name"], _state_ar(p["state"]),
                    p["scheduled_date"] or "-",
                    p["origin"] or "-", p["partner_name"] or "-")
                tk.Label(f2, text=info2, bg=c["bg"], justify="right",
                         font=("Courier", 11)).pack(padx=20, pady=20, anchor="e")

        f3 = tk.Frame(nb); nb.add(f3, text="📒 القيد")
        if m and m["journal_entry_id"]:
            cur.execute("""SELECT jl.debit, jl.credit, coa.name AS acc_name
                FROM journal_lines jl
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE jl.entry_id=?""", (m["journal_entry_id"],))
            t3 = make_tree(f3, ("الحساب", "مدين", "دائن"), [300, 100, 100], 10)
            t3.pack(fill="both", expand=True, side="right")
            for jl in cur.fetchall():
                t3.insert("", "end", values=(
                    jl["acc_name"],
                    f"{jl['debit']:,.2f}", f"{jl['credit']:,.2f}"))
        conn.close()



class AdjustmentTraceWindow(tk.Toplevel):
    """نافذة تتبع التسوية — 3 tabs"""
    def __init__(self, app, company_id, adj_id):
        super().__init__(app)
        self.title(f"تتبع التسوية #{adj_id}")
        self.geometry("820x520")
        self.transient(app)
        c = get_colors(); self.configure(bg=c["bg"])

        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=10, pady=10)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""SELECT it.*, w.name AS wh_name
            FROM inventory_transactions it
            LEFT JOIN warehouses w ON it.warehouse_id = w.id
            WHERE it.id=?""", (adj_id,))
        a = cur.fetchone()

        # Tab 1: Info
        f1 = tk.Frame(nb); nb.add(f1, text="📋 بيانات")
        if a:
            info = ("الرقم: {}\nالحالة: {}\nالتاريخ: {}\n"
                    "المستودع: {}\nJE ID: {}").format(
                a["trans_no"], _state_ar(a["status"]),
                a["trans_date"], a["wh_name"] or "-",
                a["journal_entry_id"] or "-")
            tk.Label(f1, text=info, bg=c["bg"], justify="right",
                     font=("Courier", 11)).pack(padx=20, pady=20, anchor="e")

        # Tab 2: Lines
        f2 = tk.Frame(nb); nb.add(f2, text="📦 الأصناف")
        cur.execute("""SELECT itl.*, i.name AS item_name, i.code AS item_code
            FROM inventory_transaction_lines itl
            JOIN items i ON itl.item_id = i.id
            WHERE itl.transaction_id=?""", (adj_id,))
        t2 = make_tree(f2, ("الصنف", "الفرق", "التكلفة", "الإجمالي"),
                       [250, 100, 100, 100], 10)
        t2.pack(fill="both", expand=True, side="right")
        for m in cur.fetchall():
            t2.insert("", "end", values=(
                f"{m['item_code']} - {m['item_name']}",
                f"{m['quantity'] or 0:+,.2f}",
                f"{m['unit_cost'] or 0:,.2f}",
                f"{m['total_cost'] or 0:+,.2f}"))

        # Tab 3: JE
        f3 = tk.Frame(nb); nb.add(f3, text="📒 القيد")
        if a and a["journal_entry_id"]:
            cur.execute("""SELECT jl.debit, jl.credit, coa.name AS acc_name
                FROM journal_lines jl
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE jl.entry_id=?""", (a["journal_entry_id"],))
            t3 = make_tree(f3, ("الحساب", "مدين", "دائن"), [300, 100, 100], 10)
            t3.pack(fill="both", expand=True, side="right")
            for jl in cur.fetchall():
                t3.insert("", "end", values=(
                    jl["acc_name"],
                    f"{jl['debit']:,.2f}", f"{jl['credit']:,.2f}"))
        else:
            tk.Label(f3, text="لا يوجد قيد محاسبي (لم يتم الترحيل)",
                     bg=c["bg"]).pack(pady=50)
        conn.close()


# ============================================================
# FIX_16B: Inventory Count Tab
# ============================================================

# ============================================================
# FIX_18: Enhanced Inventory Count
# ============================================================

class InventoryCountTab:
    """جرد المخزون (مخزن واحد فقط) مع إمكانية الطباعة"""
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._warehouse_id = None
        self._warehouse_name = ""
        self._items = []

    def build(self):
        c = get_colors()
        h = tk.Frame(self.parent, bg=c["primary"], height=50)
        h.pack(fill="x"); h.pack_propagate(False)
        tk.Label(h, text="📋 جرد المخزون", bg=c["primary"], fg="white",
                 font=("Arial", 14, "bold")).pack(side="right", padx=20, pady=10)

        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)
        make_button(bar, "🔄 تحديث", self._refresh, "info", 12).pack(side="right", padx=3)
        make_button(bar, "📥 تحميل الأرصدة", self._load_stock, "primary", 12).pack(side="right", padx=3)
        make_button(bar, "✅ حفظ وترحيل الفروق", self._save_and_post, "success", 12).pack(side="right", padx=3)
        make_button(bar, "🖨️ طباعة كشف الجرد", self._print_sheet, "warning", 12).pack(side="right", padx=3)

        self.info_lbl = tk.Label(self.parent, text="اختر المخزن ثم اضغط 'تحميل الأرصدة'",
                                 bg=c["bg"], fg=c["text_muted"], font=("Arial", 10))
        self.info_lbl.pack(pady=5)

        sel_frame = tk.Frame(self.parent, bg=c["bg"]); sel_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(sel_frame, text="المخزن:", bg=c["bg"]).pack(side="right", padx=5)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(sel_frame, textvariable=self.wh_var, state="readonly", width=30)
        self.wh_combo.pack(side="right", padx=5)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("#", "الصنف", "الرصيد الدفتري", "الرصيد الفعلي", "الفرق", "التكلفة", "الإجمالي")
        self.tree = make_tree(tf, cols, [40, 250, 100, 100, 100, 90, 100], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_count())

        bf = tk.Frame(self.parent, bg=c["bg"]); bf.pack(fill="x", pady=10)
        make_button(bf, "💾 حفظ الجرد فقط", self._save_count, "primary", 14).pack(side="right", padx=10)
        make_button(bf, "❌ مسح", self._clear, "danger", 12).pack(side="right", padx=10)

        self._load_warehouses()

    def _load_warehouses(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name",
                    (self.company_id,))
        whs = cur.fetchall()
        names = [r["name"] for r in whs]
        self.wh_combo["values"] = names
        if names:
            self.wh_var.set(names[0])
            self._warehouse_name = names[0]
            self._warehouse_id = whs[0]["id"]
        conn.close()

    def _refresh(self):
        self._items = []
        for r in self.tree.get_children():
            self.tree.delete(r)
        self.info_lbl.config(text="اختر المخزن ثم اضغط 'تحميل الأرصدة'")

    def _load_stock(self):
        wh_name = self.wh_var.get()
        if not wh_name:
            return messagebox.showwarning("تنبيه", "اختر المخزن أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id FROM warehouses WHERE company_id=? AND name=? AND is_deleted=0",
                    (self.company_id, wh_name))
        wh = cur.fetchone()
        if not wh:
            conn.close()
            return messagebox.showerror("خطأ", "المخزن غير موجود", parent=self.app)
        wh_id = wh["id"]
        self._warehouse_id = wh_id
        self._warehouse_name = wh_name

        cur.execute("""
            SELECT ws.item_id, i.code, i.name, ws.quantity AS on_hand, i.cost
            FROM warehouse_stock ws
            JOIN items i ON ws.item_id = i.id
            WHERE ws.company_id=? AND ws.warehouse_id=? AND ws.quantity > 0
        """, (self.company_id, wh_id))
        rows = cur.fetchall()
        conn.close()
        if not rows:
            return messagebox.showinfo("تنبيه", "لا يوجد رصيد في هذا المخزن", parent=self.app)

        self._items = []
        for r in rows:
            self._items.append({
                "item_id": r["item_id"],
                "code": r["code"],
                "name": r["name"],
                "on_hand": float(r["on_hand"]),
                "counted": float(r["on_hand"]),
                "cost": float(r["cost"] or 0),
                "diff": 0.0,
            })
        self._render()
        self.info_lbl.config(text=f"تم تحميل {len(self._items)} صنف من {wh_name}. عدّل الكميات ثم اضغط 'حفظ وترحيل الفروق'.")

    def _render(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        for i, it in enumerate(self._items, 1):
            self.tree.insert("", "end", iid=str(i), values=(
                i, f"{it['code']} - {it['name']}",
                f"{it['on_hand']:,.2f}",
                f"{it['counted']:,.2f}",
                f"{it['diff']:+,.2f}",
                f"{it['cost']:,.2f}",
                f"{it['diff'] * it['cost']:+,.2f}"
            ))

    def _edit_count(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        it = self._items[idx]
        dlg = tk.Toplevel(self.app)
        dlg.title("تعديل العد")
        dlg.geometry("300x220")
        dlg.transient(self.app)
        dlg.grab_set()
        c = get_colors()
        dlg.configure(bg=c["bg"])
        tk.Label(dlg, text=f"{it['code']} - {it['name']}", bg=c["bg"], font=("Arial", 11, "bold")).pack(pady=10)
        tk.Label(dlg, text=f"الرصيد الدفتري: {it['on_hand']:,.2f}", bg=c["bg"]).pack(pady=5)
        tk.Label(dlg, text="الرصيد الفعلي:", bg=c["bg"]).pack(pady=5)
        cnt_var = tk.StringVar(value=str(it["counted"]))
        e = tk.Entry(dlg, textvariable=cnt_var, width=15)
        e.pack(pady=5)
        def save():
            try:
                val = float(cnt_var.get())
            except ValueError:
                return messagebox.showwarning("خطأ", "أدخل رقماً صحيحاً", parent=dlg)
            it["counted"] = val
            it["diff"] = val - it["on_hand"]
            self._render()
            dlg.destroy()
        make_button(dlg, "حفظ", save, "success", 12).pack(pady=10)
        make_button(dlg, "إلغاء", dlg.destroy, "danger", 12).pack(pady=5)

    def _save_count(self):
        if not self._items:
            return messagebox.showinfo("تنبيه", "لا توجد بيانات جرد", parent=self.app)
        messagebox.showinfo("تنبيه", "تم حفظ الجرد محلياً (لن يتم ترحيل أي فروق).", parent=self.app)


    def _save_and_post(self):
        diffs = [it for it in self._items if abs(it["diff"]) > 0.01]
        if not diffs:
            return messagebox.showinfo("تنبيه", "لا توجد فروق لتسجيلها", parent=self.app)

        if not self._warehouse_id:
            return messagebox.showwarning("تنبيه", "يجب اختيار المخزن", parent=self.app)

        conn = None
        try:
            from core.db import get_conn
            from core.accounting_engine import post_entry, get_mapping
            from datetime import datetime
            from core.ui_helpers import generate_code_safe

            conn = get_conn()
            cur = conn.cursor()

            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            today = datetime.now().strftime("%Y-%m-%d")
            total_diff_value = 0.0

            for it in diffs:
                diff = it["diff"]
                item_id = it["item_id"]
                cost = it["cost"]

                cur.execute("""UPDATE warehouse_stock 
                               SET quantity = quantity + ?, available_qty = available_qty + ?
                               WHERE company_id=? AND warehouse_id=? AND item_id=?""",
                            (diff, diff, self.company_id, self._warehouse_id, item_id))

                cur.execute("""INSERT INTO stock_moves
                    (company_id, item_id, warehouse_id, move_type, reference_type,
                     reference_id, reference_no, quantity, unit_cost, total_cost,
                     move_date, state, notes)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?, 'done', ?)""",
                    (self.company_id, item_id, self._warehouse_id, 'adjustment', 'inventory_count',
                     0, 'COUNT', diff, cost, diff * cost, today,
                     f"جرد - تعديل رصيد {self._warehouse_name}"))
                
                total_diff_value += diff * cost

            for it in diffs:
                cur.execute("""UPDATE items SET stock = COALESCE((
                    SELECT SUM(quantity) FROM warehouse_stock WHERE item_id=? AND company_id=?
                ), 0) WHERE id=? AND company_id=?""",
                    (it["item_id"], self.company_id, it["item_id"], self.company_id))

            if abs(total_diff_value) > 0.01:
                gain_acc = get_mapping("inventory_gain_account", self.company_id) or \
                           get_mapping("other_income_account", self.company_id)
                loss_acc = get_mapping("inventory_loss_account", self.company_id) or \
                           get_mapping("scrap_account", self.company_id)
                inv_acc = get_mapping("inventory_account", self.company_id)

                if gain_acc and loss_acc and inv_acc:
                    je_lines = []
                    if total_diff_value > 0:
                        je_lines.append({"account_id": inv_acc, "debit": total_diff_value, "credit": 0, "description": "جرد - زيادة"})
                        je_lines.append({"account_id": gain_acc, "debit": 0, "credit": total_diff_value, "description": "جرد - أرباح"})
                    else:
                        je_lines.append({"account_id": loss_acc, "debit": -total_diff_value, "credit": 0, "description": "جرد - خسائر"})
                        je_lines.append({"account_id": inv_acc, "debit": 0, "credit": -total_diff_value, "description": "جرد - نقص"})
                    
                    try:
                        entry_id = post_entry(
                            company_id=self.company_id,
                            description=f"جرد مخزون {self._warehouse_name}",
                            lines=je_lines,
                            source_type="inventory_count",
                            source_id=self._warehouse_id,
                            entry_date=today,
                            conn=conn,
                        )
                        log(f"✅ Created JE id={entry_id} for total_diff={total_diff_value:.2f}")
                    except Exception as e:
                        log(f"⚠️  JE creation failed: {e}")

            conn.commit()
            conn.close()
            conn = None

            messagebox.showinfo("تم", f"تم ترحيل {len(diffs)} فرق بنجاح.", parent=self.app)
            self._refresh()
        except Exception as e:
            if conn:
                try: conn.rollback(); conn.close()
                except: pass
            messagebox.showerror("خطأ", str(e), parent=self.app)

    def _print_sheet(self):
        if not self._items:
            return messagebox.showinfo("تنبيه", "لا توجد بيانات للطباعة.", parent=self.app)
        from printing.inventory_count_pdf import create_inventory_count_pdf
        try:
            pdf_path = create_inventory_count_pdf(
                company_id=self.company_id,
                warehouse_name=self._warehouse_name,
                items=self._items,
                date_str=datetime.now().strftime("%Y-%m-%d"),
            )
            if pdf_path:
                os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)

    def _clear(self):
        self._refresh()
        self.info_lbl.config(text="تم المسح. اختر المخزن ثم اضغط 'تحميل الأرصدة'.")
