# -*- coding: utf-8 -*-
"""موديول المبيعات (v4.1 — إزالة العنوان المكرر)"""
import tkinter as tk
from tkinter import ttk
from core.ui_helpers import get_colors, enable_tab_drag_drop


class SalesModule:
    def __init__(self, app):
        self.app = app

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        c = get_colors()

        # العنوان الرئيسي مرة واحدة
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="💰 المبيعات", bg=c["primary"], fg="white",
                 font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tabs = [
            ("📝 أوامر البيع", "modules.sales_orders", "SalesOrdersModule"),
            ("📄 أذون التسليم", "modules.receipt_notes", "ReceiptNotesModule"),
            ("🧾 الفواتير", "modules.sales_invoices", "SalesInvoicesModule"),
            ("💵 التحصيلات", "modules.collections", "CollectionsModule"),
            ("🔄 مرتجعات البيع", "modules.sales_returns", "SalesReturnsModule"),
            ("📊 تقارير العملاء", "modules.sales_reports", "SalesReportsModule"),
        ]

        for title, mod_path, cls_name in tabs:
            tab = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab, text=title)
            try:
                mod = __import__(mod_path, fromlist=[cls_name])
                cls = getattr(mod, cls_name)
                # نمرر parent للتاب (بدون إنشاء عنوان إضافي)
                cls(self.app).show(parent=tab)
            except Exception as e:
                tk.Label(tab, text=f"خطأ: {e}", bg=c["bg"], fg="red",
                         font=("Arial", 12)).pack(pady=50)

        enable_tab_drag_drop(notebook)