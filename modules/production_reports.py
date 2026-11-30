# -*- coding: utf-8 -*-
"""
Factory v3 — Production Reports Module (v1.0)
===============================================
- أوامر الإنتاج
- استهلاك المواد الخام
- التكلفة الفعلية vs المعيارية
- كفاءة خطوط الإنتاج
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree
from printing.pdf_base import (
    build_document, get_company_info, get_letterhead, fmt_num, fmt_date
)
from printing.report_base import export_tree_to_excel


class ProductionReportsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="🏭 تقارير الإنتاج",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_orders = tk.Frame(notebook, bg=c["bg"])
        tab_materials = tk.Frame(notebook, bg=c["bg"])
        tab_cost = tk.Frame(notebook, bg=c["bg"])
        tab_efficiency = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_orders, text="📋 أوامر الإنتاج")
        notebook.add(tab_materials, text="📦 استهلاك المواد")
        notebook.add(tab_cost, text="💰 التكلفة (فعلي vs معياري)")
        notebook.add(tab_efficiency, text="📊 كفاءة الإنتاج")

        ProductionOrdersTab(self.app, self.company_id, tab_orders).build()
        RawMaterialsTab(self.app, self.company_id, tab_materials).build()
        CostVarianceTab(self.app, self.company_id, tab_cost).build()
        EfficiencyTab(self.app, self.company_id, tab_efficiency).build()


# ============================================================
# 1. أوامر الإنتاج
# ============================================================
class ProductionOrdersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="الحالة:", bg=c["bg"]).pack(side="right", padx=5)
        self.status_var = tk.StringVar(value="الكل")
        ttk.Combobox(
            filter_frame, textvariable=self.status_var,
            values=["الكل", "draft", "in_progress", "completed", "cancelled"],
            state="readonly", width=15
        ).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("رقم الأمر", "التاريخ", "المنتج", "الكمية",
                "المخزن", "الحالة", "التكلفة الفعلية")
        self.tree = make_tree(
            self.parent, cols, [120, 100, 200, 90, 130, 100, 130], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد الأوامر: 0 | إجمالي التكلفة: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            sql = """
                SELECT po.order_no, po.order_date,
                       COALESCE(i.name, '-') AS product_name,
                       po.quantity, po.status,
                       COALESCE(w.name, '-') AS warehouse_name,
                       COALESCE(po.total_cost, 0) AS total_cost
                FROM production_orders po
                LEFT JOIN items i ON po.product_id = i.id
                LEFT JOIN warehouses w ON po.warehouse_id = w.id
                WHERE po.company_id = ?
                  AND po.order_date BETWEEN ? AND ?
            """
            params = [self.company_id, self.from_var.get(), self.to_var.get()]

            if self.status_var.get() != "الكل":
                sql += " AND po.status = ?"
                params.append(self.status_var.get())

            sql += " ORDER BY po.order_date DESC"

            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            total_cost = 0
            status_map = {
                "draft": "📝 مسودة", "in_progress": "⚙️ قيد التنفيذ",
                "completed": "✅ مكتمل", "cancelled": "❌ ملغى"
            }

            for row in rows:
                cost = float(row["total_cost"] or 0)
                total_cost += cost

                self.tree.insert("", "end", values=(
                    row["order_no"], row["order_date"],
                    row["product_name"], f"{float(row['quantity'] or 0):,.2f}",
                    row["warehouse_name"],
                    status_map.get(row["status"], row["status"]),
                    f"{cost:,.2f}"
                ))

                self._rows_data.append({
                    "order_no": row["order_no"],
                    "order_date": row["order_date"],
                    "product_name": row["product_name"],
                    "quantity": float(row["quantity"] or 0),
                    "warehouse_name": row["warehouse_name"],
                    "status": status_map.get(row["status"], row["status"]),
                    "total_cost": cost,
                })

            self.summary_label.config(
                text=f"عدد الأوامر: {len(self._rows_data)} | "
                     f"إجمالي التكلفة: {total_cost:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "production_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "order_no": r["order_no"],
                    "order_date": r["order_date"],
                    "product_name": r["product_name"],
                    "quantity": fmt_num(r["quantity"]),
                    "warehouse": r["warehouse_name"],
                    "status": r["status"],
                    "total_cost": fmt_num(r["total_cost"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("order_no", "رقم الأمر", 15, "CENTER"),
                ("order_date", "التاريخ", 15, "CENTER"),
                ("product_name", "المنتج", 30, "RIGHT"),
                ("quantity", "الكمية", 15, "CENTER"),
                ("warehouse", "المخزن", 20, "RIGHT"),
                ("status", "الحالة", 15, "CENTER"),
                ("total_cost", "التكلفة", 18, "CENTER"),
            ]

            total_cost = sum(r["total_cost"] for r in self._rows_data)
            totals_data = [
                ("عدد الأوامر", len(self._rows_data), False),
                ("إجمالي التكلفة", total_cost, True),
            ]

            signatures = [
                "مدير الإنتاج",
                "مراقب الجودة",
                "المدير المالي",
            ]

            qr_data = f"PROD_ORDERS|COUNT:{len(self._rows_data)}|TOTAL:{fmt_num(total_cost)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير أوامر الإنتاج",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                    ("الحالة", self.status_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app
            )

    def _export_excel(self):
        export_tree_to_excel(self.tree, "أوامر الإنتاج", "production_orders")
# ============================================================
# 2. استهلاك المواد الخام
# ============================================================
class RawMaterialsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("كود المادة", "اسم المادة", "الوحدة",
                "الكمية المستهلكة", "التكلفة", "قيمة الاستهلاك")
        self.tree = make_tree(
            self.parent, cols, [120, 250, 100, 130, 100, 130], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي قيمة الاستهلاك: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            # استعلام لاستهلاك المواد الخام
            # نبحث عن stock_moves التي نوعها 'out' و reference_type = 'production_issue'
            cur.execute("""
                SELECT i.code, i.name,
                       COALESCE(u.name, '-') AS uom_name,
                       SUM(sm.quantity) AS total_qty,
                       COALESCE(i.cost, 0) AS unit_cost,
                       SUM(sm.quantity * COALESCE(i.cost, 0)) AS total_value
                FROM stock_moves sm
                LEFT JOIN items i ON sm.item_id = i.id
                LEFT JOIN uoms u ON i.uom_id = u.id
                WHERE sm.company_id = ?
                  AND sm.move_type = 'out'
                  AND sm.reference_type IN ('production_issue', 'production')
                  AND sm.move_date BETWEEN ? AND ?
                GROUP BY sm.item_id
                ORDER BY total_value DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))

            rows = cur.fetchall()
            conn.close()

            total_value = 0
            for idx, row in enumerate(rows, 1):
                qty = float(row["total_qty"] or 0)
                unit_cost = float(row["unit_cost"] or 0)
                value = float(row["total_value"] or 0)
                total_value += value

                self.tree.insert("", "end", values=(
                    row["code"], row["name"], row["uom_name"],
                    f"{qty:,.2f}", f"{unit_cost:,.2f}", f"{value:,.2f}"
                ))

                self._rows_data.append({
                    "code": row["code"],
                    "name": row["name"],
                    "uom": row["uom_name"],
                    "qty": qty,
                    "unit_cost": unit_cost,
                    "value": value,
                })

            self.summary_label.config(
                text=f"عدد المواد: {len(self._rows_data)} | "
                     f"إجمالي قيمة الاستهلاك: {total_value:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "production_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "code": r["code"],
                    "name": r["name"],
                    "uom": r["uom"],
                    "qty": fmt_num(r["qty"]),
                    "unit_cost": fmt_num(r["unit_cost"]),
                    "value": fmt_num(r["value"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("code", "كود المادة", 15, "CENTER"),
                ("name", "اسم المادة", 30, "RIGHT"),
                ("uom", "الوحدة", 12, "CENTER"),
                ("qty", "الكمية", 15, "CENTER"),
                ("unit_cost", "التكلفة", 15, "CENTER"),
                ("value", "قيمة الاستهلاك", 18, "CENTER"),
            ]

            total_value = sum(r["value"] for r in self._rows_data)
            totals_data = [
                ("إجمالي قيمة الاستهلاك", total_value, True),
            ]

            signatures = [
                "مدير الإنتاج",
                "أمين المخزن",
                "المدير المالي",
            ]

            qr_data = f"RAW_MAT|FROM:{self.from_var.get()}|TO:{self.to_var.get()}|TOTAL:{fmt_num(total_value)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير استهلاك المواد الخام",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                    ("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app
            )

    def _export_excel(self):
        export_tree_to_excel(self.tree, "استهلاك المواد الخام", "raw_materials")


# ============================================================
# 3. التكلفة (فعلي vs معياري)
# ============================================================
class CostVarianceTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("رقم الأمر", "المنتج", "الكمية",
                "التكلفة المعيارية", "التكلفة الفعلية", "الفرق", "الانحراف %")
        self.tree = make_tree(
            self.parent, cols, [120, 200, 90, 130, 130, 120, 100], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي الانحراف: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            # افتراض: production_orders يحتوي على total_cost (فعلي)
            # و standard_cost (معياري) أو نحسبه من BOM
            cur.execute("""
                SELECT po.order_no, i.name AS product_name,
                       po.quantity,
                       COALESCE(po.material_cost + po.labor_cost, 0) AS standard_cost,
                       COALESCE(po.total_cost, 0) AS actual_cost
                FROM production_orders po
                LEFT JOIN items i ON po.product_id = i.id
                WHERE po.company_id = ?
                  AND po.order_date BETWEEN ? AND ?
                  AND po.status = 'completed'
                ORDER BY po.order_date DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))

            rows = cur.fetchall()
            conn.close()

            total_variance = 0
            for idx, row in enumerate(rows, 1):
                std = float(row["standard_cost"] or 0)
                actual = float(row["actual_cost"] or 0)
                variance = actual - std
                variance_pct = (variance / std * 100) if std > 0 else 0
                total_variance += variance

                self.tree.insert("", "end", values=(
                    row["order_no"], row["product_name"],
                    f"{float(row['quantity'] or 0):,.2f}",
                    f"{std:,.2f}", f"{actual:,.2f}",
                    f"{variance:,.2f}", f"{variance_pct:+.2f}%"
                ))

                self._rows_data.append({
                    "order_no": row["order_no"],
                    "product_name": row["product_name"],
                    "quantity": float(row["quantity"] or 0),
                    "standard": std,
                    "actual": actual,
                    "variance": variance,
                    "variance_pct": variance_pct,
                })

            self.summary_label.config(
                text=f"عدد الأوامر: {len(self._rows_data)} | "
                     f"إجمالي الانحراف: {total_variance:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "production_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "order_no": r["order_no"],
                    "product_name": r["product_name"],
                    "quantity": fmt_num(r["quantity"]),
                    "standard": fmt_num(r["standard"]),
                    "actual": fmt_num(r["actual"]),
                    "variance": fmt_num(r["variance"]),
                    "variance_pct": f"{r['variance_pct']:+.2f}%",
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("order_no", "رقم الأمر", 15, "CENTER"),
                ("product_name", "المنتج", 30, "RIGHT"),
                ("quantity", "الكمية", 12, "CENTER"),
                ("standard", "معياري", 15, "CENTER"),
                ("actual", "فعلي", 15, "CENTER"),
                ("variance", "الفرق", 15, "CENTER"),
                ("variance_pct", "%", 12, "CENTER"),
            ]

            total_std = sum(r["standard"] for r in self._rows_data)
            total_actual = sum(r["actual"] for r in self._rows_data)
            total_variance = total_actual - total_std

            totals_data = [
                ("إجمالي المعياري", total_std, False),
                ("إجمالي الفعلي", total_actual, False),
                ("الانحراف الإجمالي", total_variance, True),
            ]

            signatures = [
                "مدير الإنتاج",
                "مراقب التكاليف",
                "المدير المالي",
            ]

            qr_data = f"COST_VAR|STD:{fmt_num(total_std)}|ACT:{fmt_num(total_actual)}|VAR:{fmt_num(total_variance)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير التكلفة (فعلي vs معياري)",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app
            )

    def _export_excel(self):
        export_tree_to_excel(self.tree, "التكلفة الفعلية vs المعيارية", "cost_variance")
# ============================================================
# 4. كفاءة الإنتاج
# ============================================================
class EfficiencyTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        # فلاتر
        filter_frame = tk.LabelFrame(
            self.parent, text=" الفلاتر ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        filter_frame.pack(fill="x", pady=5, padx=5)

        tk.Label(filter_frame, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(
            value=(datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("المنتج", "أوامر مكتملة", "أوامر ملغاة",
                "إجمالي الكمية", "متوسط التكلفة/وحدة", "نسبة الإنجاز")
        self.tree = make_tree(
            self.parent, cols, [250, 100, 100, 120, 130, 100], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="متوسط نسبة الإنجاز: 0%",
            bg=c["bg"], fg=c["success"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            # استعلام كفاءة الإنتاج (مجموعة حسب المنتج)
            cur.execute("""
                SELECT i.name AS product_name,
                       COUNT(CASE WHEN po.status = 'completed' THEN 1 END) AS completed_orders,
                       COUNT(CASE WHEN po.status = 'cancelled' THEN 1 END) AS cancelled_orders,
                       SUM(CASE WHEN po.status = 'completed' THEN po.quantity ELSE 0 END) AS total_qty,
                       CASE WHEN SUM(CASE WHEN po.status = 'completed' THEN po.quantity ELSE 0 END) > 0
                            THEN SUM(CASE WHEN po.status = 'completed' THEN po.total_cost ELSE 0 END) /
                                 SUM(CASE WHEN po.status = 'completed' THEN po.quantity ELSE 0 END)
                            ELSE 0
                       END AS avg_cost
                FROM production_orders po
                LEFT JOIN items i ON po.product_id = i.id
                WHERE po.company_id = ?
                  AND po.order_date BETWEEN ? AND ?
                GROUP BY po.product_id
                HAVING COUNT(*) > 0
                ORDER BY total_qty DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))

            rows = cur.fetchall()
            conn.close()

            total_efficiency = 0
            count = 0

            for idx, row in enumerate(rows, 1):
                completed = int(row["completed_orders"] or 0)
                cancelled = int(row["cancelled_orders"] or 0)
                total_orders = completed + cancelled
                efficiency = (completed / total_orders * 100) if total_orders > 0 else 0
                total_efficiency += efficiency
                count += 1

                qty = float(row["total_qty"] or 0)
                avg_cost = float(row["avg_cost"] or 0)

                self.tree.insert("", "end", values=(
                    row["product_name"], completed, cancelled,
                    f"{qty:,.2f}", f"{avg_cost:,.2f}",
                    f"{efficiency:.1f}%"
                ))

                self._rows_data.append({
                    "product_name": row["product_name"],
                    "completed": completed,
                    "cancelled": cancelled,
                    "total_qty": qty,
                    "avg_cost": avg_cost,
                    "efficiency": efficiency,
                })

            avg_efficiency = (total_efficiency / count) if count > 0 else 0
            self.summary_label.config(
                text=f"عدد المنتجات: {count} | متوسط نسبة الإنجاز: {avg_efficiency:.1f}%"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "production_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "product_name": r["product_name"],
                    "completed": r["completed"],
                    "cancelled": r["cancelled"],
                    "total_qty": fmt_num(r["total_qty"]),
                    "avg_cost": fmt_num(r["avg_cost"]),
                    "efficiency": f"{r['efficiency']:.1f}%",
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("product_name", "المنتج", 35, "RIGHT"),
                ("completed", "مكتملة", 12, "CENTER"),
                ("cancelled", "ملغاة", 12, "CENTER"),
                ("total_qty", "الكمية", 15, "CENTER"),
                ("avg_cost", "متوسط التكلفة", 18, "CENTER"),
                ("efficiency", "نسبة الإنجاز", 15, "CENTER"),
            ]

            total_efficiency = sum(r["efficiency"] for r in self._rows_data)
            avg_efficiency = (total_efficiency / len(self._rows_data)) if self._rows_data else 0
            totals_data = [
                ("متوسط نسبة الإنجاز", f"{avg_efficiency:.1f}%", True),
            ]

            signatures = [
                "مدير الإنتاج",
                "مراقب الجودة",
                "المدير المالي",
            ]

            qr_data = f"EFFICIENCY|AVG:{avg_efficiency:.1f}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير كفاءة الإنتاج",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=signatures,
                qr_data=qr_data,
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app
            )

    def _export_excel(self):
        export_tree_to_excel(self.tree, "كفاءة الإنتاج", "efficiency")