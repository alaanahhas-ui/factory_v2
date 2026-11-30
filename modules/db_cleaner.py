# -*- coding: utf-8 -*-
"""
Factory v3 — Database Cleaner (Safe Mode v3.0)
================================================
- وضع آمن: يحذف الحركات والبيانات التجريبية فقط.
- يحتفظ بالبيانات الرئيسية (Items, BOMs, Workcenters, Warehouses, COA).
- ترتيب الحذف: من الأبناء إلى الآباء.
"""
import os
import shutil
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn, DB_PATH
from core.ui_helpers import get_colors, make_button

# الجداول المحمية (لا يمكن مسحها إطلاقاً)
PROTECTED_TABLES = {
    "companies", "users", "user_roles", "user_role_assignments", 
    "settings", "schema_migrations", "sequences", "chart_of_accounts", 
    "account_mapping", "currencies", "currencies_rate", "periods", 
    "fiscal_years", "countries", "cities", "incoterms", "journals",
    # حماية إضافية للبيانات الرئيسية
    "items", "item_categories", "uoms", "warehouses", "boms", "bom_components", "bom_operations",
    "workcenters", "partners", "employees", "departments", "sections"
}

# تصنيف الجداول (مع مراعاة الترتيب)
TABLE_CATEGORIES = {
    "👥 الشركاء (بيانات تجريبية)": ["partners", "partner_bank_accounts", "partner_category_assignments", "partner_categories"],
    "📦 المخازن والأصناف (حركات فقط)": ["warehouse_stock", "stock_moves", "stock_valuation_layer", "item_serials", "inventory_transactions", "inventory_transaction_lines"],
    "💰 المبيعات": ["sales_invoices", "sales_invoice_lines", "sales_orders", "sales_order_lines", "receipt_notes", "receipt_note_lines", "collections", "sales_returns", "sales_return_lines", "pricelists", "pricelist_items"],
    "🛒 المشتريات": ["purchase_invoices", "purchase_invoice_lines", "purchase_orders", "purchase_order_lines", "purchase_receipts", "purchase_receipt_lines", "purchase_returns", "purchase_return_lines", "supplier_payments", "item_suppliers"],
    "🏭 الإنتاج (حركات فقط)": ["production_orders", "production_order_lines", "production_order_operations", "production_component_issues", "production_component_issue_lines", "production_finish_receipts", "production_finish_receipt_lines", "production_quality_checks", "work_order_timesheets"],
    "🏦 الخزينة والمحاسبة (حركات فقط)": ["banks", "cash_receipts", "cash_payments", "cash_transfers", "checks", "journal_entries", "journal_lines", "analytic_accounts", "analytic_lines", "bank_statements", "bank_statement_lines"],
    "👥 الموارد البشرية": ["employees", "departments", "sections", "attendance", "leaves", "payroll", "loans", "hr_appraisals", "employee_expenses"],
    "🏗️ الأصول الثابتة": ["fixed_assets", "fixed_asset_categories", "depreciation_history", "asset_transfers", "asset_disposal", "asset_revaluations"],
    "🔧 الصيانة": ["maintenance_devices", "maintenance_requests", "maintenance_spare_parts", "maintenance_external_repairs", "maintenance_expenses", "maintenance_return_logs", "maintenance_preventive_schedules"]
}

class DBCleanerModule:
    def __init__(self, app):
        self.app = app
        self.checkboxes = {}
        self.all_db_tables = []

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame

        c = get_colors()
        header = tk.Frame(parent, bg="#c0392b", height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="🧹 إعادة ضبط المصنع (مسح البيانات الآمن)", bg="#c0392b", fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        body = tk.Frame(parent, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=20, pady=10)

        warning_frame = tk.LabelFrame(body, text=" ⚠️ تحذير هام ", bg="#FFF3CD", fg="#856404", font=("Arial", 11, "bold"), padx=15, pady=10)
        warning_frame.pack(fill="x", pady=10)
        tk.Label(warning_frame, text="سيتم مسح البيانات المحددة نهائياً (مع أخذ نسخة احتياطية تلقائية).\nالبيانات الرئيسية (Items, BOMs, Workcenters, Warehouses) محمية ولا يمكن مسحها من هنا.", bg="#FFF3CD", fg="#856404", font=("Arial", 10), justify="right").pack(anchor="e")

        btn_bar = tk.Frame(body, bg=c["bg"])
        btn_bar.pack(fill="x", pady=5)
        make_button(btn_bar, "🗑️ مسح الأرصدة فقط", self._clear_balances_only, "warning", 20).pack(side="left", padx=5)
        make_button(btn_bar, "☑️ تحديد الكل", self._select_all, "danger", 15).pack(side="right", padx=5)
        make_button(btn_bar, "☐ إلغاء التحديد", self._clear_all, "warning", 15).pack(side="right", padx=5)
        make_button(btn_bar, "🧹 مسح المحدد (آمن)", self._execute_cleanup, "danger", 20).pack(side="left", padx=5)

        # Canvas للتمرير
        tree_frame = tk.Frame(body, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, pady=5)
        canvas = tk.Canvas(tree_frame, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y"); canvas.pack(side="left", fill="both", expand=True)

        self.inner = tk.Frame(canvas, bg=c["bg"])
        inner_id = canvas.create_window((0, 0), window=self.inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        self._load_tables()
        self._build_ui()

    def _load_tables(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        self.all_db_tables = [r["name"] for r in cur.fetchall()]
        conn.close()

    def _build_ui(self):
        c = get_colors()
        categorized_tables = set()
        for cat_tables in TABLE_CATEGORIES.values():
            categorized_tables.update(cat_tables)

        uncategorized = [t for t in self.all_db_tables if t not in categorized_tables and t not in PROTECTED_TABLES]
        
        categories_to_render = dict(TABLE_CATEGORIES)
        if uncategorized:
            categories_to_render["📁 جداول أخرى"] = uncategorized

        for category, tables in categories_to_render.items():
            valid_tables = [t for t in tables if t in self.all_db_tables and t not in PROTECTED_TABLES]
            if not valid_tables: continue

            cat_frame = tk.LabelFrame(self.inner, text=f" {category} ", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"), padx=10, pady=5)
            cat_frame.pack(fill="x", pady=5, padx=5)

            self.checkboxes[category] = {}
            
            for i, table in enumerate(valid_tables):
                var = tk.IntVar(value=0)
                self.checkboxes[category][table] = var
                cb = tk.Checkbutton(cat_frame, text=table, variable=var, bg=c["bg"], anchor="e", font=("Consolas", 9))
                cb.grid(row=i//2, column=1-(i%2), sticky="e", padx=20, pady=2)

    def _select_all(self):
        for cat in self.checkboxes.values():
            for var in cat.values():
                var.set(1)

    def _clear_all(self):
        for cat in self.checkboxes.values():
            for var in cat.values():
                var.set(0)

    def _clear_balances_only(self):
        """مسح الأرصدة فقط دون مسح البيانات الأخرى"""
        if not messagebox.askyesno("تأكيد", "هل أنت متأكد من مسح جميع الأرصدة الحالية؟\nهذا سيصفر warehouse_stock و items.stock إلى 0.", parent=self.app):
            return
        
        # Backup
        backup_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backup", "db")
        os.makedirs(backup_dir, exist_ok=True)
        backup_path = os.path.join(backup_dir, f"clear_balances_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db")
        try:
            shutil.copy2(DB_PATH, backup_path)
        except Exception as e:
            return messagebox.showerror("خطأ", f"فشل النسخة الاحتياطية: {e}", parent=self.app)
        
        conn = get_conn(); cur = conn.cursor()
        try:
            # 1. مسح أرصدة المخازن
            cur.execute("DELETE FROM warehouse_stock")
            warehouse_deleted = cur.rowcount
            
            # 2. تصفير الرصيد الإجمالي لكل صنف
            cur.execute("UPDATE items SET stock = 0")
            items_updated = cur.rowcount
            
            conn.commit()
            
            msg = f"✅ تم مسح الأرصدة بنجاح!\n\n"
            msg += f"📦 مسح {warehouse_deleted} سجل من warehouse_stock\n"
            msg += f"📝 تحديث {items_updated} صنف لتكون stock = 0\n"
            msg += f"📁 النسخة الاحتياطية:\n{backup_path}"
            messagebox.showinfo("نجاح", msg, parent=self.app)
            
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", f"فشل مسح الأرصدة: {e}", parent=self.app)
        finally:
            conn.close()

    def _execute_cleanup(self):
        selected = []
        for cat in self.checkboxes.values():
            for table, var in cat.items():
                if var.get() == 1:
                    selected.append(table)

        if not selected:
            return messagebox.showwarning("تنبيه", "لم تحدد أي جدول للمسح", parent=self.app)

        if not messagebox.askyesno("تأكيد نهائي", f"أنت على وشك مسح البيانات من {len(selected)} جدول نهائياً.\nهل أنت متأكد؟", parent=self.app):
            return

        # Backup
        backup_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backup", "db")
        os.makedirs(backup_dir, exist_ok=True)
        backup_path = os.path.join(backup_dir, f"reset_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db")
        try:
            shutil.copy2(DB_PATH, backup_path)
        except Exception as e:
            return messagebox.showerror("خطأ", f"فشل النسخة الاحتياطية: {e}", parent=self.app)

        # Delete
        conn = get_conn(); cur = conn.cursor()
        deleted_counts = {}
        try:
            cur.execute("PRAGMA foreign_keys = OFF")
            for table in selected:
                try:
                    cur.execute(f"SELECT COUNT(*) AS cnt FROM {table}")
                    cnt = cur.fetchone()["cnt"]
                    if cnt > 0:
                        cur.execute(f"DELETE FROM {table}")
                        deleted_counts[table] = cnt
                except Exception: pass
            
            try: cur.execute("UPDATE sequences SET next_number = 1")
            except: pass
                
            # إعادة حساب items.stock بعد مسح warehouse_stock
            try:
                cur.execute("""
                    UPDATE items 
                    SET stock = COALESCE((
                        SELECT SUM(quantity) 
                        FROM warehouse_stock 
                        WHERE warehouse_stock.item_id = items.id 
                        AND warehouse_stock.company_id = items.company_id
                    ), 0)
                    WHERE company_id = ?
                """, (self.company_id,))
            except Exception as e:
                print(f"[DB_CLEANER] Warning: Failed to recalculate items.stock: {e}")
                
            conn.commit()
            cur.execute("PRAGMA foreign_keys = ON")
        except Exception as e:
            conn.rollback(); return messagebox.showerror("خطأ", f"فشل التنظيف: {e}", parent=self.app)
        finally: conn.close()

        total = sum(deleted_counts.values())
        msg = f"✅ تم المسح بنجاح!\n\nإجمالي السجلات المحذوفة: {total:,}\n📁 النسخة الاحتياطية:\n{backup_path}"
        messagebox.showinfo("نجاح", msg, parent=self.app)
        
        self.checkboxes.clear()
        for w in self.inner.winfo_children(): w.destroy()
        self._build_ui()