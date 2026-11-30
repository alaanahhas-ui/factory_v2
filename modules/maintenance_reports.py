# -*- coding: utf-8 -*-
"""
Factory v3 — Maintenance Reports Module (v1.0)
===============================================
- أوامر الصيانة
- التكاليف
- الفنيين
- الأجهزة تحت الصيانة
- الإصلاحات الخارجية
- مصروفات الصيانة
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


class MaintenanceReportsModule:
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
            header, text="🔧 تقارير الصيانة",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_req = tk.Frame(notebook, bg=c["bg"])
        tab_cost = tk.Frame(notebook, bg=c["bg"])
        tab_tech = tk.Frame(notebook, bg=c["bg"])
        tab_under = tk.Frame(notebook, bg=c["bg"])
        tab_ext = tk.Frame(notebook, bg=c["bg"])
        tab_exp = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_req, text="📋 أوامر الصيانة")
        notebook.add(tab_cost, text="💰 التكاليف")
        notebook.add(tab_tech, text="👨‍🔧 الفنيين")
        notebook.add(tab_under, text="🔧 أجهزة تحت الصيانة")
        notebook.add(tab_ext, text="🏭 إصلاحات خارجية")
        notebook.add(tab_exp, text="💸 مصروفات")

        RequestsReportTab(self.app, self.company_id, tab_req).build()
        CostReportTab(self.app, self.company_id, tab_cost).build()
        TechnicianReportTab(self.app, self.company_id, tab_tech).build()
        DevicesUnderRepairTab(self.app, self.company_id, tab_under).build()
        ExternalRepairsReportTab(self.app, self.company_id, tab_ext).build()
        ExpensesReportTab(self.app, self.company_id, tab_exp).build()


# ============================================================
# 1. تقرير أوامر الصيانة
# ============================================================
class RequestsReportTab:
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

        tk.Label(filter_frame, text="الحالة:", bg=c["bg"]).pack(side="right", padx=5)
        self.status_var = tk.StringVar(value="الكل")
        ttk.Combobox(
            filter_frame, textvariable=self.status_var,
            values=["الكل", "received", "diagnosing", "repairing", "done", "delivered", "cancelled"],
            state="readonly", width=18
        ).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("رقم الطلب", "التاريخ", "الجهاز", "العميل",
                "الفني", "الأولوية", "الحالة", "التكلفة", "الوقت المستغرق")
        self.tree = make_tree(
            self.parent, cols, [120, 100, 180, 150, 130, 90, 100, 100, 110], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد الطلبات: 0 | إجمالي التكلفة: 0.00",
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
                SELECT r.request_no, r.request_date, r.status, r.total_cost,
                       r.priority, r.actual_hours,
                       d.device_name, p.name AS partner_name,
                       e.name AS technician_name
                FROM maintenance_requests r
                LEFT JOIN maintenance_devices d ON r.device_id = d.id
                LEFT JOIN partners p ON r.partner_id = p.id
                LEFT JOIN employees e ON r.technician_id = e.id
                WHERE r.company_id = ?
                  AND r.request_date BETWEEN ? AND ?
                  AND r.is_deleted = 0
            """
            params = [self.company_id, self.from_var.get(), self.to_var.get()]

            if self.status_var.get() != "الكل":
                sql += " AND r.status = ?"
                params.append(self.status_var.get())

            sql += " ORDER BY r.request_date DESC"

            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            status_map = {
                "received": "مستلم", "diagnosing": "فحص",
                "repairing": "تحت الإصلاح", "done": "منتهي",
                "delivered": "تم التسليم", "cancelled": "ملغي"
            }
            priority_map = {
                "low": "منخفضة", "normal": "عادية",
                "high": "عالية", "urgent": "عاجلة"
            }

            total_cost = 0
            for row in rows:
                cost = float(row["total_cost"] or 0)
                total_cost += cost

                self.tree.insert("", "end", values=(
                    row["request_no"], row["request_date"],
                    row["device_name"] or "-", row["partner_name"] or "-",
                    row["technician_name"] or "-",
                    priority_map.get(row["priority"], row["priority"] or "-"),
                    status_map.get(row["status"], row["status"]),
                    f"{cost:,.2f}",
                    f"{float(row['actual_hours'] or 0):.1f} س"
                ))

                self._rows_data.append({
                    "request_no": row["request_no"],
                    "request_date": row["request_date"],
                    "device_name": row["device_name"] or "-",
                    "partner_name": row["partner_name"] or "-",
                    "technician_name": row["technician_name"] or "-",
                    "priority": priority_map.get(row["priority"], row["priority"] or "-"),
                    "status": status_map.get(row["status"], row["status"]),
                    "total_cost": cost,
                    "actual_hours": float(row["actual_hours"] or 0),
                })

            self.summary_label.config(
                text=f"عدد الطلبات: {len(self._rows_data)} | إجمالي التكلفة: {total_cost:,.2f}"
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
            letterhead = get_letterhead(self.company_id, "maintenance_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "request_no": r["request_no"],
                    "request_date": r["request_date"],
                    "device_name": r["device_name"],
                    "partner_name": r["partner_name"],
                    "technician_name": r["technician_name"],
                    "priority": r["priority"],
                    "status": r["status"],
                    "total_cost": fmt_num(r["total_cost"]),
                    "actual_hours": f"{r['actual_hours']:.1f}",
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("request_no", "رقم الطلب", 15, "CENTER"),
                ("request_date", "التاريخ", 15, "CENTER"),
                ("device_name", "الجهاز", 25, "RIGHT"),
                ("partner_name", "العميل", 20, "RIGHT"),
                ("technician_name", "الفني", 18, "RIGHT"),
                ("priority", "الأولوية", 12, "CENTER"),
                ("status", "الحالة", 15, "CENTER"),
                ("total_cost", "التكلفة", 15, "CENTER"),
                ("actual_hours", "الوقت", 12, "CENTER"),
            ]

            total_cost = sum(r["total_cost"] for r in self._rows_data)
            totals_data = [
                ("عدد الطلبات", len(self._rows_data), False),
                ("إجمالي التكلفة", total_cost, True),
            ]

            signatures = [
                "مدير الصيانة",
                "مراقب الجودة",
                "المدير المالي",
            ]

            qr_data = f"MAINT_REQ|FROM:{self.from_var.get()}|TO:{self.to_var.get()}|TOTAL:{fmt_num(total_cost)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير أوامر الصيانة",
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
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "أوامر الصيانة", "maintenance_requests")


# ============================================================
# 2. تقرير التكاليف
# ============================================================
class CostReportTab:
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
            value=datetime.now().replace(day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("النوع", "عدد السجلات", "إجمالي التكلفة")
        self.tree = make_tree(
            self.parent, cols, [250, 150, 200], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي التكلفة: 0.00",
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

            # 1. أوامر الصيانة
            cur.execute("""
                SELECT COUNT(*) AS cnt, COALESCE(SUM(total_cost), 0) AS total
                FROM maintenance_requests
                WHERE company_id=? AND is_deleted=0
                  AND request_date BETWEEN ? AND ?
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            req = cur.fetchone()

            # 2. الإصلاحات الخارجية
            cur.execute("""
                SELECT COUNT(*) AS cnt, COALESCE(SUM(total_cost), 0) AS total
                FROM maintenance_external_repairs
                WHERE company_id=? AND is_deleted=0
                  AND repair_date BETWEEN ? AND ?
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            ext = cur.fetchone()

            # 3. مصروفات الصيانة
            cur.execute("""
                SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS total
                FROM maintenance_expenses
                WHERE company_id=? AND is_deleted=0
                  AND expense_date BETWEEN ? AND ?
            """, (self.company_id, self.from_var.get(), self.to_var.get()))
            exp = cur.fetchone()

            # 4. قطع الغيار
            cur.execute("""
                SELECT COUNT(*) AS cnt, COALESCE(SUM(total_cost), 0) AS total
                FROM maintenance_spare_parts
                WHERE company_id=? AND is_deleted=0
                  AND status='posted'
            """, (self.company_id,))
            spare = cur.fetchone()

            conn.close()

            items = [
                ("🔧 أوامر الصيانة", req["cnt"], float(req["total"])),
                ("🏭 الإصلاحات الخارجية", ext["cnt"], float(ext["total"])),
                ("💸 مصروفات الصيانة", exp["cnt"], float(exp["total"])),
                ("⚙️ قطع الغيار (مرحّلة)", spare["cnt"], float(spare["total"])),
            ]

            total_all = 0
            for name, cnt, total in items:
                total_all += total
                self.tree.insert("", "end", values=(name, cnt, f"{total:,.2f}"))
                self._rows_data.append({
                    "name": name,
                    "count": cnt,
                    "total": total,
                })

            self.summary_label.config(text=f"إجمالي التكلفة (كل الأنواع): {total_all:,.2f}")

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "maintenance_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "name": r["name"],
                    "count": r["count"],
                    "total": fmt_num(r["total"]),
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("name", "النوع", 40, "RIGHT"),
                ("count", "عدد السجلات", 20, "CENTER"),
                ("total", "إجمالي التكلفة", 25, "CENTER"),
            ]

            total_all = sum(r["total"] for r in self._rows_data)
            totals_data = [
                ("إجمالي التكلفة", total_all, True),
            ]

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير تكاليف الصيانة",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["مدير الصيانة", "المدير المالي", "المدير العام"],
                qr_data=f"MAINT_COST|TOTAL:{fmt_num(total_all)}",
                orientation="portrait",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "تكاليف الصيانة", "maintenance_cost")
# ============================================================
# 3. تقرير الفنيين
# ============================================================
class TechnicianReportTab:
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
            value=(datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("#", "الفني", "إجمالي الطلبات", "طلبات مكتملة",
                "طلبات معلقة", "إجمالي الوقت (ساعة)", "متوسط الوقت/طلب")
        self.tree = make_tree(
            self.parent, cols, [40, 200, 100, 100, 100, 130, 130], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد الفنيين: 0 | إجمالي الطلبات: 0",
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
            cur.execute("""
                SELECT e.id, e.name,
                       COUNT(r.id) AS total_requests,
                       COUNT(CASE WHEN r.status IN ('done', 'delivered') THEN 1 END) AS completed,
                       COUNT(CASE WHEN r.status NOT IN ('done', 'delivered', 'cancelled') THEN 1 END) AS pending,
                       COALESCE(SUM(r.actual_hours), 0) AS total_hours
                FROM employees e
                LEFT JOIN maintenance_requests r ON r.technician_id = e.id
                  AND r.request_date BETWEEN ? AND ?
                  AND r.is_deleted = 0
                WHERE e.company_id = ? AND e.is_deleted = 0 AND e.is_active = 1
                GROUP BY e.id
                HAVING total_requests > 0
                ORDER BY total_requests DESC
            """, (self.from_var.get(), self.to_var.get(), self.company_id))

            rows = cur.fetchall()
            conn.close()

            total_requests = 0
            for idx, row in enumerate(rows, 1):
                total = int(row["total_requests"] or 0)
                completed = int(row["completed"] or 0)
                pending = int(row["pending"] or 0)
                hours = float(row["total_hours"] or 0)
                avg_hours = hours / total if total > 0 else 0
                total_requests += total

                self.tree.insert("", "end", values=(
                    idx, row["name"], total, completed, pending,
                    f"{hours:.1f}", f"{avg_hours:.1f}"
                ))

                self._rows_data.append({
                    "name": row["name"],
                    "total": total,
                    "completed": completed,
                    "pending": pending,
                    "hours": hours,
                    "avg_hours": avg_hours,
                })

            self.summary_label.config(
                text=f"عدد الفنيين: {len(self._rows_data)} | إجمالي الطلبات: {total_requests}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "maintenance_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "name": r["name"],
                    "total": r["total"],
                    "completed": r["completed"],
                    "pending": r["pending"],
                    "hours": f"{r['hours']:.1f}",
                    "avg_hours": f"{r['avg_hours']:.1f}",
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("name", "الفني", 30, "RIGHT"),
                ("total", "إجمالي الطلبات", 15, "CENTER"),
                ("completed", "مكتملة", 12, "CENTER"),
                ("pending", "معلقة", 12, "CENTER"),
                ("hours", "إجمالي الوقت", 15, "CENTER"),
                ("avg_hours", "متوسط الوقت/طلب", 15, "CENTER"),
            ]

            total_req = sum(r["total"] for r in self._rows_data)
            totals_data = [
                ("عدد الفنيين", len(self._rows_data), False),
                ("إجمالي الطلبات", total_req, True),
            ]

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير أداء الفنيين",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["مدير الصيانة", "المدير المالي", "المدير العام"],
                qr_data=f"MAINT_TECH|TOTAL:{total_req}",
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "تقرير الفنيين", "maintenance_technicians")


# ============================================================
# 4. تقرير الأجهزة تحت الصيانة
# ============================================================
class DevicesUnderRepairTab:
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

        cols = ("رقم الطلب", "التاريخ", "الجهاز", "الفني",
                "الحالة", "الأولوية", "تاريخ التسليم المتوقع")
        self.tree = make_tree(
            self.parent, cols, [120, 100, 200, 150, 100, 90, 130], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد الأجهزة تحت الصيانة: 0",
            bg=c["bg"], fg=c["danger"], font=("Arial", 11, "bold")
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
            cur.execute("""
                SELECT r.request_no, r.request_date, r.status, r.priority,
                       r.estimated_delivery_date,
                       d.device_name, e.name AS technician_name
                FROM maintenance_requests r
                LEFT JOIN maintenance_devices d ON r.device_id = d.id
                LEFT JOIN employees e ON r.technician_id = e.id
                WHERE r.company_id = ? AND r.is_deleted = 0
                  AND r.status IN ('received', 'diagnosing', 'repairing')
                ORDER BY r.request_date DESC
            """, (self.company_id,))

            rows = cur.fetchall()
            conn.close()

            status_map = {
                "received": "مستلم", "diagnosing": "فحص",
                "repairing": "تحت الإصلاح"
            }
            priority_map = {
                "low": "منخفضة", "normal": "عادية",
                "high": "عالية", "urgent": "عاجلة"
            }

            for row in rows:
                self.tree.insert("", "end", values=(
                    row["request_no"], row["request_date"],
                    row["device_name"] or "-",
                    row["technician_name"] or "-",
                    status_map.get(row["status"], row["status"]),
                    priority_map.get(row["priority"], row["priority"] or "-"),
                    row["estimated_delivery_date"] or "-",
                ))

                self._rows_data.append({
                    "request_no": row["request_no"],
                    "request_date": row["request_date"],
                    "device_name": row["device_name"] or "-",
                    "technician_name": row["technician_name"] or "-",
                    "status": status_map.get(row["status"], row["status"]),
                    "priority": priority_map.get(row["priority"], row["priority"] or "-"),
                    "expected_date": row["estimated_delivery_date"] or "-",
                })

            self.summary_label.config(
                text=f"عدد الأجهزة تحت الصيانة: {len(self._rows_data)}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد أجهزة تحت الصيانة", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "maintenance_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "request_no": r["request_no"],
                    "request_date": r["request_date"],
                    "device_name": r["device_name"],
                    "technician_name": r["technician_name"],
                    "status": r["status"],
                    "priority": r["priority"],
                    "expected_date": r["expected_date"],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("request_no", "رقم الطلب", 18, "CENTER"),
                ("request_date", "التاريخ", 15, "CENTER"),
                ("device_name", "الجهاز", 30, "RIGHT"),
                ("technician_name", "الفني", 20, "RIGHT"),
                ("status", "الحالة", 15, "CENTER"),
                ("priority", "الأولوية", 12, "CENTER"),
                ("expected_date", "التسليم المتوقع", 18, "CENTER"),
            ]

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير الأجهزة تحت الصيانة",
                doc_header_fields=[
                    ("تاريخ التقرير", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                signatures=["مدير الصيانة", "المدير المالي"],
                qr_data=f"UNDER_REPAIR|COUNT:{len(self._rows_data)}",
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "الأجهزة تحت الصيانة", "devices_under_repair")
# ============================================================
# 5. تقرير الإصلاحات الخارجية
# ============================================================
class ExternalRepairsReportTab:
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
            value=(datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("رقم الإصلاح", "التاريخ", "الجهاز", "الورشة",
                "تكلفة قطع", "تكلفة عمالة", "تكلفة نقل", "تكلفة أخرى",
                "الإجمالي", "الحالة")
        self.tree = make_tree(
            self.parent, cols,
            [110, 100, 180, 150, 90, 90, 90, 90, 100, 90], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="إجمالي الإصلاحات: 0 | إجمالي التكلفة: 0.00",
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
            cur.execute("""
                SELECT er.repair_no, er.repair_date, er.status,
                       er.total_spare_cost, er.total_labor_cost,
                       er.total_transport_cost, er.total_other_cost,
                       er.total_cost,
                       er.technician_name, er.vendor_contact,
                       d.device_name
                FROM maintenance_external_repairs er
                LEFT JOIN maintenance_devices d ON er.device_id = d.id
                WHERE er.company_id = ? AND er.is_deleted = 0
                  AND er.repair_date BETWEEN ? AND ?
                ORDER BY er.repair_date DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))

            rows = cur.fetchall()
            conn.close()

            status_map = {
                "sent": "مُرسل", "in_repair": "تحت الإصلاح",
                "returned": "تم الإرجاع", "cancelled": "ملغى"
            }

            total_cost = 0
            for row in rows:
                cost = float(row["total_cost"] or 0)
                total_cost += cost

                workshop = row["technician_name"] or row["vendor_contact"] or "-"
                self.tree.insert("", "end", values=(
                    row["repair_no"], row["repair_date"],
                    row["device_name"] or "-", workshop,
                    f"{float(row['total_spare_cost'] or 0):,.2f}",
                    f"{float(row['total_labor_cost'] or 0):,.2f}",
                    f"{float(row['total_transport_cost'] or 0):,.2f}",
                    f"{float(row['total_other_cost'] or 0):,.2f}",
                    f"{cost:,.2f}",
                    status_map.get(row["status"], row["status"]),
                ))

                self._rows_data.append({
                    "repair_no": row["repair_no"],
                    "repair_date": row["repair_date"],
                    "device_name": row["device_name"] or "-",
                    "workshop": workshop,
                    "spare": float(row["total_spare_cost"] or 0),
                    "labor": float(row["total_labor_cost"] or 0),
                    "transport": float(row["total_transport_cost"] or 0),
                    "other": float(row["total_other_cost"] or 0),
                    "total": cost,
                    "status": status_map.get(row["status"], row["status"]),
                })

            self.summary_label.config(
                text=f"إجمالي الإصلاحات: {len(self._rows_data)} | إجمالي التكلفة: {total_cost:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "maintenance_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "repair_no": r["repair_no"],
                    "repair_date": r["repair_date"],
                    "device_name": r["device_name"],
                    "workshop": r["workshop"],
                    "spare": fmt_num(r["spare"]),
                    "labor": fmt_num(r["labor"]),
                    "transport": fmt_num(r["transport"]),
                    "other": fmt_num(r["other"]),
                    "total": fmt_num(r["total"]),
                    "status": r["status"],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("repair_no", "رقم الإصلاح", 15, "CENTER"),
                ("repair_date", "التاريخ", 15, "CENTER"),
                ("device_name", "الجهاز", 25, "RIGHT"),
                ("workshop", "الورشة", 20, "RIGHT"),
                ("spare", "قطع", 12, "CENTER"),
                ("labor", "عمالة", 12, "CENTER"),
                ("transport", "نقل", 12, "CENTER"),
                ("other", "أخرى", 12, "CENTER"),
                ("total", "الإجمالي", 15, "CENTER"),
                ("status", "الحالة", 12, "CENTER"),
            ]

            total_cost = sum(r["total"] for r in self._rows_data)
            totals_data = [
                ("عدد الإصلاحات", len(self._rows_data), False),
                ("إجمالي التكلفة", total_cost, True),
            ]

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير الإصلاحات الخارجية",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["مدير الصيانة", "المدير المالي", "المدير العام"],
                qr_data=f"EXT_REPAIRS|TOTAL:{fmt_num(total_cost)}",
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "الإصلاحات الخارجية", "external_repairs")


# ============================================================
# 6. تقرير مصروفات الصيانة
# ============================================================
class ExpensesReportTab:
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

        cols = ("#", "التاريخ", "النوع", "المبلغ",
                "الوصف", "الطلب المرتبط", "الحالة")
        self.tree = make_tree(
            self.parent, cols, [40, 100, 120, 120, 250, 130, 100], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد المصروفات: 0 | إجمالي المبلغ: 0.00",
            bg=c["bg"], fg=c["danger"], font=("Arial", 11, "bold")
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
            cur.execute("""
                SELECT e.id, e.expense_date, e.expense_type, e.amount,
                       e.description, e.status,
                       r.request_no
                FROM maintenance_expenses e
                LEFT JOIN maintenance_requests r ON e.ref_type = 'request' AND e.ref_id = r.id
                WHERE e.company_id = ? AND e.is_deleted = 0
                  AND e.expense_date BETWEEN ? AND ?
                ORDER BY e.expense_date DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))

            rows = cur.fetchall()
            conn.close()

            type_map = {
                "spare_part": "قطعة غيار", "labor": "أجرة",
                "transport": "نقل", "other": "أخرى"
            }
            status_map = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى"}

            total = 0
            for idx, row in enumerate(rows, 1):
                amount = float(row["amount"] or 0)
                total += amount

                self.tree.insert("", "end", values=(
                    idx, row["expense_date"],
                    type_map.get(row["expense_type"], row["expense_type"] or "-"),
                    f"{amount:,.2f}",
                    (row["description"] or "-")[:50],
                    row["request_no"] or "-",
                    status_map.get(row["status"], row["status"]),
                ))

                self._rows_data.append({
                    "expense_date": row["expense_date"],
                    "expense_type": type_map.get(row["expense_type"], row["expense_type"] or "-"),
                    "amount": amount,
                    "description": row["description"] or "-",
                    "request_no": row["request_no"] or "-",
                    "status": status_map.get(row["status"], row["status"]),
                })

            self.summary_label.config(
                text=f"عدد المصروفات: {len(self._rows_data)} | إجمالي المبلغ: {total:,.2f}"
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل:\n{e}", parent=self.app)

    def _print_pdf(self):
        if not self._rows_data:
            messagebox.showwarning("تنبيه", "لا توجد بيانات", parent=self.app)
            return

        try:
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "maintenance_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "expense_date": r["expense_date"],
                    "expense_type": r["expense_type"],
                    "amount": fmt_num(r["amount"]),
                    "description": r["description"][:60],
                    "request_no": r["request_no"],
                    "status": r["status"],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("expense_date", "التاريخ", 15, "CENTER"),
                ("expense_type", "النوع", 18, "CENTER"),
                ("amount", "المبلغ", 18, "CENTER"),
                ("description", "الوصف", 35, "RIGHT"),
                ("request_no", "الطلب", 18, "CENTER"),
                ("status", "الحالة", 15, "CENTER"),
            ]

            total = sum(r["amount"] for r in self._rows_data)
            totals_data = [
                ("عدد المصروفات", len(self._rows_data), False),
                ("إجمالي المبلغ", total, True),
            ]

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير مصروفات الصيانة",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                ],
                lines_data=lines_data,
                lines_columns=columns,
                totals_data=totals_data,
                signatures=["مدير الصيانة", "المدير المالي"],
                qr_data=f"MAINT_EXP|TOTAL:{fmt_num(total)}",
                orientation="landscape",
                letterhead=letterhead,
            )

            if pdf_path:
                import os
                os.startfile(pdf_path)

        except Exception as e:
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "مصروفات الصيانة", "maintenance_expenses")