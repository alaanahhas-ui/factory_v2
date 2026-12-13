# -*- coding: utf-8 -*-
"""
Factory v3 — Items Module (v3.2 — with is_manufactured)
========================================================
- إضافة حقل "منتج مصنّع" (is_manufactured) للواجهة والداتابيز.
- إصلاح ربط item_type في الحفظ.

Author: Factory v3 Team
Date: 2026-10-28
Version: 3.2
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
    make_searchable_combobox, attach_standard_events,
    generate_code_safe, build_standard_screen,
)

ITEM_TYPES = [
    ("finished", "منتج تام"),
    ("raw", "مادة خام"),
    ("service", "خدمة"),
    ("consumable", "مستهلك"),
]

class ItemsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None
        self.search_var = None
        self.status_label = None
        self._all_rows = []

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        screen = build_standard_screen(
            parent, "📦 الأصناف", self._refresh, self._add, self._edit, self._delete, None, self._on_search,
            extra_buttons=[("📤 تصدير CSV", self._export_csv, "info")]
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = ("م", "الكود", "الباركود", "الاسم", "التصنيف", "السعر", "التكلفة", "المخزون", "سيريال", "مصنّع", "نشط")
        widths = [50, 100, 100, 250, 130, 90, 90, 90, 60, 60, 60]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(self.tree, self._edit, self._delete, self._export_csv, None, self._refresh, self._add)
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)

        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT i.id, i.code, i.barcode, i.name, i.price, i.cost, i.stock, i.is_active, i.has_serial, i.is_manufactured,
                   c.name AS cat_name
            FROM items i
            LEFT JOIN item_categories c ON i.category_id = c.id
            WHERE i.company_id=? AND i.is_deleted=0 ORDER BY i.code
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"], row["barcode"] or "-", row["name"],
                row["cat_name"] or "-", f"{row['price']:,.2f}", f"{row['cost']:,.2f}",
                f"{row['stock']:,.2f}", "✓" if row["has_serial"] else "✗",
                "✓" if row["is_manufactured"] else "✗",
                "✓" if row["is_active"] else "✗"
            ))
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(rows)} صنف")

    def _on_search(self, value):
        if not value: self._render(self._all_rows); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["code"]).lower() or v in str(r["name"]).lower() or v in str(r["barcode"]).lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): ItemDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: ItemDialog(self.app, self.company_id, self._refresh, iid)
    def _delete(self):
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف الصنف؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("UPDATE items SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?", (iid,))
        conn.commit(); conn.close(); self._refresh()

    def _export_csv(self):
        if not self._all_rows: return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path: return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["م", "الكود", "الباركود", "الاسم", "التصنيف", "السعر", "التكلفة", "المخزون", "سيريال", "مصنّع", "نشط"])
            for r in self._all_rows:
                w.writerow([r["id"], r["code"], r["barcode"], r["name"], r["cat_name"], r["price"], r["cost"], r["stock"], "نعم" if r["has_serial"] else "لا", "نعم" if r["is_manufactured"] else "لا", "نعم" if r["is_active"] else "لا"])


class ItemDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, item_id=None):
        super().__init__(app)
        self.app, self.company_id, self.on_save, self.item_id = app, company_id, on_save, item_id
        c = get_colors()
        setup_dynamic_window(self, "تعديل صنف" if item_id else "صنف جديد", 1100, 800)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._cat_map, self._uom_map, self._tax_map, self._acc_map = {}, {}, {}, {}
        self._supplier_data = []
        self.valuation_map = {
            "fifo (الوارد أولاً)": "fifo",
            "average (المتوسط)": "average",
            "standard (التكلفة المعيارية)": "standard"
        }
        self._build(c); self._load_lookups()
        if item_id: self._load_item(item_id)
        else: self._init_new()

    def _build(self, c):
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10); btn_frame.pack_propagate(False)
        make_button(btn_frame, "💾 حفظ", self._save, "success", 18).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        self.tab_basic = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_basic, text="📋 البيانات الأساسية")
        self.tab_acc = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_acc, text="📊 الحسابات")
        self.tab_sup = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_sup, text="🚚 الموردين")
        self.tab_more = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(self.tab_more, text="⚙️ إضافي")

        self._build_basic_tab(c); self._build_acc_tab(c); self._build_sup_tab(c); self._build_more_tab(c)

    def _build_basic_tab(self, c):
        f = tk.Frame(self.tab_basic, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        r = 0

        # Row 0: الكود + الباركود
        tk.Label(f, text="كود الصنف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        
        tk.Label(f, text="الباركود:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.barcode_var = tk.StringVar()
        tk.Entry(f, textvariable=self.barcode_var, width=25).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        # Row 1: الاسم + التصنيف
        tk.Label(f, text="اسم الصنف *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_var, width=50); e.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=5)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="التصنيف:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.cat_var = tk.StringVar()
        cat_frame = tk.Frame(f, bg=c["bg"])
        cat_frame.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.cat_combo = ttk.Combobox(cat_frame, textvariable=self.cat_var, width=20)
        self.cat_combo.pack(side="right")
        make_button(cat_frame, "➕", self._quick_add_category, "info", 3).pack(side="left", padx=2)
        
        tk.Label(f, text="نوع الصنف:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.type_var = tk.StringVar(value="منتج تام")
        ttk.Combobox(f, textvariable=self.type_var, values=[t[1] for t in ITEM_TYPES], width=22).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        # Row 2: السعر + التكلفة
        tk.Label(f, text="سعر البيع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.price_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.price_var, width=25).grid(row=r, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="التكلفة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.cost_var, width=25).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        # Row 3: الوحدات
        tk.Label(f, text="الوحدة الأساسية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.uom_var = tk.StringVar()
        self.uom_combo = ttk.Combobox(f, textvariable=self.uom_var, width=22)
        self.uom_combo.grid(row=r, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="وحدة الشراء:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.p_uom_var = tk.StringVar()
        self.p_uom_combo = ttk.Combobox(f, textvariable=self.p_uom_var, width=22)
        self.p_uom_combo.grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        # Row 4: المخزون + الخيارات
        tk.Label(f, text="الحد الأدنى للمخزون:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.min_stock_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.min_stock_var, width=25).grid(row=r, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="الحد الأقصى للمخزون:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.max_stock_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.max_stock_var, width=25).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="نقطة إعادة الطلب:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.reorder_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.reorder_var, width=25).grid(row=r, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="طريقة التقييم:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.valuation_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.valuation_var, values=list(self.valuation_map.keys()), width=27, state="readonly").grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1
        tk.Label(
            f,
            text="تنبيه: محرك المخزون يستهلك طبقات FIFO حاليًا؛ لا يطبّق المتوسط أو التكلفة المعيارية محاسبيًا.",
            bg=c["bg"], fg="#9a6700", wraplength=900, justify="right",
        ).grid(row=r, column=0, columnspan=4, sticky="e", padx=5, pady=(0, 8))
        r += 1

        self.track_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="تتبع المخزون", variable=self.track_var, bg=c["bg"]).grid(row=r, column=0, sticky="w", padx=5, pady=5)
        
        self.serial_var = tk.IntVar(value=0)
        tk.Checkbutton(f, text="هذا الصنف له سيريال", variable=self.serial_var, bg=c["bg"], font=("Arial", 10, "bold"), fg="#e74c3c").grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        # ⚠️ NEW: is_manufactured
        self.manufactured_var = tk.IntVar(value=0)
        tk.Checkbutton(
            f, text="🏭 هذا الصنف مصنّع (يظهر في الإنتاج)",
            variable=self.manufactured_var, bg=c["bg"],
            font=("Arial", 10, "bold"), fg="#2ecc71"
        ).grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=8)
        r += 1

        # Row 5: Taxes
        tk.Label(f, text="تطبيق الضرائب:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        tax_frame = tk.Frame(f, bg=c["bg"])
        tax_frame.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=5)
        
        self.apply_vat = tk.IntVar(value=1)
        self.apply_table = tk.IntVar(value=0)
        self.apply_wh = tk.IntVar(value=0)
        tk.Checkbutton(tax_frame, text="VAT (14%)", variable=self.apply_vat, bg=c["bg"]).pack(side="right", padx=5)
        tk.Checkbutton(tax_frame, text="ضريبة الجدول", variable=self.apply_table, bg=c["bg"]).pack(side="right", padx=5)
        tk.Checkbutton(tax_frame, text="خصم وإضافة", variable=self.apply_wh, bg=c["bg"]).pack(side="right", padx=5)
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=15)

    def _build_acc_tab(self, c):
        f = tk.Frame(self.tab_acc, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        r = 0
        tk.Label(f, text="حساب المخزون:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=10)
        self.inv_acc_var = tk.StringVar()
        self.inv_acc_combo = ttk.Combobox(f, textvariable=self.inv_acc_var, width=40)
        self.inv_acc_combo.grid(row=r, column=1, sticky="w", padx=5, pady=10); r+=1

        tk.Label(f, text="حساب تكلفة المبيعات (COGS):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=10)
        self.cogs_acc_var = tk.StringVar()
        self.cogs_acc_combo = ttk.Combobox(f, textvariable=self.cogs_acc_var, width=40)
        self.cogs_acc_combo.grid(row=r, column=1, sticky="w", padx=5, pady=10); r+=1

        tk.Label(f, text="حساب المبيعات:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=10)
        self.sales_acc_var = tk.StringVar()
        self.sales_acc_combo = ttk.Combobox(f, textvariable=self.sales_acc_var, width=40)
        self.sales_acc_combo.grid(row=r, column=1, sticky="w", padx=5, pady=10)

    def _build_sup_tab(self, c):
        # [ITEM_DIALOG_LOAD_FIX_v1] أزرار كاملة + Right-Click
        tb = tk.Frame(self.tab_sup, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=5)
        make_button(tb, "➕ إضافة مورد", self._add_sup, "success", 15).pack(side="right", padx=5)
        make_button(tb, "✏️ تعديل", self._edit_sup, "warning", 15).pack(side="right", padx=5)
        make_button(tb, "🗑️ حذف", self._delete_sup_btn, "danger", 15).pack(side="right", padx=5)
        make_button(tb, "🔄 تحديث", self._load_suppliers, "primary", 15).pack(side="right", padx=5)

        cols = ("كود المورد", "اسم المورد", "سعر الشراء", "العملة")
        # لا نستخدم callbacks هنا — لأن self ليس لها _edit/_delete
        self.sup_tree = make_tree(
            self.tab_sup, cols, [120, 250, 100, 80], 10,
        )
        self.sup_tree.pack(fill="both", expand=True, padx=10, pady=5)
        self.sup_tree.bind("<Double-1>", lambda e: self._edit_sup())
        # Right-Click يدوياً
        try:
            from core.ui_helpers import attach_global_context_menu
            attach_global_context_menu(
                self.sup_tree,
                callbacks={
                    "edit": self._edit_sup,
                    "delete": self._delete_sup_btn,
                    "refresh": self._load_suppliers,
                }
            )
        except Exception:
            pass

    def _build_more_tab(self, c):
        f = tk.Frame(self.tab_more, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        tk.Label(f, text="الوزن:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.weight_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.weight_var, width=20).grid(row=0, column=1, sticky="w", padx=5, pady=5)
        
        tk.Label(f, text="كود HS (الجمارك):", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.hs_code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.hs_code_var, width=20).grid(row=1, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="بلد المنشأ:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=5)
        self.origin_country_var = tk.StringVar()
        tk.Entry(f, textvariable=self.origin_country_var, width=20).grid(row=2, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=3, column=0, sticky="ne", padx=5, pady=5)
        self.notes_text = tk.Text(f, width=50, height=4)
        self.notes_text.grid(row=3, column=1, sticky="w", padx=5, pady=5)

    def _quick_add_category(self):
        dlg = tk.Toplevel(self)
        dlg.title("تصنيف جديد")
        dlg.geometry("350x180")
        dlg.transient(self)
        dlg.grab_set()
        c = get_colors()
        dlg.configure(bg=c["bg"])

        tk.Label(dlg, text="اسم التصنيف:", bg=c["bg"], font=("Arial", 10, "bold")).pack(pady=15)
        name_var = tk.StringVar()
        tk.Entry(dlg, textvariable=name_var, width=35).pack(pady=5)

        def _save():
            name = name_var.get().strip()
            if not name:
                return messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=dlg)
            conn = get_conn(); cur = conn.cursor()
            try:
                code = generate_code_safe("item_categories", "CAT-", self.company_id, 3)
                cur.execute("INSERT INTO item_categories (company_id, code, name, is_active) VALUES (?, ?, ?, 1)", (self.company_id, code, name))
                conn.commit()
                self._load_lookups()
                self.cat_var.set(f"{code} - {name}")
                dlg.destroy()
            except Exception as e:
                messagebox.showerror("خطأ", str(e), parent=dlg)
            finally: conn.close()

        make_button(dlg, "💾 حفظ", _save, "success", 15).pack(pady=15)

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, code, name FROM item_categories WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._cat_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.cat_combo["values"] = list(self._cat_map.keys())

        cur.execute("SELECT id, code, name FROM uoms WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._uom_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        
        # تعبئة قائمة الوحدة الأساسية
        self.uom_combo["values"] = list(self._uom_map.keys())
        
        # [FIX] تعبئة قائمة وحدة الشراء (كانت فارغة)
        if hasattr(self, "p_uom_combo") and self.p_uom_combo:
            self.p_uom_combo["values"] = list(self._uom_map.keys())
            # اختيار القيمة الافتراضية إذا كانت الوحدة الأساسية محددة
            if self.uom_var.get():
                self.p_uom_var.set(self.uom_var.get())


        cur.execute("SELECT id, code, name FROM chart_of_accounts WHERE company_id=? AND is_group=0", (self.company_id,))
        self._acc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.inv_acc_combo["values"] = list(self._acc_map.keys())
        self.cogs_acc_combo["values"] = list(self._acc_map.keys())
        self.sales_acc_combo["values"] = list(self._acc_map.keys())
        conn.close()

    def _init_new(self):
        self.code_var.set(generate_code_safe("items", "ITEM-", self.company_id, pad=4))

    def _load_item(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM items WHERE id=?", (iid,))
        i = cur.fetchone()
        if not i:
            conn.close()
            self.destroy()
            return
            
        self.item_id = iid
        self.code_var.set(i["code"] or "")
        self.barcode_var.set(i["barcode"] or "")
        self.name_var.set(i["name"] or "")
        self.price_var.set(str(i["price"] or 0))
        self.cost_var.set(str(i["cost"] or 0))
        self.min_stock_var.set(str(i["min_stock"] or 0))
        self.max_stock_var.set(str(i["max_stock"] if "max_stock" in i.keys() and i["max_stock"] else 0))
        self.reorder_var.set(str(i["reorder_level"] if "reorder_level" in i.keys() and i["reorder_level"] else 0))
        self.hs_code_var.set(i["hs_code"] if "hs_code" in i.keys() and i["hs_code"] else "")
        self.origin_country_var.set(i["origin_country"] if "origin_country" in i.keys() and i["origin_country"] else "")
        self.active_var.set(int(i["is_active"] or 1))
        self.track_var.set(int(i["track_inventory"] or 1))
        self.serial_var.set(int(i["has_serial"] or 0))
        self.manufactured_var.set(int(i["is_manufactured"] or 0))
        self.weight_var.set(str(i["weight"] or 0))

        item_type_code = i["item_type"] or "finished"
        for code, label in ITEM_TYPES:
            if code == item_type_code:
                self.type_var.set(label)
                break

        self.apply_vat.set(int(i["is_taxable"] or 1))
        self.apply_table.set(int(i["apply_table_tax"] or 0) if "apply_table_tax" in i.keys() else 0)
        self.apply_wh.set(int(i["apply_wh_tax"] or 0) if "apply_wh_tax" in i.keys() else 0)

        for k, v in self._cat_map.items():
            if v == i["category_id"]: self.cat_var.set(k); break
        for k, v in self._uom_map.items():
            if v == i["uom_id"]: self.uom_var.set(k); break
        if i["purchase_uom_id"]:
            for k, v in self._uom_map.items():
                if v == i["purchase_uom_id"]: self.p_uom_var.set(k); break
        for k, v in self._acc_map.items():
            if v == i["inventory_account_id"]: self.inv_acc_var.set(k); break
        for k, v in self._acc_map.items():
            if v == i["cogs_account_id"]: self.cogs_acc_var.set(k); break
        for k, v in self._acc_map.items():
            if v == i["sales_account_id"]: self.sales_acc_var.set(k); break

        self.notes_text.insert("1.0", i["notes"] or "")

        # تحميل الموردين
        try:
            cur.execute("""
                SELECT s.supplier_item_code, p.name AS sup_name, s.price, s.currency
                FROM item_suppliers s JOIN partners p ON s.partner_id = p.id WHERE s.item_id=?
            """, (iid,))
            for r in cur.fetchall():
                if hasattr(self, "sup_tree") and self.sup_tree:
                    self.sup_tree.insert("", "end", values=(
                        r["supplier_item_code"] or "-", 
                        r["sup_name"], 
                        r["price"] or 0, 
                        r["currency"] or "EGP"
                    ))
        except Exception as e:
            print(f"Error loading suppliers: {e}")
            
        conn.close()

    def _save(self):
        _code = self.code_var.get().strip()
        _name = self.name_var.get().strip()
        if not _code or not _name:
            return messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
        self.code_var.set(_code)
        self.name_var.set(_name)
        
        type_key = next((k for k, v in ITEM_TYPES if v == self.type_var.get()), "finished")
        
        is_man = self.manufactured_var.get()

        conn = get_conn(); cur = conn.cursor()
        try:
            data = (
                self.code_var.get(), self.barcode_var.get(), self.name_var.get(),
                self._cat_map.get(self.cat_var.get()), type_key,
                self._uom_map.get(self.uom_var.get()),
                self._uom_map.get(self.p_uom_var.get()),
                float(self.price_var.get() or 0), float(self.cost_var.get() or 0),
                float(self.min_stock_var.get() or 0), float(self.max_stock_var.get() or 0), float(self.reorder_var.get() or 0),
                self.track_var.get(), self.serial_var.get(), self.active_var.get(), float(self.weight_var.get() or 0),
                self._acc_map.get(self.inv_acc_var.get()), self._acc_map.get(self.cogs_acc_var.get()), self._acc_map.get(self.sales_acc_var.get()),
                self.notes_text.get("1.0", "end").strip(),
                self.apply_vat.get(), is_man, self.apply_table.get(), self.apply_wh.get(),
                self.valuation_map.get(self.valuation_var.get() or "", "fifo"), self.hs_code_var.get(), self.origin_country_var.get()
            )
            if self.item_id:
                cur.execute("""
                    UPDATE items SET code=?, barcode=?, name=?, category_id=?, item_type=?, uom_id=?, purchase_uom_id=?, price=?, cost=?, min_stock=?, max_stock=?, reorder_level=?, track_inventory=?, has_serial=?, is_active=?, weight=?, inventory_account_id=?, cogs_account_id=?, sales_account_id=?, notes=?, is_taxable=?, is_manufactured=?, apply_table_tax=?, apply_wh_tax=?, valuation_method=?, hs_code=?, origin_country=?, updated_at=CURRENT_TIMESTAMP WHERE id=?
                """, data + (self.item_id,))
            else:
                cur.execute("""
                    INSERT INTO items (company_id, code, barcode, name, category_id, item_type, uom_id, purchase_uom_id, price, cost, min_stock, max_stock, reorder_level, track_inventory, has_serial, is_active, weight, inventory_account_id, cogs_account_id, sales_account_id, notes, is_taxable, is_manufactured, apply_table_tax, apply_wh_tax, valuation_method, hs_code, origin_country)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (self.company_id,) + data)
            conn.commit(); conn.close()
            messagebox.showinfo("تم", "تم حفظ الصنف", parent=self); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)


    def _load_suppliers(self):
        """تحميل موردي الصنف بأمان"""
        if not hasattr(self, "sup_tree") or not self.sup_tree:
            return
        for r in self.sup_tree.get_children():
            self.sup_tree.delete(r)
        item_id = getattr(self, "item_id", None)
        if not item_id:
            return
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT s.supplier_item_code, p.name AS sup_name, s.price, s.currency
                FROM item_suppliers s
                JOIN partners p ON s.partner_id = p.id
                WHERE s.item_id = ?
                ORDER BY s.id
            """, (item_id,))
            for r in cur.fetchall():
                self.sup_tree.insert("", "end", values=(
                    r["supplier_item_code"] or "-",
                    r["sup_name"],
                    r["price"] or 0,
                    r["currency"] or "EGP",
                ))
        except Exception as e:
            print(f"[!] _load_suppliers error: {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _edit_sup(self):
        """تعديل مورد الصنف"""
        if not hasattr(self, "sup_tree"): return
        sel = self.sup_tree.selection()
        if not sel:
            messagebox.showinfo("تنبيه", "اختر مورداً أولاً", parent=self)
            return
        if not getattr(self, "item_id", None):
            messagebox.showwarning("تنبيه", "احفظ الصنف أولاً", parent=self)
            return
        supplier_code = self.sup_tree.item(sel[0], "values")[0]
        supplier_name = self.sup_tree.item(sel[0], "values")[1]
        current_price = self.sup_tree.item(sel[0], "values")[2]
        current_currency = self.sup_tree.item(sel[0], "values")[3]
        
        dialog = tk.Toplevel(self)
        dialog.title("تعديل مورد")
        dialog.geometry("400x300")
        dialog.grab_set()
        c = get_colors()
        dialog.configure(bg=c["bg"])
        
        tk.Label(dialog, text="السعر:", bg=c["bg"]).pack(pady=5)
        price_var = tk.StringVar(value=str(current_price))
        tk.Entry(dialog, textvariable=price_var, width=30).pack(pady=5)
        
        tk.Label(dialog, text="العملة:", bg=c["bg"]).pack(pady=5)
        currency_var = tk.StringVar(value=current_currency)
        ttk.Combobox(dialog, textvariable=currency_var, values=["EGP", "USD", "EUR"], width=28).pack(pady=5)
        
        def _save():
            try: new_price = float(price_var.get() or 0)
            except: return
            conn = get_conn(); cur = conn.cursor()
            try:
                cur.execute("UPDATE item_suppliers SET price=?, currency=? WHERE item_id=? AND supplier_item_code=?", (new_price, currency_var.get(), self.item_id, supplier_code))
                conn.commit()
            finally: conn.close()
            dialog.destroy(); self._load_suppliers()
            
        tk.Button(dialog, text="حفظ", command=_save).pack(pady=15)

    def _delete_sup_btn(self):
        if not hasattr(self, "sup_tree"): return
        sel = self.sup_tree.selection()
        if not sel:
            messagebox.showinfo("تنبيه", "اختر مورداً أولاً", parent=self)
            return
        if not getattr(self, "item_id", None):
            messagebox.showwarning("تنبيه", "احفظ الصنف أولاً", parent=self)
            return
            
        sup_code = self.sup_tree.item(sel[0], "values")[0]
        sup_name = self.sup_tree.item(sel[0], "values")[1]
        
        if not messagebox.askyesno("تأكيد", f"حذف المورد {sup_name}؟", parent=self): 
            return
            
        conn = get_conn()
        cur = conn.cursor()
        try:
            # الحذف بناءً على كود المورد أو اسمه
            if sup_code == "-" or not sup_code:
                cur.execute("""
                    DELETE FROM item_suppliers 
                    WHERE item_id=? AND partner_id = (SELECT id FROM partners WHERE name=?)
                """, (self.item_id, sup_name))
            else:
                cur.execute("""
                    DELETE FROM item_suppliers 
                    WHERE item_id=? AND supplier_item_code=?
                """, (self.item_id, sup_code))
            conn.commit()
            messagebox.showinfo("تم", "تم حذف المورد", parent=self)
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", f"فشل الحذف: {e}", parent=self)
        finally:
            conn.close()
            
        self._load_suppliers()


    def _add_sup(self):
        """إضافة مورد للصنف."""
        if not self.item_id:
            messagebox.showwarning("تنبيه", "احفظ الصنف أولاً", parent=self)
            return

        dialog = tk.Toplevel(self)
        dialog.title("إضافة مورد")
        dialog.geometry("450x350")
        dialog.transient(self)
        dialog.grab_set()
        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(dialog, text="🚚 إضافة مورد للصنف",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold")).pack(pady=10)

        f = tk.Frame(dialog, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=10)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND is_deleted=0 AND type IN ('supplier', 'both')
            ORDER BY name
        """, (self.company_id,))
        suppliers = cur.fetchall()
        conn.close()

        supplier_map = {r["name"]: r["id"] for r in suppliers}

        r = 0
        tk.Label(f, text="المورد *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        supplier_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=supplier_var,
            values=list(supplier_map.keys()), width=30
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="كود المورد للصنف:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        sup_code_var = tk.StringVar()
        tk.Entry(f, textvariable=sup_code_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="السعر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        price_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=price_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="العملة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        currency_var = tk.StringVar(value="EGP")
        ttk.Combobox(
            f, textvariable=currency_var,
            values=["EGP", "USD", "EUR"], width=28
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        def _save():
            name = supplier_var.get()
            if not name or name not in supplier_map:
                messagebox.showwarning("تنبيه", "اختر المورد", parent=dialog)
                return

            try:
                price = float(price_var.get() or 0)
            except ValueError:
                price = 0

            conn = get_conn()
            cur = conn.cursor()
            try:
                cur.execute("""
                    INSERT INTO item_suppliers
                    (company_id, item_id, partner_id, supplier_item_code, price, currency)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    self.company_id, self.item_id, supplier_map[name],
                    sup_code_var.get() or None, price, currency_var.get()
                ))
                conn.commit()
                conn.close()
                dialog.destroy()
                self._load_suppliers()
                messagebox.showinfo("تم", "تم إضافة المورد", parent=self)
            except Exception as e:
                conn.rollback()
                conn.close()
                messagebox.showerror("خطأ", str(e), parent=dialog)

        btn = tk.Frame(dialog, bg=c["bg"])
        btn.pack(pady=15)
        make_button(btn, "💾 حفظ", _save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)

    def _delete_sup(self):
        """حذف مورد من الصنف."""
        sel = self.sup_tree.selection()
        if not sel:
            messagebox.showinfo("تنبيه", "اختر مورداً أولاً", parent=self)
            return

        if not messagebox.askyesno("تأكيد", "حذف المورد من الصنف؟", parent=self):
            return

        supplier_code = self.sup_tree.item(sel[0], "values")[0]

        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                DELETE FROM item_suppliers
                WHERE item_id=? AND supplier_item_code=?
            """, (self.item_id, supplier_code))
            conn.commit()
            conn.close()
            self._load_suppliers()
            messagebox.showinfo("تم", "تم حذف المورد", parent=self)
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# [LOCALIZE_v1]
