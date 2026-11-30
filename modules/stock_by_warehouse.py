# -*- coding: utf-8 -*-
"""
Factory v3 — Stock by Warehouse Report
========================================
تقرير يعرض توزيع كل صنف على المخازن (صالة الإنتاج، المخزن الرئيسي، إلخ).
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, bind_windows_shortcuts,
    build_standard_screen, generate_code_safe
)

class StockByWarehouseModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        StockByWarehouseTab(self.app, self.company_id, parent).build()

class StockByWarehouseTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.search_var = None
        self.status_label = None
        self._all_rows = []
        
        self._wh_filter_var = None
        self._item_filter_var = None

    def build(self):
        c = get_colors()
        
        # Header
        header = tk.Frame(self.parent, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="📦 الأرصدة حسب المخزن", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="🔍 بحث (كود/اسم الصنف):", bg=c["bg"]).pack(side="left", padx=4)
        self.search_var = tk.StringVar()
        e = tk.Entry(toolbar, textvariable=self.search_var, width=25)
        e.pack(side="left", padx=4)
        bind_windows_shortcuts(e)
        self.search_var.trace_add("write", lambda *a: self._refresh())

        tk.Label(toolbar, text="المخزن:", bg=c["bg"]).pack(side="left", padx=(20, 4))
        self._wh_filter_var = tk.StringVar(value="all")
        self.wh_combo = ttk.Combobox(toolbar, textvariable=self._wh_filter_var, state="readonly", width=20)
        self.wh_combo.pack(side="left", padx=4)
        self.wh_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=10)
        make_button(toolbar, "📤 تصدير CSV", self._export_csv, "info", 12).pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=4)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("كود الصنف", "اسم الصنف", "المخزن", "نوع المخزن", "الرصيد", "المحجوز", "المتاح")
        widths = [100, 250, 180, 120, 100, 100, 100]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        # Status bar
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(status_frame, text="", bg=c["bg"], fg=c["text_muted"], font=("Arial", 9), anchor="w", padx=10)
        self.status_label.pack(fill="x", pady=4)

        self._load_lookups()
        self._refresh()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0 ORDER BY name", (self.company_id,))
        self._wh_map = {"all": None}
        for r in cur.fetchall():
            self._wh_map[r["name"]] = r["id"]
        self.wh_combo["values"] = ["الكل"] + list(self._wh_map.keys())[1:]
        self.wh_combo.set("الكل")
        conn.close()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)

        conn = get_conn(); cur = conn.cursor()
        
        sql = """
            SELECT i.code, i.name AS item_name, w.name AS wh_name, w.warehouse_type,
                   ws.quantity, ws.reserved_qty, ws.available_qty
            FROM warehouse_stock ws
            JOIN items i ON ws.item_id = i.id
            JOIN warehouses w ON ws.warehouse_id = w.id
            WHERE ws.company_id = ? AND i.is_deleted=0 AND w.is_deleted=0
        """
        params = [self.company_id]

        wh_val = self._wh_filter_var.get()
        if wh_val != "الكل" and wh_val in self._wh_map and self._wh_map[wh_val]:
            sql += " AND ws.warehouse_id = ?"
            params.append(self._wh_map[wh_val])

        sql += " ORDER BY i.code, w.name"
        cur.execute(sql, params)
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        search = (self.search_var.get() or "").strip().lower()
        filtered = []
        for r in self._all_rows:
            if search and search not in str(r["code"]).lower() and search not in str(r["item_name"]).lower():
                continue
            filtered.append(r)

        for r in filtered:
            type_label = {"main": "رئيسي", "production_floor": "صالة إنتاج", "returns": "مرتجعات"}.get(r["warehouse_type"], r["warehouse_type"])
            self.tree.insert("", "end", values=(
                r["code"], r["item_name"], r["wh_name"], type_label,
                f"{r['quantity'] or 0:,.2f}", f"{r['reserved_qty'] or 0:,.2f}", f"{r['available_qty'] or 0:,.2f}"
            ))

        if self.status_label:
            self.status_label.config(text=f"عدد السجلات: {len(filtered)}")

    def _print(self):


        # [P03] Print Stock By Warehouse


        from printing.report_base import export_tree_to_pdf


        export_tree_to_pdf(self.tree, "أرصدة المخازن", "stock_by_warehouse", self.company_id)



    def _export_csv(self):
        if not self._all_rows:
            messagebox.showinfo("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        
        from tkinter import filedialog
        import csv
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path: return
        
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["كود الصنف", "اسم الصنف", "المخزن", "النوع", "الرصيد", "المحجوز", "المتاح"])
            for child in self.tree.get_children():
                w.writerow(self.tree.item(child)["values"])
        messagebox.showinfo("تم", "تم التصدير بنجاح", parent=self.app)