# -*- coding: utf-8 -*-
"""
Factory v3 — Production Items Excel (Import/Export)
=====================================================
تاب "استيراد/تصدير الأصناف" — Odoo 17 Style.

الميزات:
- تصدير الأصناف (48 عمود + رصيد كل مخزن نشط + الإجمالي)
- استيراد الأصناف (validation + duplicate handling + backup)
- قالب Excel جاهز
- ⚠️ الأرصدة لا تُعدَّل من الاستيراد (فقط cache + warehouse_stock للقراءة)
- ⚠️ عند إنشاء صنف جديد: يتم إنشاء warehouse_stock (0 rows) لكل مخزن

Author: Factory v3 Team
Date: 2026-11-02
Version: 1.0
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree

from modules.production_excel_shared import (
    t, tt, take_backup,
    load_items_lookup, load_uoms_lookup, load_warehouses_lookup,
    load_taxes_lookup, load_item_categories_lookup, load_accounts_lookup,
    load_partners_lookup,
    write_sheet_with_headers, get_excel_styles,
    is_empty, safe_float, safe_int, normalize_code,
    make_export_filename,
)


# ============================================================
# CONSTANTS
# ============================================================
ITEM_TYPES = {"finished", "raw", "semi", "service", "consumable"}
VALUATION_METHODS = {"fifo", "average", "standard"}

# 31 عمود أساسي (بدون أعمدة الرصيد الديناميكية)
BASE_HEADERS_AR = [
    "الكود", "الباركود", "الاسم", "الاسم (EN)", "الوصف",
    "التصنيف", "نوع الصنف", "الوحدة الأساسية", "وحدة الشراء", "وحدة البيع",
    "التكلفة", "السعر", "العملة",
    "خاضع للضريبة", "الضريبة", "نسبة الضريبة الافتراضية",
    "الحد الأدنى", "الحد الأقصى", "حد الطلب",
    "له سيريال", "تتبع المخزون", "طريقة التقييم",
    "حساب المخزون", "حساب COGS", "حساب المبيعات", "المورد الافتراضي",
    "الوزن", "وحدة الوزن", "HS Code", "بلد المنشأ",
    "مصنّع", "الماركة", "الموديل",
    "رصيد افتتاحي", "تكلفة افتتاحية",
    "نشط", "ملاحظات",
]
BASE_HEADERS_EN = [
    "Code", "Barcode", "Name", "Name (EN)", "Description",
    "Category", "Item Type", "Base UoM", "Purchase UoM", "Sale UoM",
    "Cost", "Price", "Currency",
    "Taxable", "Tax", "Default Tax Rate",
    "Min Stock", "Max Stock", "Reorder Level",
    "Has Serial", "Track Inventory", "Valuation Method",
    "Inventory Acct", "COGS Acct", "Sales Acct", "Default Supplier",
    "Weight", "Weight UoM", "HS Code", "Origin Country",
    "Manufactured", "Brand", "Model",
    "Opening Qty", "Opening Cost",
    "Active", "Notes",
]

BASE_WIDTHS = [
    14, 14, 30, 25, 25,
    16, 12, 12, 12, 12,
    10, 10, 8,
    8, 20, 10,
    10, 10, 10,
    8, 8, 12,
    18, 18, 18, 20,
    8, 10, 12, 10,
    8, 12, 12,
    10, 10,
    8, 25,
]


# ============================================================
# MAIN TAB
# ============================================================
class ItemsExcelTab:
    """تاب استيراد/تصدير الأصناف"""

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None

    def build(self):
        c = get_colors()

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(
            toolbar, text=tt("items"),
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 14, "bold"),
        ).pack(side="right", padx=10)

        make_button(
            toolbar, f"📤 {tt('export')}",
            self._export, "success", 16,
        ).pack(side="right", padx=4)

        make_button(
            toolbar, f"📥 {tt('import')}",
            self._import, "info", 16,
        ).pack(side="right", padx=4)

        make_button(
            toolbar, f"📄 {tt('template')}",
            self._download_template, "warning", 16,
        ).pack(side="right", padx=4)

        make_button(
            toolbar, f"🔄 {tt('refresh')}",
            self._refresh, "primary", 12,
        ).pack(side="left", padx=4)

        # Warning banner
        banner = tk.Frame(self.parent, bg="#FCE4EC", height=60)
        banner.pack(fill="x", padx=10, pady=(0, 8))
        banner.pack_propagate(False)
        tk.Label(
            banner,
            text=(
                "⚠️ تحذير: أرصدة المخزون لا تُعدَّل من الاستيراد — استخدم شاشة تسويات المخزون\n"
                "✅ عند إنشاء صنف جديد: يُنشأ سجل warehouse_stock بقيمة 0 لكل مخزن\n"
                "📋 التصدير يشمل: 37 عمود أساسي + عمود لكل مخزن نشط + إجمالي"
            ),
            bg="#FCE4EC", fg="#AD1457",
            font=("Arial", 9), justify="right",
        ).pack(side="right", padx=15, pady=6)

        # Tree
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = (
            "ID", "الكود", "الاسم", "التصنيف", "نوع الصنف",
            "الوحدة", "التكلفة", "السعر", "المخزون", "مصنّع", "نشط",
        )
        widths = [50, 100, 250, 130, 90, 70, 90, 90, 90, 60, 60]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        # Status bar
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="",
            bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT i.id, i.code, i.name, i.item_type,
                   i.cost, i.price, i.stock, i.is_manufactured, i.is_active,
                   u.code AS uom_code,
                   c.name AS cat_name
            FROM items i
            LEFT JOIN uoms u ON i.uom_id = u.id
            LEFT JOIN item_categories c ON i.category_id = c.id
            WHERE i.company_id=? AND i.is_deleted=0
            ORDER BY i.code
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        for r in rows:
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["code"], r["name"],
                r["cat_name"] or "-",
                r["item_type"] or "-",
                r["uom_code"] or "-",
                f"{r['cost'] or 0:.2f}",
                f"{r['price'] or 0:.2f}",
                f"{r['stock'] or 0:.2f}",
                "✓" if r["is_manufactured"] else "✗",
                "✓" if r["is_active"] else "✗",
            ))

        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(rows)} صنف")

    # ============================================================
    # EXPORT
    # ============================================================
    def _export(self):
        ItemsExportDialog(self.app, self.company_id, on_done=self._refresh)

    # ============================================================
    # TEMPLATE
    # ============================================================
    def _download_template(self):
        try:
            from openpyxl import Workbook
        except ImportError:
            messagebox.showerror("خطأ", "openpyxl غير مثبت", parent=self.app)
            return

        path = filedialog.asksaveasfilename(
            title="حفظ قالب الأصناف",
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialfile="Items_Template.xlsx",
        )
        if not path:
            return

        try:
            # أعمدة الرصيد الديناميكية
            _, _, active_wh = load_warehouses_lookup(self.company_id)
            stock_headers_ar = [f"رصيد: {w['name']}" for w in active_wh]
            stock_headers_en = [f"Stock: {w['code']}" for w in active_wh]

            headers_ar = BASE_HEADERS_AR + stock_headers_ar + ["إجمالي الأرصدة"]
            headers_en = BASE_HEADERS_EN + stock_headers_en + ["Total Stock"]
            widths = BASE_WIDTHS + [12] * len(active_wh) + [12]

            example_row = (
                "ITEM-EX-001", "6281234567890", "صنف مثال", "Sample Item", "",
                "عام", "finished", "PCS", "", "",
                100.0, 150.0, "EGP",
                1, "VAT 14%", 14.0,
                0, 0, 0,
                0, 1, "fifo",
                "", "", "", "",
                0.5, "KG", "", "EG",
                1, "SampleBrand", "SampleModel",
                0, 0,
                1, "",
            ) + tuple(0 for _ in active_wh) + (0,)

            wb = Workbook()
            ws = wb.active
            ws.title = "Items"

            write_sheet_with_headers(ws, headers_ar, headers_en, [example_row], widths)
            wb.save(path)

            messagebox.showinfo(
                "تم", f"تم حفظ القالب في:\n{path}",
                parent=self.app,
            )
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)

    # ============================================================
    # IMPORT
    # ============================================================
    def _import(self):
        path = filedialog.askopenfilename(
            title="اختر ملف الأصناف",
            filetypes=[("Excel", "*.xlsx"), ("All", "*.*")],
        )
        if not path:
            return

        try:
            ItemsImportDialog(self.app, self.company_id, path, on_done=self._refresh)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# EXPORT DIALOG
# ============================================================
class ItemsExportDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_done):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_done = on_done

        c = get_colors()
        self.title("تصدير الأصناف إلى Excel")
        self.geometry("600x450")
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        tk.Label(
            self, text="📤 تصدير الأصناف إلى Excel",
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 14, "bold"),
        ).pack(pady=15)

        options = tk.LabelFrame(
            self, text=" خيارات التصدير ",
            bg=c["bg"], fg=c["primary"],
            padx=15, pady=10,
        )
        options.pack(fill="x", padx=20, pady=10)

        self.active_only_var = tk.IntVar(value=1)
        tk.Checkbutton(
            options, text="تصدير الأصناف النشطة فقط (is_active=1)",
            variable=self.active_only_var, bg=c["bg"],
        ).pack(anchor="e", pady=3)

        self.include_stock_var = tk.IntVar(value=1)
        tk.Checkbutton(
            options, text="تضمين أرصدة المخازن (عمود لكل مخزن + الإجمالي)",
            variable=self.include_stock_var, bg=c["bg"],
        ).pack(anchor="e", pady=3)

        # Info
        info = tk.Frame(self, bg="#E3F2FD")
        info.pack(fill="x", padx=20, pady=10)
        tk.Label(
            info,
            text=(
                "📋 التصدير يحتوي:\n"
                "  • 37 عمود أساسي (كل حقول items)\n"
                "  • عمود لكل مخزن نشط (رصيد)\n"
                "  • عمود الإجمالي\n\n"
                "🎨 رأس عربي + إنجليزي (Odoo style)"
            ),
            bg="#E3F2FD", fg="#1565C0",
            font=("Arial", 10), justify="right",
        ).pack(padx=10, pady=8, anchor="e")

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(fill="x", pady=20)
        make_button(btn, "📤 بدء التصدير", self._do_export, "success", 18).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _do_export(self):
        # Lookups
        items_by_code = load_items_lookup(self.company_id)
        uoms_by_code = load_uoms_lookup(self.company_id)
        taxes_by_name, taxes_by_code = load_taxes_lookup(self.company_id)
        cats_by_name, cats_by_code = load_item_categories_lookup(self.company_id)
        accounts_by_label, accounts_by_code = load_accounts_lookup(self.company_id)
        suppliers_by_name, suppliers_by_code = load_partners_lookup(self.company_id, "supplier")
        _, _, active_wh = load_warehouses_lookup(self.company_id)

        # جلب الأصناف
        conn = get_conn()
        cur = conn.cursor()
        sql = """
            SELECT i.*, 
                   u.code AS uom_code, u.name AS uom_name,
                   pu.code AS purchase_uom_code,
                   su.code AS sale_uom_code,
                   wu.code AS weight_uom_code,
                   c.name AS category_name,
                   t.code AS tax_code, t.name AS tax_name,
                   coa_inv.code AS inv_acc_code,
                   coa_cogs.code AS cogs_acc_code,
                   coa_sales.code AS sales_acc_code,
                   p.name AS supplier_name
            FROM items i
            LEFT JOIN uoms u ON i.uom_id = u.id
            LEFT JOIN uoms pu ON i.purchase_uom_id = pu.id
            LEFT JOIN uoms su ON i.sale_uom_id = su.id
            LEFT JOIN uoms wu ON i.weight_uom_id = wu.id
            LEFT JOIN item_categories c ON i.category_id = c.id
            LEFT JOIN taxes t ON i.tax_id = t.id
            LEFT JOIN chart_of_accounts coa_inv ON i.inventory_account_id = coa_inv.id
            LEFT JOIN chart_of_accounts coa_cogs ON i.cogs_account_id = coa_cogs.id
            LEFT JOIN chart_of_accounts coa_sales ON i.sales_account_id = coa_sales.id
            LEFT JOIN partners p ON i.default_supplier_id = p.id
            WHERE i.company_id=? AND i.is_deleted=0
        """
        params = [self.company_id]
        if self.active_only_var.get():
            sql += " AND i.is_active=1"
        sql += " ORDER BY i.code"
        cur.execute(sql, params)
        items = [dict(r) for r in cur.fetchall()]

        if not items:
            conn.close()
            messagebox.showinfo("تنبيه", "لا توجد أصناف مطابقة", parent=self)
            return

        # جلب الأرصدة لكل مخزن (لو مطلوب)
        stock_map = {}  # (item_id, warehouse_id) -> quantity
        if self.include_stock_var.get() and active_wh:
            cur.execute("""
                SELECT item_id, warehouse_id, quantity
                FROM warehouse_stock
                WHERE company_id=?
            """, (self.company_id,))
            for r in cur.fetchall():
                stock_map[(r["item_id"], r["warehouse_id"])] = float(r["quantity"] or 0)

        conn.close()

        # بناء الرؤوس
        headers_ar = list(BASE_HEADERS_AR)
        headers_en = list(BASE_HEADERS_EN)
        widths = list(BASE_WIDTHS)

        if self.include_stock_var.get() and active_wh:
            for w in active_wh:
                headers_ar.append(f"رصيد: {w['name']}")
                headers_en.append(f"Stock: {w['code']}")
                widths.append(12)
            headers_ar.append("إجمالي الأرصدة")
            headers_en.append("Total Stock")
            widths.append(12)

        # بناء الصفوف
        rows = []
        for it in items:
            row = [
                it["code"] or "",
                it["barcode"] or "",
                it["name"] or "",
                it["name_en"] or "",
                it["description"] or "",
                it["category_name"] or "",
                it["item_type"] or "",
                it["uom_code"] or "",
                it["purchase_uom_code"] or "",
                it["sale_uom_code"] or "",
                it["cost"] or 0,
                it["price"] or 0,
                it["price_currency"] or "EGP",
                it["is_taxable"] or 0,
                it["tax_name"] or "",
                it["default_tax_rate"] or 0,
                it["min_stock"] or 0,
                it["max_stock"] or 0,
                it["reorder_level"] or 0,
                it["has_serial"] or 0,
                it["track_inventory"] or 0,
                it["valuation_method"] or "fifo",
                it["inv_acc_code"] or "",
                it["cogs_acc_code"] or "",
                it["sales_acc_code"] or "",
                it["supplier_name"] or "",
                it["weight"] or 0,
                it["weight_uom_code"] or "",
                it["hs_code"] or "",
                it["origin_country"] or "",
                it["is_manufactured"] or 0,
                it["brand"] or "",
                it["model"] or "",
                it["opening_qty"] or 0,
                it["opening_cost"] or 0,
                it["is_active"] or 0,
                it["notes"] or "",
            ]

            if self.include_stock_var.get() and active_wh:
                total_stock = 0.0
                for w in active_wh:
                    qty = stock_map.get((it["id"], w["id"]), 0.0)
                    row.append(qty)
                    total_stock += qty
                row.append(total_stock)

            rows.append(tuple(row))

        # Save As
        default_name = make_export_filename("Items_Export")
        path = filedialog.asksaveasfilename(
            title="حفظ ملف الأصناف",
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialfile=default_name,
        )
        if not path:
            return

        try:
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = "Items"

            write_sheet_with_headers(ws, headers_ar, headers_en, rows, widths)
            wb.save(path)

            messagebox.showinfo(
                "تم التصدير",
                f"✅ تم التصدير بنجاح\n\n"
                f"📁 الملف: {os.path.basename(path)}\n"
                f"📊 عدد الأصناف: {len(items)}\n"
                f"📋 عدد الأعمدة: {len(headers_ar)}\n\n"
                f"المسار الكامل:\n{path}",
                parent=self,
            )

            self.destroy()
            if self.on_done:
                self.on_done()

        except Exception as e:
            messagebox.showerror("خطأ في التصدير", str(e), parent=self)


# ============================================================
# IMPORT DIALOG
# ============================================================
class ItemsImportDialog(tk.Toplevel):
    """نافذة استيراد الأصناف."""

    def __init__(self, app, company_id, file_path, on_done=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.file_path = file_path
        self.on_done = on_done

        self.rows_data = []
        self.validation_errors = []
        self.existing_items = {}  # code -> id

        # Lookups
        self.uoms_by_code = {}
        self.taxes_by_name = {}
        self.taxes_by_code = {}
        self.cats_by_name = {}
        self.cats_by_code = {}
        self.accounts_by_label = {}
        self.accounts_by_code = {}
        self.suppliers_by_name = {}
        self.suppliers_by_code = {}
        self.active_warehouses = []

        # Duplicate handling
        self.dup_choice = None
        self.dup_apply_all = False

        c = get_colors()
        self.title("استيراد الأصناف من Excel")
        self.geometry("1100x750")
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._load_lookups()
        self._parse_file()
        self._build(c)

    def _load_lookups(self):
        self.uoms_by_code = load_uoms_lookup(self.company_id)
        self.taxes_by_name, self.taxes_by_code = load_taxes_lookup(self.company_id)
        self.cats_by_name, self.cats_by_code = load_item_categories_lookup(self.company_id)
        self.accounts_by_label, self.accounts_by_code = load_accounts_lookup(self.company_id)
        self.suppliers_by_name, self.suppliers_by_code = load_partners_lookup(self.company_id, "supplier")
        _, _, self.active_warehouses = load_warehouses_lookup(self.company_id)

        # Existing items
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT code, id FROM items WHERE company_id=? AND is_deleted=0",
            (self.company_id,),
        )
        for r in cur.fetchall():
            self.existing_items[r["code"]] = r["id"]
        conn.close()

    def _parse_file(self):
        try:
            from openpyxl import load_workbook
        except ImportError:
            messagebox.showerror("خطأ", "openpyxl غير مثبت", parent=self)
            self.destroy()
            return

        try:
            wb = load_workbook(self.file_path, data_only=True)
        except Exception as e:
            messagebox.showerror("خطأ في فتح الملف", str(e), parent=self)
            self.destroy()
            return

        # أول ورقة (Items)
        if "Items" in wb.sheetnames:
            ws = wb["Items"]
        else:
            ws = wb.active

        # نقرأ من صف 3 (بعد رأس عربي + EN)
        for row_idx, row in enumerate(ws.iter_rows(min_row=3, values_only=True), start=3):
            if not row or all(v is None or str(v).strip() == "" for v in row):
                continue

            def g(idx, default=None):
                if idx < len(row):
                    return row[idx]
                return default

            self.rows_data.append({
                "_row": row_idx,
                "code": str(g(0, "") or "").strip(),
                "barcode": str(g(1, "") or "").strip(),
                "name": str(g(2, "") or "").strip(),
                "name_en": str(g(3, "") or "").strip(),
                "description": str(g(4, "") or "").strip(),
                "category_name": str(g(5, "") or "").strip(),
                "item_type": str(g(6, "") or "finished").strip(),
                "uom_code": str(g(7, "") or "").strip(),
                "purchase_uom_code": str(g(8, "") or "").strip(),
                "sale_uom_code": str(g(9, "") or "").strip(),
                "cost": safe_float(g(10), 0),
                "price": safe_float(g(11), 0),
                "currency": str(g(12, "") or "EGP").strip(),
                "is_taxable": safe_int(g(13), 0),
                "tax_name": str(g(14, "") or "").strip(),
                "default_tax_rate": safe_float(g(15), 0),
                "min_stock": safe_float(g(16), 0),
                "max_stock": safe_float(g(17), 0),
                "reorder_level": safe_float(g(18), 0),
                "has_serial": safe_int(g(19), 0),
                "track_inventory": safe_int(g(20), 1),
                "valuation_method": str(g(21, "") or "fifo").strip(),
                "inv_acc_code": str(g(22, "") or "").strip(),
                "cogs_acc_code": str(g(23, "") or "").strip(),
                "sales_acc_code": str(g(24, "") or "").strip(),
                "supplier_name": str(g(25, "") or "").strip(),
                "weight": safe_float(g(26), 0),
                "weight_uom_code": str(g(27, "") or "").strip(),
                "hs_code": str(g(28, "") or "").strip(),
                "origin_country": str(g(29, "") or "").strip(),
                "is_manufactured": safe_int(g(30), 0),
                "brand": str(g(31, "") or "").strip(),
                "model": str(g(32, "") or "").strip(),
                "opening_qty": safe_float(g(33), 0),
                "opening_cost": safe_float(g(34), 0),
                "is_active": safe_int(g(35), 1),
                "notes": str(g(36, "") or "").strip(),
            })

        self._validate()

    def _validate(self):
        errors = []
        seen_codes = set()

        for it in self.rows_data:
            row = it["_row"]

            if not it["code"]:
                errors.append({"row": row, "col": "الكود", "reason": "فارغ"})
                continue

            if it["code"] in seen_codes:
                errors.append({"row": row, "col": "الكود", "reason": "مكرر داخل الملف"})
            seen_codes.add(it["code"])

            if not it["name"]:
                errors.append({"row": row, "col": "الاسم", "reason": "فارغ"})

            if it["item_type"] not in ITEM_TYPES:
                errors.append({"row": row, "col": "نوع الصنف", "reason": f"قيمة غير صحيحة ({it['item_type']})"})

            if it["valuation_method"] not in VALUATION_METHODS:
                errors.append({"row": row, "col": "طريقة التقييم", "reason": f"قيمة غير صحيحة ({it['valuation_method']})"})

            if it["uom_code"] and it["uom_code"] not in self.uoms_by_code:
                errors.append({"row": row, "col": "الوحدة الأساسية", "reason": f"غير موجودة ({it['uom_code']})"})

            if it["purchase_uom_code"] and it["purchase_uom_code"] not in self.uoms_by_code:
                errors.append({"row": row, "col": "وحدة الشراء", "reason": f"غير موجودة ({it['purchase_uom_code']})"})

            if it["sale_uom_code"] and it["sale_uom_code"] not in self.uoms_by_code:
                errors.append({"row": row, "col": "وحدة البيع", "reason": f"غير موجودة ({it['sale_uom_code']})"})

            if it["tax_name"] and it["tax_name"] not in self.taxes_by_name:
                errors.append({"row": row, "col": "الضريبة", "reason": f"غير موجودة ({it['tax_name']})"})

            if it["category_name"] and it["category_name"] not in self.cats_by_name:
                errors.append({"row": row, "col": "التصنيف", "reason": f"غير موجود ({it['category_name']})"})

            if it["inv_acc_code"] and it["inv_acc_code"] not in self.accounts_by_code:
                errors.append({"row": row, "col": "حساب المخزون", "reason": f"غير موجود ({it['inv_acc_code']})"})

            if it["cogs_acc_code"] and it["cogs_acc_code"] not in self.accounts_by_code:
                errors.append({"row": row, "col": "حساب COGS", "reason": f"غير موجود ({it['cogs_acc_code']})"})

            if it["sales_acc_code"] and it["sales_acc_code"] not in self.accounts_by_code:
                errors.append({"row": row, "col": "حساب المبيعات", "reason": f"غير موجود ({it['sales_acc_code']})"})

            if it["supplier_name"] and it["supplier_name"] not in self.suppliers_by_name:
                errors.append({"row": row, "col": "المورد الافتراضي", "reason": f"غير موجود ({it['supplier_name']})"})

            if it["weight_uom_code"] and it["weight_uom_code"] not in self.uoms_by_code:
                errors.append({"row": row, "col": "وحدة الوزن", "reason": f"غير موجودة ({it['weight_uom_code']})"})

        self.validation_errors = errors

    def _build(self, c):
        tk.Label(
            self, text=f"📥 استيراد الأصناف — {os.path.basename(self.file_path)}",
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 14, "bold"),
        ).pack(pady=10)

        stats_frame = tk.Frame(self, bg="#E3F2FD")
        stats_frame.pack(fill="x", padx=15, pady=5)
        tk.Label(
            stats_frame,
            text=(
                f"📊 صفوف: {len(self.rows_data)}  |  "
                f"❌ أخطاء: {len(self.validation_errors)}  |  "
                f"✅ صحيحة: {len(self.rows_data) - len(set(e['row'] for e in self.validation_errors))}"
            ),
            bg="#E3F2FD", fg="#1565C0",
            font=("Arial", 11, "bold"),
        ).pack(padx=10, pady=8)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=15, pady=10)

        # Preview
        t1 = tk.Frame(nb, bg=c["bg"])
        nb.add(t1, text=f"📋 معاينة ({len(self.rows_data)})")
        preview_cols = ["Row", "Code", "Name", "Item Type", "UoM", "Cost", "Price", "Active"]
        preview_rows = [
            (r["_row"], r["code"], r["name"], r["item_type"],
             r["uom_code"], r["cost"], r["price"], r["is_active"])
            for r in self.rows_data
        ]
        self._build_table(t1, preview_cols, preview_rows)

        # Errors
        t2 = tk.Frame(nb, bg=c["bg"])
        nb.add(t2, text=f"❌ أخطاء ({len(self.validation_errors)})")
        self._build_errors(t2)

        # Buttons
        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(fill="x", pady=15)

        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="left", padx=10)

        error_rows = set(e["row"] for e in self.validation_errors)
        valid_count = len([r for r in self.rows_data if r["_row"] not in error_rows])

        if valid_count > 0:
            make_button(
                btn, f"✅ استيراد ({valid_count})",
                self._do_import, "success", 28,
            ).pack(side="right", padx=10)
        else:
            make_button(btn, "⚠️ لا صفوف صحيحة", lambda: None, "danger", 28).pack(side="right", padx=10)

    def _build_table(self, parent, headers, rows):
        c = get_colors()
        tf = tk.Frame(parent, bg=c["bg"])
        tf.pack(fill="both", expand=True, padx=5, pady=5)

        tree = ttk.Treeview(tf, columns=headers, show="headings", height=15)
        for h in headers:
            tree.heading(h, text=h)
            tree.column(h, width=100, anchor="center")

        vsb = ttk.Scrollbar(tf, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)

        for r in rows:
            tree.insert("", "end", values=r)

    def _build_errors(self, parent):
        c = get_colors()
        if not self.validation_errors:
            tk.Label(parent, text="✅ لا توجد أخطاء — كل الصفوف صحيحة",
                     bg=c["bg"], fg="green", font=("Arial", 12, "bold")).pack(pady=30)
            return

        tf = tk.Frame(parent, bg=c["bg"])
        tf.pack(fill="both", expand=True, padx=5, pady=5)

        cols = ("Row", "Column", "Reason")
        tree = ttk.Treeview(tf, columns=cols, show="headings", height=15)
        tree.heading("Row", text="الصف")
        tree.heading("Column", text="العمود")
        tree.heading("Reason", text="السبب")
        tree.column("Row", width=60, anchor="center")
        tree.column("Column", width=200, anchor="center")
        tree.column("Reason", width=500, anchor="w")

        vsb = ttk.Scrollbar(tf, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)

        for e in self.validation_errors:
            tree.insert("", "end", values=(e["row"], e["col"], e["reason"]))

    def _do_import(self):
        error_rows = set(e["row"] for e in self.validation_errors)
        valid_rows = [r for r in self.rows_data if r["_row"] not in error_rows]

        if not valid_rows:
            messagebox.showinfo("تنبيه", "لا صفوف صحيحة", parent=self)
            return

        if not messagebox.askyesno(
            "تأكيد",
            f"سيتم استيراد {len(valid_rows)} صنف.\n\n"
            f"⚠️ الأرصدة لن تُعدَّل.\n"
            f"✅ سيتم أخذ نسخة احتياطية تلقائية.\n\n"
            f"متابعة؟",
            parent=self,
        ):
            return

        ok, backup_path, err = take_backup(label="before_items_import")
        if not ok:
            messagebox.showerror(
                "فشل النسخة الاحتياطية",
                f"لم يتم الاستيراد.\n\nالسبب: {err}",
                parent=self,
            )
            return

        try:
            result = self._execute_import(valid_rows)
        except Exception as e:
            messagebox.showerror("خطأ في الاستيراد", str(e), parent=self)
            return

        ItemsImportReportDialog(
            self, result, backup_path,
            on_close=lambda: (self.destroy(), self.on_done and self.on_done()),
        )

    def _execute_import(self, rows):
        conn = get_conn()
        cur = conn.cursor()

        stats = {"created": 0, "updated": 0, "skipped": 0, "errors": []}

        try:
            for it in rows:
                code = it["code"]
                is_existing = code in self.existing_items

                # Lookups
                uom_id = self.uoms_by_code.get(it["uom_code"], {}).get("id") if it["uom_code"] else None
                purchase_uom_id = self.uoms_by_code.get(it["purchase_uom_code"], {}).get("id") if it["purchase_uom_code"] else None
                sale_uom_id = self.uoms_by_code.get(it["sale_uom_code"], {}).get("id") if it["sale_uom_code"] else None
                weight_uom_id = self.uoms_by_code.get(it["weight_uom_code"], {}).get("id") if it["weight_uom_code"] else None
                tax_id = self.taxes_by_name.get(it["tax_name"], {}).get("id") if it["tax_name"] else None
                category_id = self.cats_by_name.get(it["category_name"], {}).get("id") if it["category_name"] else None
                inv_acc_id = self.accounts_by_code.get(it["inv_acc_code"], {}).get("id") if it["inv_acc_code"] else None
                cogs_acc_id = self.accounts_by_code.get(it["cogs_acc_code"], {}).get("id") if it["cogs_acc_code"] else None
                sales_acc_id = self.accounts_by_code.get(it["sales_acc_code"], {}).get("id") if it["sales_acc_code"] else None
                supplier_id = self.suppliers_by_name.get(it["supplier_name"], {}).get("id") if it["supplier_name"] else None

                if is_existing:
                    action = self._resolve_duplicate(code)
                    if action == "skip":
                        stats["skipped"] += 1
                        continue

                    # Update
                    cur.execute("""
                        UPDATE items SET
                            barcode=?, name=?, name_en=?, description=?,
                            category_id=?, item_type=?, uom_id=?,
                            purchase_uom_id=?, sale_uom_id=?,
                            cost=?, price=?, price_currency=?,
                            is_taxable=?, tax_id=?, default_tax_rate=?,
                            min_stock=?, max_stock=?, reorder_level=?,
                            has_serial=?, track_inventory=?, valuation_method=?,
                            inventory_account_id=?, cogs_account_id=?, sales_account_id=?,
                            default_supplier_id=?, weight=?, weight_uom_id=?,
                            hs_code=?, origin_country=?, is_manufactured=?,
                            brand=?, model=?, opening_qty=?, opening_cost=?,
                            is_active=?, notes=?, updated_at=CURRENT_TIMESTAMP
                        WHERE id=?
                    """, (
                        it["barcode"] or None, it["name"], it["name_en"] or None,
                        it["description"] or None,
                        category_id, it["item_type"], uom_id,
                        purchase_uom_id, sale_uom_id,
                        it["cost"], it["price"], it["currency"],
                        it["is_taxable"], tax_id, it["default_tax_rate"],
                        it["min_stock"], it["max_stock"], it["reorder_level"],
                        it["has_serial"], it["track_inventory"], it["valuation_method"],
                        inv_acc_id, cogs_acc_id, sales_acc_id,
                        supplier_id, it["weight"], weight_uom_id,
                        it["hs_code"] or None, it["origin_country"] or None,
                        it["is_manufactured"],
                        it["brand"] or None, it["model"] or None,
                        it["opening_qty"], it["opening_cost"],
                        it["is_active"], it["notes"] or None,
                        self.existing_items[code],
                    ))
                    stats["updated"] += 1
                else:
                    # Insert
                    cur.execute("""
                        INSERT INTO items
                        (company_id, code, barcode, name, name_en, description,
                         category_id, item_type, uom_id, purchase_uom_id, sale_uom_id,
                         cost, price, price_currency,
                         is_taxable, tax_id, default_tax_rate,
                         min_stock, max_stock, reorder_level,
                         has_serial, track_inventory, valuation_method,
                         inventory_account_id, cogs_account_id, sales_account_id,
                         default_supplier_id, weight, weight_uom_id,
                         hs_code, origin_country, is_manufactured,
                         brand, model, opening_qty, opening_cost,
                         is_active, notes)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, (
                        self.company_id, code, it["barcode"] or None,
                        it["name"], it["name_en"] or None, it["description"] or None,
                        category_id, it["item_type"], uom_id, purchase_uom_id, sale_uom_id,
                        it["cost"], it["price"], it["currency"],
                        it["is_taxable"], tax_id, it["default_tax_rate"],
                        it["min_stock"], it["max_stock"], it["reorder_level"],
                        it["has_serial"], it["track_inventory"], it["valuation_method"],
                        inv_acc_id, cogs_acc_id, sales_acc_id,
                        supplier_id, it["weight"], weight_uom_id,
                        it["hs_code"] or None, it["origin_country"] or None,
                        it["is_manufactured"],
                        it["brand"] or None, it["model"] or None,
                        it["opening_qty"], it["opening_cost"],
                        it["is_active"], it["notes"] or None,
                    ))
                    new_id = cur.lastrowid
                    stats["created"] += 1

                    # إنشاء warehouse_stock = 0 لكل مخزن نشط
                    for w in self.active_warehouses:
                        cur.execute("""
                            INSERT OR IGNORE INTO warehouse_stock
                            (company_id, warehouse_id, item_id, quantity, reserved_qty, available_qty)
                            VALUES (?,?,?,0,0,0)
                        """, (self.company_id, w["id"], new_id))

                    self.existing_items[code] = new_id

            conn.commit()
            return stats

        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _resolve_duplicate(self, code):
        if self.dup_apply_all and self.dup_choice:
            return self.dup_choice

        dlg = tk.Toplevel(self)
        dlg.title("صنف موجود مسبقاً")
        dlg.geometry("500x280")
        dlg.transient(self)
        dlg.grab_set()
        c = get_colors()
        dlg.configure(bg=c["bg"])

        tk.Label(
            dlg, text=f"⚠️ الصنف موجود مسبقاً: {code}",
            bg=c["bg"], fg="orange",
            font=("Arial", 13, "bold"),
        ).pack(pady=15)

        tk.Label(dlg, text="ماذا تريد أن تفعل؟", bg=c["bg"], font=("Arial", 11)).pack(pady=5)

        result = {"action": "skip"}
        apply_all_var = tk.IntVar(value=0)
        tk.Checkbutton(
            dlg, text="تطبيق على الكل (الأصناف المتبقية)",
            variable=apply_all_var, bg=c["bg"],
        ).pack(pady=10)

        def choose(action):
            result["action"] = action
            if apply_all_var.get():
                self.dup_choice = action
                self.dup_apply_all = True
            dlg.destroy()

        btn = tk.Frame(dlg, bg=c["bg"])
        btn.pack(pady=20)
        make_button(btn, "🔄 تحديث", lambda: choose("update"), "success", 14).pack(side="right", padx=5)
        make_button(btn, "⏭️ تخطي", lambda: choose("skip"), "warning", 14).pack(side="right", padx=5)

        dlg.wait_window()
        return result["action"]


# ============================================================
# IMPORT REPORT DIALOG
# ============================================================
class ItemsImportReportDialog(tk.Toplevel):
    def __init__(self, parent, stats, backup_path, on_close):
        super().__init__(parent)
        self.on_close = on_close

        c = get_colors()
        self.title("تقرير استيراد الأصناف")
        self.geometry("700x550")
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        tk.Label(
            self, text="✅ تقرير استيراد الأصناف",
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 16, "bold"),
        ).pack(pady=15)

        stats_frame = tk.LabelFrame(
            self, text=" الإحصائيات ",
            bg=c["bg"], fg=c["primary"],
            padx=15, pady=15,
        )
        stats_frame.pack(fill="x", padx=20, pady=10)

        def add_row(label, value, color="black"):
            f = tk.Frame(stats_frame, bg=c["bg"])
            f.pack(fill="x", pady=2)
            tk.Label(f, text=f"{label}:", bg=c["bg"], font=("Arial", 11), width=25, anchor="e").pack(side="right", padx=5)
            tk.Label(f, text=str(value), bg=c["bg"], fg=color, font=("Arial", 11, "bold")).pack(side="right", padx=5)

        add_row("أصناف منشأة", stats["created"], "green")
        add_row("أصناف محدّثة", stats["updated"], "blue")
        add_row("أصناف متخطاة", stats["skipped"], "gray")

        if stats.get("errors"):
            err_frame = tk.LabelFrame(
                self, text=f" ⚠️ أخطاء ({len(stats['errors'])}) ",
                bg=c["bg"], fg="red", padx=10, pady=10,
            )
            err_frame.pack(fill="both", expand=True, padx=20, pady=10)
            err_text = tk.Text(err_frame, height=6, width=70, bg="#FFF3CD", fg="#856404")
            err_text.pack(fill="both", expand=True, padx=5, pady=5)
            for err in stats["errors"][:20]:
                err_text.insert("end", f"• {err}\n")
            err_text.config(state="disabled")

        backup_frame = tk.Frame(self, bg="#E8F5E9")
        backup_frame.pack(fill="x", padx=20, pady=10)
        tk.Label(
            backup_frame, text="📁 نسخة احتياطية:",
            bg="#E8F5E9", fg="#2E7D32",
            font=("Arial", 10, "bold"),
        ).pack(anchor="e", padx=10, pady=(8, 2))
        tk.Label(
            backup_frame, text=os.path.basename(backup_path),
            bg="#E8F5E9", fg="#1B5E20",
            font=("Consolas", 9),
        ).pack(anchor="e", padx=10, pady=(0, 8))

        make_button(self, "✅ إغلاق", self._close, "success", 18).pack(pady=15)

    def _close(self):
        self.destroy()
        if self.on_close:
            self.on_close()