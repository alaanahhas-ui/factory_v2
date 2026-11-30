# -*- coding: utf-8 -*-
"""
Factory v3 — Reports Center (v7.0 — Professional + Filters)
=============================================================
- تقارير إجمالية وتفصيلية.
- فلاتر متقدمة (تواريخ، عملاء، أصناف).
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, setup_dynamic_window
from printing.report_base import export_tree_to_pdf, export_tree_to_excel
from core.widgets.searchable_combo import SearchableCombobox

class ReportsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)
        self.content_frame = None
        self._partner_map = {}
        self._item_map = {}

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="📊 مركز التقارير", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        nav_frame = tk.Frame(parent, bg=c["bg"], height=40)
        nav_frame.pack(fill="x", padx=10, pady=5)

        make_button(nav_frame, "📚 تقارير v2 (شاملة)",
                    lambda: self._show_reports_v2(parent), "danger").pack(side="right", padx=5)
        make_button(nav_frame, "📈 تقارير المبيعات", lambda: self._show_sales_reports(parent), "primary").pack(side="right", padx=5)
        make_button(nav_frame, "📊 تقارير المبيعات المتقدمة", lambda: self._show_advanced_sales_reports(parent), "success").pack(side="right", padx=5)
        make_button(nav_frame, "📉 تقارير المشتريات", lambda: self._show_purchase_reports(parent), "info").pack(side="right", padx=5)
        make_button(nav_frame, "📦 تقارير المخزون", lambda: self._show_inventory_reports(parent), "warning").pack(side="right", padx=5)
        make_button(nav_frame, "🎨 مصمم التقارير", lambda: self._show_designer(parent), "danger").pack(side="right", padx=5)

        self.content_frame = tk.Frame(parent, bg=c["bg"])
        self.content_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self._show_sales_reports(parent)

    def _show_reports_v2(self, parent):
        """Extended reports package (18 reports across all modules)."""
        self._clear_content()
        try:
            from modules.reports_v2 import show_all
            show_all(self.content_frame, self.app, self.company_id)
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ",
                f"تعذر فتح تقارير v2:\n{e}",
                parent=self.app,
            )

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._partner_map = {"الكل": None}
        for r in cur.fetchall(): self._partner_map[r["name"]] = r["id"]
        
        cur.execute("SELECT id, name FROM items WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._item_map = {"الكل": None}
        for r in cur.fetchall(): self._item_map[r["name"]] = r["id"]
        conn.close()

    # ============================================================
    # 1. Sales Reports
    # ============================================================
    def _show_designer(self, parent):
        """فتح مصمم التقارير"""
        self._clear_content()
        try:
            from modules.reports_designer import ReportsDesignerModule
            mod = ReportsDesignerModule(self.app)
            mod.show(parent=self.content_frame)
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ",
                f"تعذر فتح مصمم التقارير:\n{e}",
                parent=self.app
            )

    def _show_advanced_sales_reports(self, parent):
        """فتح الموديول المتقدم لتقارير المبيعات (6 تبويبات)"""
        self._clear_content()
        try:
            from modules.sales_reports import SalesReportsModule
            # نبني الموديول داخل content_frame
            mod = SalesReportsModule(self.app)
            mod.show(parent=self.content_frame)
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ",
                f"تعذر فتح تقارير المبيعات المتقدمة:\n{e}",
                parent=self.app
            )

    def _show_sales_reports(self, parent):
        self._clear_content()
        self._load_lookups()
        c = get_colors()

        # --- فلاتر ---
        filter_frame = tk.LabelFrame(self.content_frame, text=" الفلاتر ", bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        filter_frame.pack(fill="x", pady=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.sales_from = tk.StringVar(value=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.sales_from, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.sales_to = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.sales_to, width=12).pack(side="right", padx=5)
        
        tk.Label(filter_frame, text="العميل:", bg=c["bg"]).pack(side="right", padx=5)
        self.sales_cust = ttk.Combobox(filter_frame, values=list(self._partner_map.keys()), state="readonly", width=20)
        self.sales_cust.set("الكل")
        self.sales_cust.pack(side="right", padx=5)

        tk.Label(filter_frame, text="الصنف:", bg=c["bg"]).pack(side="right", padx=5)
        self.sales_item = ttk.Combobox(filter_frame, values=list(self._item_map.keys()), state="readonly", width=20)
        self.sales_item.set("الكل")
        self.sales_item.pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._load_sales_report, "primary").pack(side="left", padx=5)

        # --- التبويبات (إجمالي / تفصيلي) ---
        nb = ttk.Notebook(self.content_frame)
        nb.pack(fill="both", expand=True, pady=5)

        tab_summary = tk.Frame(nb, bg=c["bg"]); nb.add(tab_summary, text="📊 إجمالي الفواتير")
        tab_detail = tk.Frame(nb, bg=c["bg"]); nb.add(tab_detail, text="📋 تفاصيل الأصناف")

        # Tree 1: Summary
        cols1 = ("رقم الفاتورة", "التاريخ", "العميل", "الإجمالي", "المدفوع", "المتبقي", "الحالة")
        self.sales_tree_sum = make_tree(tab_summary, cols1, [120, 100, 200, 120, 120, 120, 100], 15)
        self.sales_tree_sum.pack(fill="both", expand=True, side="right")
        make_button(tab_summary, "🖨️ طباعة الإجمالي", lambda: export_tree_to_pdf(self.sales_tree_sum, "تقرير المبيعات الإجمالي", "sales_sum", self.company_id), "success").pack(pady=5)

        # Tree 2: Detail
        cols2 = ("رقم الفاتورة", "التاريخ", "العميل", "الصنف", "الكمية", "السعر", "الإجمالي")
        self.sales_tree_det = make_tree(tab_detail, cols2, [120, 100, 150, 200, 80, 100, 120], 15)
        self.sales_tree_det.pack(fill="both", expand=True, side="right")
        make_button(tab_detail, "🖨️ طباعة التفصيلي", lambda: export_tree_to_pdf(self.sales_tree_det, "تقرير المبيعات التفصيلي", "sales_det", self.company_id), "success").pack(pady=5)

        self._load_sales_report()

    def _load_sales_report(self):
        # 1. تحميل الإجمالي
        for r in self.sales_tree_sum.get_children(): self.sales_tree_sum.delete(r)
        conn = get_conn(); cur = conn.cursor()
        
        sql_sum = """
            SELECT si.id, si.invoice_no, si.invoice_date, p.name AS customer, 
                   si.total_after_tax, si.paid_amount, si.remaining_amount, si.status
            FROM sales_invoices si
            LEFT JOIN partners p ON si.partner_id = p.id
            WHERE si.company_id=? AND si.status='posted' AND si.invoice_date BETWEEN ? AND ?
        """
        params_sum = [self.company_id, self.sales_from.get(), self.sales_to.get()]
        
        if self.sales_cust.get() != "الكل":
            sql_sum += " AND si.partner_id = ?"
            params_sum.append(self._partner_map[self.sales_cust.get()])
            
        sql_sum += " ORDER BY si.invoice_date DESC"
        cur.execute(sql_sum, params_sum)
        
        for row in cur.fetchall():
            self.sales_tree_sum.insert("", "end", values=(
                row["invoice_no"], row["invoice_date"], row["customer"] or "-",
                f"{row['total_after_tax']:,.2f}", f"{row['paid_amount']:,.2f}", f"{row['remaining_amount']:,.2f}", "مرحّلة"
            ))

        # 2. تحميل التفصيلي
        for r in self.sales_tree_det.get_children(): self.sales_tree_det.delete(r)
        sql_det = """
            SELECT si.invoice_no, si.invoice_date, p.name AS customer, 
                   i.name AS item_name, sil.quantity, sil.unit_price, sil.total_amount
            FROM sales_invoice_lines sil
            JOIN sales_invoices si ON sil.invoice_id = si.id
            LEFT JOIN partners p ON si.partner_id = p.id
            JOIN items i ON sil.item_id = i.id
            WHERE si.company_id=? AND si.status='posted' AND si.invoice_date BETWEEN ? AND ?
        """
        params_det = [self.company_id, self.sales_from.get(), self.sales_to.get()]
        
        if self.sales_cust.get() != "الكل":
            sql_det += " AND si.partner_id = ?"
            params_det.append(self._partner_map[self.sales_cust.get()])
            
        if self.sales_item.get() != "الكل":
            sql_det += " AND sil.item_id = ?"
            params_det.append(self._item_map[self.sales_item.get()])
            
        sql_det += " ORDER BY si.invoice_date DESC"
        cur.execute(sql_det, params_det)
        
        for row in cur.fetchall():
            self.sales_tree_det.insert("", "end", values=(
                row["invoice_no"], row["invoice_date"], row["customer"] or "-",
                row["item_name"], f"{row['quantity']:,.2f}", f"{row['unit_price']:,.2f}", f"{row['total_amount']:,.2f}"
            ))
        conn.close()

    # ============================================================
    # 2. Purchase Reports (نفس المنطق)
    # ============================================================
    def _show_purchase_reports(self, parent):
        self._clear_content()
        self._load_lookups()
        c = get_colors()

        filter_frame = tk.LabelFrame(self.content_frame, text=" الفلاتر ", bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        filter_frame.pack(fill="x", pady=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.pur_from = tk.StringVar(value=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.pur_from, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.pur_to = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.pur_to, width=12).pack(side="right", padx=5)
        
        tk.Label(filter_frame, text="المورد:", bg=c["bg"]).pack(side="right", padx=5)
        self.pur_supp = ttk.Combobox(filter_frame, values=list(self._partner_map.keys()), state="readonly", width=20)
        self.pur_supp.set("الكل")
        self.pur_supp.pack(side="right", padx=5)

        tk.Label(filter_frame, text="الصنف:", bg=c["bg"]).pack(side="right", padx=5)
        self.pur_item = ttk.Combobox(filter_frame, values=list(self._item_map.keys()), state="readonly", width=20)
        self.pur_item.set("الكل")
        self.pur_item.pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._load_purchase_report, "primary").pack(side="left", padx=5)

        nb = ttk.Notebook(self.content_frame)
        nb.pack(fill="both", expand=True, pady=5)

        tab_summary = tk.Frame(nb, bg=c["bg"]); nb.add(tab_summary, text="📊 إجمالي الفواتير")
        tab_detail = tk.Frame(nb, bg=c["bg"]); nb.add(tab_detail, text="📋 تفاصيل الأصناف")

        cols1 = ("رقم الفاتورة", "التاريخ", "المورد", "الإجمالي", "المدفوع", "المتبقي", "الحالة")
        self.pur_tree_sum = make_tree(tab_summary, cols1, [120, 100, 200, 120, 120, 120, 100], 15)
        self.pur_tree_sum.pack(fill="both", expand=True, side="right")
        make_button(tab_summary, "🖨️ طباعة الإجمالي", lambda: export_tree_to_pdf(self.pur_tree_sum, "تقرير المشتريات الإجمالي", "pur_sum", self.company_id), "success").pack(pady=5)

        cols2 = ("رقم الفاتورة", "التاريخ", "المورد", "الصنف", "الكمية", "السعر", "الإجمالي")
        self.pur_tree_det = make_tree(tab_detail, cols2, [120, 100, 150, 200, 80, 100, 120], 15)
        self.pur_tree_det.pack(fill="both", expand=True, side="right")
        make_button(tab_detail, "🖨️ طباعة التفصيلي", lambda: export_tree_to_pdf(self.pur_tree_det, "تقرير المشتريات التفصيلي", "pur_det", self.company_id), "success").pack(pady=5)

        self._load_purchase_report()

    def _load_purchase_report(self):
        for r in self.pur_tree_sum.get_children(): self.pur_tree_sum.delete(r)
        conn = get_conn(); cur = conn.cursor()
        
        sql_sum = """
            SELECT pi.invoice_no, pi.invoice_date, p.name AS supplier, 
                   pi.total_amount, pi.paid_amount, pi.residual_amount, pi.status
            FROM purchase_invoices pi
            LEFT JOIN partners p ON pi.partner_id = p.id
            WHERE pi.company_id=? AND pi.status='posted' AND pi.invoice_date BETWEEN ? AND ?
        """
        params_sum = [self.company_id, self.pur_from.get(), self.pur_to.get()]
        
        if self.pur_supp.get() != "الكل":
            sql_sum += " AND pi.partner_id = ?"
            params_sum.append(self._partner_map[self.pur_supp.get()])
            
        sql_sum += " ORDER BY pi.invoice_date DESC"
        cur.execute(sql_sum, params_sum)
        
        for row in cur.fetchall():
            self.pur_tree_sum.insert("", "end", values=(
                row["invoice_no"], row["invoice_date"], row["supplier"] or "-",
                f"{row['total_amount']:,.2f}", f"{row['paid_amount']:,.2f}", f"{row['residual_amount']:,.2f}", "مرحّلة"
            ))

        for r in self.pur_tree_det.get_children(): self.pur_tree_det.delete(r)
        sql_det = """
            SELECT pi.invoice_no, pi.invoice_date, p.name AS supplier, 
                   i.name AS item_name, pil.quantity, pil.unit_price, pil.total_amount
            FROM purchase_invoice_lines pil
            JOIN purchase_invoices pi ON pil.invoice_id = pi.id
            LEFT JOIN partners p ON pi.partner_id = p.id
            JOIN items i ON pil.item_id = i.id
            WHERE pi.company_id=? AND pi.status='posted' AND pi.invoice_date BETWEEN ? AND ?
        """
        params_det = [self.company_id, self.pur_from.get(), self.pur_to.get()]
        
        if self.pur_supp.get() != "الكل":
            sql_det += " AND pi.partner_id = ?"
            params_det.append(self._partner_map[self.pur_supp.get()])
            
        if self.pur_item.get() != "الكل":
            sql_det += " AND pil.item_id = ?"
            params_det.append(self._item_map[self.pur_item.get()])
            
        sql_det += " ORDER BY pi.invoice_date DESC"
        cur.execute(sql_det, params_det)
        
        for row in cur.fetchall():
            self.pur_tree_det.insert("", "end", values=(
                row["invoice_no"], row["invoice_date"], row["supplier"] or "-",
                row["item_name"], f"{row['quantity']:,.2f}", f"{row['unit_price']:,.2f}", f"{row['total_amount']:,.2f}"
            ))
        conn.close()

    # ============================================================
    # 3. Inventory Reports (نفس المنطق)
    # ============================================================
    def _show_inventory_reports(self, parent):
        self._clear_content()
        self._load_lookups()
        c = get_colors()

        filter_frame = tk.LabelFrame(self.content_frame, text=" الفلاتر ", bg=c["bg"], fg=c["primary"], padx=10, pady=5)
        filter_frame.pack(fill="x", pady=5)

        tk.Label(filter_frame, text="التصنيف:", bg=c["bg"]).pack(side="right", padx=5)
        self.inv_cat = ttk.Combobox(filter_frame, values=["الكل", "منتج تام", "مادة خام"], state="readonly", width=20)
        self.inv_cat.set("الكل")
        self.inv_cat.pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._load_inventory_report, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة", lambda: export_tree_to_pdf(self.inv_tree, "تقرير المخزون", "inv_report", self.company_id), "success").pack(side="left", padx=5)

        cols = ("الكود", "اسم الصنف", "التصنيف", "المخزون الحالي", "الحد الأدنى", "التكلفة", "قيمة المخزون")
        self.inv_tree = make_tree(self.content_frame, cols, [100, 250, 150, 120, 120, 120, 150], 20)
        self.inv_tree.pack(fill="both", expand=True)

        self._load_inventory_report()

    def _load_inventory_report(self):
        for r in self.inv_tree.get_children(): self.inv_tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        
        sql = """
            SELECT i.code, i.name, c.name AS category, i.stock, i.min_stock, i.cost,
                   (i.stock * i.cost) AS stock_value
            FROM items i
            LEFT JOIN item_categories c ON i.category_id = c.id
            WHERE i.company_id=? AND i.is_deleted=0
        """
        params = [self.company_id]
        
        # التعديل هنا: البحث بنوع الصنف (item_type) بدلاً من اسم التصنيف
        selected_cat = self.inv_cat.get()
        if selected_cat == "منتج تام":
            sql += " AND i.item_type = 'finished'"
        elif selected_cat == "مادة خام":
            sql += " AND i.item_type = 'raw'"
            
        sql += " ORDER BY i.code"
        cur.execute(sql, params)
        
        for row in cur.fetchall():
            self.inv_tree.insert("", "end", values=(
                row["code"], row["name"], row["category"] or "-",
                f"{row['stock']:,.2f}", f"{row['min_stock']:,.2f}", f"{row['cost']:,.2f}", f"{row['stock_value']:,.2f}"
            ))
        conn.close()

    def _clear_content(self):
        for w in self.content_frame.winfo_children():
            w.destroy()