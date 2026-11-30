# -*- coding: utf-8 -*-
"""
Factory v3 — Inventory Reports Module (v1.0)
==============================================
- حركة صنف
- المخزون حسب المخزن
- الأصناف تحت الحد الأدنى
- الأصناف الراكدة
- الجرد
- التحويلات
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


class InventoryReportsModule:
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
            header, text="📦 تقارير المخازن",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_movement = tk.Frame(notebook, bg=c["bg"])
        tab_by_warehouse = tk.Frame(notebook, bg=c["bg"])
        tab_below_min = tk.Frame(notebook, bg=c["bg"])
        tab_idle = tk.Frame(notebook, bg=c["bg"])
        tab_stocktake = tk.Frame(notebook, bg=c["bg"])
        tab_transfers = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_movement, text="📈 حركة صنف")
        notebook.add(tab_by_warehouse, text="🏬 حسب المخزن")
        notebook.add(tab_below_min, text="⚠️ تحت الحد الأدنى")
        notebook.add(tab_idle, text="💤 أصناف راكدة")
        notebook.add(tab_stocktake, text="📋 الجرد")
        notebook.add(tab_transfers, text="🔄 التحويلات")

        ItemMovementTab(self.app, self.company_id, tab_movement).build()
        StockByWarehouseTab(self.app, self.company_id, tab_by_warehouse).build()
        BelowMinTab(self.app, self.company_id, tab_below_min).build()
        IdleItemsTab(self.app, self.company_id, tab_idle).build()
        StocktakeTab(self.app, self.company_id, tab_stocktake).build()
        TransfersTab(self.app, self.company_id, tab_transfers).build()


# ============================================================
# 1. حركة صنف
# ============================================================
class ItemMovementTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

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

        tk.Label(filter_frame, text="الصنف:", bg=c["bg"]).pack(side="right", padx=5)
        self.item_var = tk.StringVar(value="الكل")
        self.item_cb = ttk.Combobox(
            filter_frame, textvariable=self.item_var,
            values=[], state="readonly", width=30
        )
        self.item_cb.pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("التاريخ", "المستند", "النوع", "الصنف", "المخزن",
                "وارد", "صادر", "الرصيد")
        self.tree = make_tree(
            self.parent, cols, [100, 120, 120, 200, 140, 90, 90, 100], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent,
            text="إجمالي الوارد: 0.00 | إجمالي الصادر: 0.00 | الرصيد: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._load_items()
        self._refresh()

    def _load_items(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT code, name FROM items
                WHERE company_id=? AND is_deleted=0
                ORDER BY name
            """, (self.company_id,))
            items = ["الكل"] + [f"{r['code']} - {r['name']}" for r in cur.fetchall()]
            conn.close()
            self.item_cb["values"] = items
        except Exception:
            self.item_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            item_id = None
            if self.item_var.get() != "الكل":
                code = self.item_var.get().split(" - ")[0]
                cur.execute(
                    "SELECT id FROM items WHERE code=? AND company_id=?",
                    (code, self.company_id)
                )
                row = cur.fetchone()
                if row:
                    item_id = row["id"]

            sql = """
                SELECT sm.move_date, sm.reference_type, sm.move_type,
                       i.name AS item_name,
                       COALESCE(w.name, '-') AS warehouse_name,
                       CASE WHEN sm.move_type = 'in' THEN sm.quantity ELSE 0 END AS qty_in,
                       CASE WHEN sm.move_type = 'out' THEN sm.quantity ELSE 0 END AS qty_out,
                       sm.reference_id, sm.notes
                FROM stock_moves sm
                LEFT JOIN items i ON sm.item_id = i.id
                LEFT JOIN warehouses w ON sm.warehouse_id = w.id
                WHERE sm.company_id = ?
                  AND sm.move_date BETWEEN ? AND ?
            """
            params = [self.company_id, self.from_var.get(), self.to_var.get()]

            if item_id:
                sql += " AND sm.item_id = ?"
                params.append(item_id)

            sql += " ORDER BY sm.move_date, sm.id"

            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            total_in = 0
            total_out = 0
            balance = 0

            for row in rows:
                qty_in = float(row["qty_in"] or 0)
                qty_out = float(row["qty_out"] or 0)
                balance += qty_in - qty_out
                total_in += qty_in
                total_out += qty_out

                ref_type = row["reference_type"] or "manual"
                # [FIX] توحيد أسماء الحركات (تدعم القديم والجديد)
                type_map = {
                    # أسماء حديثة (التي نستخدمها الآن)
                    "purchase": "فاتورة مشتريات",
                    "purchase_invoice": "فاتورة مشتريات",      # الجديد
                    "purchase_receipt": "استلام مشتريات",       # الجديد
                    "sale": "فاتورة مبيعات",
                    "sales_invoice": "فاتورة مبيعات",           # الجديد
                    "receipt_note": "إذن تسليم",                # الجديد
                    "return": "مرتجع",
                    "sales_return": "مرتجع بيع",                # الجديد
                    "purchase_return": "مرتجع شراء",            # الجديد
                    "opening": "رصيد افتتاحي",
                    "opening_balance": "رصيد افتتاحي",          # الجديد
                    "adjust": "تسوية",
                    "adjustment": "تسوية",                      # الجديد
                    "transfer": "تحويل",
                    "component_issue": "صرف مكونات",
                    "production_finish": "استلام إنتاج",
                    "production_consume": "استهلاك إنتاج",
                    "maintenance": "صيانة",
                }
                doc_type = type_map.get(ref_type, ref_type)

                # عرض اسم الصنف + اسم المخزن
                self.tree.insert("", "end", values=(
                    row["move_date"], row["reference_id"] or "-",
                    doc_type, row["item_name"] or "-",
                    row["warehouse_name"],
                    f"{qty_in:,.2f}" if qty_in else "-",
                    f"{qty_out:,.2f}" if qty_out else "-",
                    f"{balance:,.2f}"
                ))

                self._rows_data.append({
                    "date": row["move_date"],
                    "doc_no": row["reference_id"] or "-",
                    "type": doc_type,
                    "item_name": row["item_name"] or "-",
                    "warehouse": row["warehouse_name"],
                    "qty_in": qty_in,
                    "qty_out": qty_out,
                    "balance": balance,
                })

            self.summary_label.config(
                text=f"إجمالي الوارد: {total_in:,.2f} | "
                     f"إجمالي الصادر: {total_out:,.2f} | "
                     f"الرصيد: {balance:,.2f}"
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
            letterhead = get_letterhead(self.company_id, "inventory_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"] or "-",
                    "doc_no": r["doc_no"],
                    "type": r["type"],
                    "warehouse": r["warehouse"],
                    "qty_in": fmt_num(r["qty_in"]) if r["qty_in"] else "-",
                    "qty_out": fmt_num(r["qty_out"]) if r["qty_out"] else "-",
                    "balance": fmt_num(r["balance"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("doc_no", "المستند", 20, "CENTER"),
                ("type", "النوع", 18, "CENTER"),
                ("warehouse", "المخزن", 22, "RIGHT"),
                ("qty_in", "وارد", 15, "CENTER"),
                ("qty_out", "صادر", 15, "CENTER"),
                ("balance", "الرصيد", 15, "CENTER"),
            ]

            header_fields = [
                ("الصنف", self.item_var.get()),
                ("من تاريخ", self.from_var.get()),
                ("إلى تاريخ", self.to_var.get()),
                ("تاريخ الطباعة", datetime.now().strftime("%Y-%m-%d %H:%M")),
            ]

            total_in = sum(r["qty_in"] for r in self._rows_data)
            total_out = sum(r["qty_out"] for r in self._rows_data)
            balance = total_in - total_out

            totals_data = [
                ("إجمالي الوارد", total_in, False),
                ("إجمالي الصادر", total_out, False),
                ("الرصيد النهائي", balance, True),
            ]

            signatures = [
                "أمين المخزن",
                "مراقب المخزون",
                "المدير المالي",
            ]

            qr_data = (
                f"ITEM:{self.item_var.get()}"
                f"|FROM:{self.from_var.get()}"
                f"|TO:{self.to_var.get()}"
                f"|BAL:{fmt_num(balance)}"
            )

            pdf_path = build_document(
                company_info=company_info,
                doc_title="حركة صنف",
                doc_header_fields=header_fields,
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
        export_tree_to_excel(self.tree, "حركة صنف", "item_movement")


# (باقي التابات في الجزء 2)
# ============================================================
# 2. المخزون حسب المخزن
# ============================================================
class StockByWarehouseTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="المخزن:", bg=c["bg"]).pack(side="right", padx=5)
        self.wh_var = tk.StringVar(value="الكل")
        self.wh_cb = ttk.Combobox(
            toolbar, textvariable=self.wh_var,
            values=[], state="readonly", width=25
        )
        self.wh_cb.pack(side="right", padx=5)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)
        make_button(toolbar, "📊 Excel", self._export_excel, "info").pack(side="left", padx=4)

        cols = ("#", "كود الصنف", "اسم الصنف", "المخزن",
                "الكمية", "التكلفة", "قيمة المخزون")
        self.tree = make_tree(
            self.parent, cols, [40, 120, 250, 150, 100, 100, 130], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.total_label = tk.Label(
            self.parent, text="إجمالي قيمة المخزون: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")
        )
        self.total_label.pack(pady=5)

        self._load_warehouses()
        self._refresh()

    def _load_warehouses(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT name FROM warehouses
                WHERE company_id=? AND is_deleted=0
                ORDER BY name
            """, (self.company_id,))
            warehouses = ["الكل"] + [r["name"] for r in cur.fetchall()]
            conn.close()
            self.wh_cb["values"] = warehouses
        except Exception:
            self.wh_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            warehouse_id = None
            if self.wh_var.get() != "الكل":
                cur.execute(
                    "SELECT id FROM warehouses WHERE name=? AND company_id=?",
                    (self.wh_var.get(), self.company_id)
                )
                row = cur.fetchone()
                if row:
                    warehouse_id = row["id"]

            # جلب الأرصدة من جدول warehouse_stock (إن وجد) أو من stock_moves
            sql = """
                SELECT i.code, i.name, w.name AS warehouse_name,
                       COALESCE(ws.quantity, 0) AS quantity,
                       COALESCE(i.cost, 0) AS cost,
                       COALESCE(ws.quantity, 0) * COALESCE(i.cost, 0) AS stock_value
                FROM items i
                LEFT JOIN warehouse_stock ws ON ws.item_id = i.id AND ws.company_id = i.company_id
                LEFT JOIN warehouses w ON ws.warehouse_id = w.id
                WHERE i.company_id = ? AND i.is_deleted = 0
            """
            params = [self.company_id]

            if warehouse_id:
                sql += " AND ws.warehouse_id = ?"
                params.append(warehouse_id)

            sql += " ORDER BY i.code"

            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            total_value = 0
            for idx, row in enumerate(rows, 1):
                qty = float(row["quantity"] or 0)
                cost = float(row["cost"] or 0)
                value = qty * cost
                total_value += value

                self.tree.insert("", "end", values=(
                    idx, row["code"], row["name"],
                    row["warehouse_name"] or "-",
                    f"{qty:,.2f}", f"{cost:,.2f}", f"{value:,.2f}"
                ))

                self._rows_data.append({
                    "code": row["code"],
                    "name": row["name"],
                    "warehouse": row["warehouse_name"] or "-",
                    "quantity": qty,
                    "cost": cost,
                    "value": value,
                })

            self.total_label.config(text=f"إجمالي قيمة المخزون: {total_value:,.2f}")

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "inventory_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "code": r["code"],
                    "name": r["name"],
                    "warehouse": r["warehouse"],
                    "quantity": fmt_num(r["quantity"]),
                    "cost": fmt_num(r["cost"]),
                    "value": fmt_num(r["value"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("code", "الكود", 15, "CENTER"),
                ("name", "اسم الصنف", 30, "RIGHT"),
                ("warehouse", "المخزن", 20, "RIGHT"),
                ("quantity", "الكمية", 15, "CENTER"),
                ("cost", "التكلفة", 15, "CENTER"),
                ("value", "قيمة المخزون", 15, "CENTER"),
            ]

            total_value = sum(r["value"] for r in self._rows_data)
            totals_data = [
                ("إجمالي قيمة المخزون", total_value, True),
            ]

            signatures = [
                "أمين المخزن",
                "مراقب المخزون",
                "المدير المالي",
            ]

            qr_data = f"STOCK_BY_WH|TOTAL:{fmt_num(total_value)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="المخزون حسب المخزن",
                doc_header_fields=[
                    ("المخزن", self.wh_var.get()),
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
        export_tree_to_excel(self.tree, "المخزون حسب المخزن", "stock_by_warehouse")


# ============================================================
# 3. الأصناف تحت الحد الأدنى
# ============================================================
class BelowMinTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)
        make_button(toolbar, "📊 Excel", self._export_excel, "info").pack(side="left", padx=4)

        cols = ("#", "كود الصنف", "اسم الصنف", "المخزون الحالي",
                "الحد الأدنى", "الحد الأقصى", "النقص")
        self.tree = make_tree(
            self.parent, cols, [40, 120, 250, 120, 120, 120, 120], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.count_label = tk.Label(
            self.parent, text="عدد الأصناف تحت الحد الأدنى: 0",
            bg=c["bg"], fg=c["danger"], font=("Arial", 12, "bold")
        )
        self.count_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT i.code, i.name,
                       COALESCE(SUM(ws.quantity), 0) AS current_stock,
                       COALESCE(i.min_stock, 0) AS min_stock,
                       COALESCE(i.max_stock, 0) AS max_stock
                FROM items i
                LEFT JOIN warehouse_stock ws ON ws.item_id = i.id AND ws.company_id = i.company_id
                WHERE i.company_id = ?
                  AND i.is_deleted = 0
                  AND i.min_stock > 0
                GROUP BY i.id
                HAVING COALESCE(SUM(ws.quantity), 0) < i.min_stock
                ORDER BY (i.min_stock - COALESCE(SUM(ws.quantity), 0)) DESC
            """, (self.company_id,))

            rows = cur.fetchall()
            conn.close()

            for idx, row in enumerate(rows, 1):
                current = float(row["current_stock"] or 0)
                min_stock = float(row["min_stock"] or 0)
                max_stock = float(row["max_stock"] or 0)
                shortage = max(0, min_stock - current)

                self.tree.insert("", "end", values=(
                    idx, row["code"], row["name"],
                    f"{current:,.2f}", f"{min_stock:,.2f}",
                    f"{max_stock:,.2f}", f"{shortage:,.2f}"
                ))

                self._rows_data.append({
                    "code": row["code"],
                    "name": row["name"],
                    "current": current,
                    "min": min_stock,
                    "max": max_stock,
                    "shortage": shortage,
                })

            self.count_label.config(
                text=f"عدد الأصناف تحت الحد الأدنى: {len(self._rows_data)}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showinfo("معلومة", "لا توجد أصناف تحت الحد الأدنى", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "inventory_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "code": r["code"],
                    "name": r["name"],
                    "current": fmt_num(r["current"]),
                    "min": fmt_num(r["min"]),
                    "max": fmt_num(r["max"]),
                    "shortage": fmt_num(r["shortage"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("code", "الكود", 15, "CENTER"),
                ("name", "اسم الصنف", 30, "RIGHT"),
                ("current", "المخزون الحالي", 15, "CENTER"),
                ("min", "الحد الأدنى", 15, "CENTER"),
                ("max", "الحد الأقصى", 15, "CENTER"),
                ("shortage", "النقص", 15, "CENTER"),
            ]

            totals_data = [
                ("عدد الأصناف", len(self._rows_data), True),
            ]

            signatures = [
                "أمين المخزن",
                "مراقب المخزون",
                "المدير المالي",
            ]

            qr_data = f"BELOW_MIN|COUNT:{len(self._rows_data)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="الأصناف تحت الحد الأدنى",
                doc_header_fields=[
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
        export_tree_to_excel(self.tree, "الأصناف تحت الحد الأدنى", "below_min")
# ============================================================
# 4. الأصناف الراكدة (بدون حركة)
# ============================================================
class IdleItemsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="عدد الأيام:", bg=c["bg"]).pack(side="right", padx=5)
        self.days_var = tk.StringVar(value="90")
        tk.Entry(toolbar, textvariable=self.days_var, width=8).pack(side="right", padx=5)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)
        make_button(toolbar, "📊 Excel", self._export_excel, "info").pack(side="left", padx=4)

        cols = ("#", "كود الصنف", "اسم الصنف", "المخزون",
                "التكلفة", "القيمة", "آخر حركة", "الأيام")
        self.tree = make_tree(
            self.parent, cols, [40, 100, 220, 100, 100, 120, 110, 70], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.count_label = tk.Label(
            self.parent, text="عدد الأصناف الراكدة: 0",
            bg=c["bg"], fg=c["warning"], font=("Arial", 12, "bold")
        )
        self.count_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            days = int(self.days_var.get() or 90)
            cutoff_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
            today = datetime.now().date()

            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT i.code, i.name,
                       COALESCE(ws.quantity, 0) AS stock,
                       COALESCE(i.cost, 0) AS cost,
                       (SELECT MAX(sm.move_date)
                        FROM stock_moves sm
                        WHERE sm.item_id = i.id
                          AND sm.company_id = i.company_id
                       ) AS last_move_date
                FROM items i
                LEFT JOIN warehouse_stock ws ON ws.item_id = i.id AND ws.company_id = i.company_id
                WHERE i.company_id = ?
                  AND i.is_deleted = 0
                  AND COALESCE(ws.quantity, 0) > 0
            """, (self.company_id,))

            all_items = cur.fetchall()
            conn.close()

            for idx, row in enumerate(all_items, 1):
                last_move_str = row["last_move_date"]
                if last_move_str:
                    try:
                        last_move = datetime.strptime(last_move_str, "%Y-%m-%d").date()
                    except Exception:
                        last_move = None
                else:
                    last_move = None

                # حساب عدد الأيام منذ آخر حركة
                if last_move:
                    days_since = (today - last_move).days
                else:
                    days_since = 9999

                # فلترة: فقط الأصناف التي لم تتحرك منذ X يوم
                if days_since >= days:
                    stock = float(row["stock"] or 0)
                    cost = float(row["cost"] or 0)
                    value = stock * cost

                    self.tree.insert("", "end", values=(
                        len(self._rows_data) + 1, row["code"], row["name"],
                        f"{stock:,.2f}", f"{cost:,.2f}", f"{value:,.2f}",
                        last_move_str or "لم يتحرك",
                        days_since if days_since < 9999 else "∞"
                    ))

                    self._rows_data.append({
                        "code": row["code"],
                        "name": row["name"],
                        "stock": stock,
                        "cost": cost,
                        "value": value,
                        "last_move": last_move_str or "لم يتحرك",
                        "days": days_since if days_since < 9999 else "∞",
                    })

            self.count_label.config(
                text=f"عدد الأصناف الراكدة ({days} يوم): {len(self._rows_data)}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showinfo("معلومة", "لا توجد أصناف راكدة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "inventory_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "code": r["code"],
                    "name": r["name"],
                    "stock": fmt_num(r["stock"]),
                    "cost": fmt_num(r["cost"]),
                    "value": fmt_num(r["value"]),
                    "last_move": r["last_move"],
                    "days": str(r["days"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("code", "الكود", 12, "CENTER"),
                ("name", "اسم الصنف", 25, "RIGHT"),
                ("stock", "المخزون", 12, "CENTER"),
                ("cost", "التكلفة", 12, "CENTER"),
                ("value", "القيمة", 15, "CENTER"),
                ("last_move", "آخر حركة", 15, "CENTER"),
                ("days", "الأيام", 10, "CENTER"),
            ]

            total_value = sum(r["value"] for r in self._rows_data)
            totals_data = [
                ("إجمالي قيمة الأصناف الراكدة", total_value, True),
            ]

            signatures = [
                "أمين المخزن",
                "مراقب المخزون",
                "المدير المالي",
            ]

            qr_data = f"IDLE|DAYS:{self.days_var.get()}|TOTAL:{fmt_num(total_value)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title=f"الأصناف الراكدة (أكثر من {self.days_var.get()} يوم)",
                doc_header_fields=[
                    ("عدد الأيام", self.days_var.get()),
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
        export_tree_to_excel(self.tree, "الأصناف الراكدة", "idle_items")


# ============================================================
# 5. الجرد
# ============================================================
class StocktakeTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="المخزن:", bg=c["bg"]).pack(side="right", padx=5)
        self.wh_var = tk.StringVar(value="الكل")
        self.wh_cb = ttk.Combobox(
            toolbar, textvariable=self.wh_var,
            values=[], state="readonly", width=22
        )
        self.wh_cb.pack(side="right", padx=5)

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=4)
        make_button(toolbar, "📊 Excel", self._export_excel, "info").pack(side="left", padx=4)

        cols = ("#", "كود الصنف", "اسم الصنف", "المخزن",
                "الكمية الدفترية", "التكلفة", "القيمة")
        self.tree = make_tree(
            self.parent, cols, [40, 100, 250, 150, 130, 100, 130], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.total_label = tk.Label(
            self.parent, text="إجمالي قيمة المخزون: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")
        )
        self.total_label.pack(pady=5)

        self._load_warehouses()
        self._refresh()

    def _load_warehouses(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT name FROM warehouses
                WHERE company_id=? AND is_deleted=0
                ORDER BY name
            """, (self.company_id,))
            warehouses = ["الكل"] + [r["name"] for r in cur.fetchall()]
            conn.close()
            self.wh_cb["values"] = warehouses
        except Exception:
            self.wh_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            warehouse_id = None
            if self.wh_var.get() != "الكل":
                cur.execute(
                    "SELECT id FROM warehouses WHERE name=? AND company_id=?",
                    (self.wh_var.get(), self.company_id)
                )
                row = cur.fetchone()
                if row:
                    warehouse_id = row["id"]

            sql = """
                SELECT i.code, i.name,
                       COALESCE(w.name, '-') AS warehouse_name,
                       COALESCE(ws.quantity, 0) AS quantity,
                       COALESCE(i.cost, 0) AS cost
                FROM items i
                LEFT JOIN warehouse_stock ws ON ws.item_id = i.id AND ws.company_id = i.company_id
                LEFT JOIN warehouses w ON ws.warehouse_id = w.id
                WHERE i.company_id = ? AND i.is_deleted = 0
                  AND COALESCE(ws.quantity, 0) > 0
            """
            params = [self.company_id]

            if warehouse_id:
                sql += " AND ws.warehouse_id = ?"
                params.append(warehouse_id)

            sql += " ORDER BY i.code"

            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            total_value = 0
            for idx, row in enumerate(rows, 1):
                qty = float(row["quantity"] or 0)
                cost = float(row["cost"] or 0)
                value = qty * cost
                total_value += value

                self.tree.insert("", "end", values=(
                    idx, row["code"], row["name"],
                    row["warehouse_name"],
                    f"{qty:,.2f}", f"{cost:,.2f}", f"{value:,.2f}"
                ))

                self._rows_data.append({
                    "code": row["code"],
                    "name": row["name"],
                    "warehouse": row["warehouse_name"],
                    "quantity": qty,
                    "cost": cost,
                    "value": value,
                })

            self.total_label.config(text=f"إجمالي قيمة المخزون: {total_value:,.2f}")

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات للطباعة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "inventory_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "code": r["code"],
                    "name": r["name"],
                    "warehouse": r["warehouse"],
                    "quantity": fmt_num(r["quantity"]),
                    "cost": fmt_num(r["cost"]),
                    "value": fmt_num(r["value"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("code", "الكود", 15, "CENTER"),
                ("name", "اسم الصنف", 30, "RIGHT"),
                ("warehouse", "المخزن", 20, "RIGHT"),
                ("quantity", "الكمية الدفترية", 15, "CENTER"),
                ("cost", "التكلفة", 15, "CENTER"),
                ("value", "القيمة", 15, "CENTER"),
            ]

            total_value = sum(r["value"] for r in self._rows_data)
            totals_data = [
                ("إجمالي قيمة المخزون", total_value, True),
            ]

            signatures = [
                "أمين المخزن",
                "مراقب المخزون",
                "المدير المالي",
            ]

            qr_data = f"STOCKTAKE|TOTAL:{fmt_num(total_value)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير الجرد",
                doc_header_fields=[
                    ("المخزن", self.wh_var.get()),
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
        export_tree_to_excel(self.tree, "تقرير الجرد", "stocktake")
# ============================================================
# 6. التحويلات بين المخازن
# ============================================================
class TransfersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._rows_data = []

    def build(self):
        c = get_colors()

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

        cols = ("التاريخ", "رقم التحويل", "من مخزن", "إلى مخزن",
                "الصنف", "الكمية", "الحالة")
        self.tree = make_tree(
            self.parent, cols, [100, 120, 150, 150, 200, 100, 100], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد التحويلات: 0",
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

            # البحث عن جدول transfer_orders أو استخدام stock_moves
            cur.execute("""
                SELECT sm.move_date AS transfer_date,
                       sm.reference_id AS transfer_no,
                       COALESCE(wf.name, '-') AS from_wh,
                       COALESCE(wt.name, '-') AS to_wh,
                       i.name AS item_name,
                       sm.quantity,
                       'completed' AS status
                FROM stock_moves sm
                LEFT JOIN items i ON sm.item_id = i.id
                LEFT JOIN warehouses wf ON sm.warehouse_id = wf.id
                LEFT JOIN warehouses wt ON sm.warehouse_id = wt.id
                WHERE sm.company_id = ?
                  AND sm.reference_type = 'transfer'
                  AND sm.move_date BETWEEN ? AND ?
                ORDER BY sm.move_date DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))

            rows = cur.fetchall()
            conn.close()

            for row in rows:
                self.tree.insert("", "end", values=(
                    row["transfer_date"], row["transfer_no"] or "-",
                    row["from_wh"], row["to_wh"],
                    row["item_name"] or "-",
                    f"{float(row['quantity'] or 0):,.2f}",
                    "مكتمل"
                ))

                self._rows_data.append({
                    "date": row["transfer_date"],
                    "transfer_no": row["transfer_no"] or "-",
                    "from_wh": row["from_wh"],
                    "to_wh": row["to_wh"],
                    "item_name": row["item_name"] or "-",
                    "quantity": float(row["quantity"] or 0),
                    "status": "مكتمل",
                })

            self.summary_label.config(text=f"عدد التحويلات: {len(self._rows_data)}")

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد تحويلات", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "inventory_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"],
                    "transfer_no": r["transfer_no"],
                    "from_wh": r["from_wh"],
                    "to_wh": r["to_wh"],
                    "item_name": r["item_name"],
                    "quantity": fmt_num(r["quantity"]),
                    "status": r["status"],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("transfer_no", "رقم التحويل", 20, "CENTER"),
                ("from_wh", "من مخزن", 20, "RIGHT"),
                ("to_wh", "إلى مخزن", 20, "RIGHT"),
                ("item_name", "الصنف", 30, "RIGHT"),
                ("quantity", "الكمية", 15, "CENTER"),
                ("status", "الحالة", 12, "CENTER"),
            ]

            header_fields = [
                ("من تاريخ", self.from_var.get()),
                ("إلى تاريخ", self.to_var.get()),
                ("تاريخ الطباعة", datetime.now().strftime("%Y-%m-%d %H:%M")),
            ]

            totals_data = [
                ("عدد التحويلات", len(self._rows_data), True),
            ]

            signatures = [
                "أمين المخزن",
                "مراقب المخزون",
                "المدير المالي",
            ]

            qr_data = (
                f"TRANSFERS"
                f"|FROM:{self.from_var.get()}"
                f"|TO:{self.to_var.get()}"
                f"|COUNT:{len(self._rows_data)}"
            )

            pdf_path = build_document(
                company_info=company_info,
                doc_title="التحويلات بين المخازن",
                doc_header_fields=header_fields,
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
        export_tree_to_excel(self.tree, "التحويلات بين المخازن", "transfers")