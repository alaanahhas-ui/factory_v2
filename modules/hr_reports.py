# -*- coding: utf-8 -*-
"""
Factory v3 — HR Reports Module (v1.0)
=======================================
- تقرير الرواتب الشهرية
- تقرير الحضور والانصراف
- تقرير الإجازات
- تقرير السلف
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


class HRReportsModule:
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
            header, text="👥 تقارير الموظفين",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_payroll = tk.Frame(notebook, bg=c["bg"])
        tab_attendance = tk.Frame(notebook, bg=c["bg"])
        tab_leaves = tk.Frame(notebook, bg=c["bg"])
        tab_loans = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_payroll, text="💰 الرواتب")
        notebook.add(tab_attendance, text="📅 الحضور والانصراف")
        notebook.add(tab_leaves, text="🏖️ الإجازات")
        notebook.add(tab_loans, text="💳 السلف")

        PayrollReportTab(self.app, self.company_id, tab_payroll).build()
        AttendanceReportTab(self.app, self.company_id, tab_attendance).build()
        LeavesReportTab(self.app, self.company_id, tab_leaves).build()
        LoansReportTab(self.app, self.company_id, tab_loans).build()


# ============================================================
# 1. تقرير الرواتب
# ============================================================
class PayrollReportTab:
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

        tk.Label(filter_frame, text="الشهر:", bg=c["bg"]).pack(side="right", padx=5)
        self.month_var = tk.StringVar(value=datetime.now().strftime("%m/%Y"))
        tk.Entry(filter_frame, textvariable=self.month_var, width=10).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        # جدول
        cols = ("الموظف", "الشهر", "الأساسي", "البدلات", "إضافي",
                "ضرائب", "تأمينات", "سلف", "خصومات", "الصافي", "الحالة")
        self.tree = make_tree(
            self.parent, cols, [150, 80, 90, 90, 80, 80, 80, 80, 80, 100, 80], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        # إجماليات
        self.summary_label = tk.Label(
            self.parent, text="عدد الكشوف: 0 | إجمالي الصافي: 0.00",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            mm, yyyy = self.month_var.get().split("/")
            month_num = int(mm)
            year_num = int(yyyy)
        except Exception:
            messagebox.showwarning("تنبيه", "صيغة الشهر: MM/YYYY", parent=self.app)
            return

        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT p.id, p.basic_salary, p.allowances, p.overtime_amount,
                       COALESCE(p.tax_amount, 0) AS tax_amount,
                       p.insurance_amount, COALESCE(p.loans_deduction, 0) AS loans_deduction,
                       p.deductions, p.net_salary, p.status, p.payroll_month,
                       e.name AS emp_name
                FROM payroll p
                LEFT JOIN employees e ON p.employee_id = e.id
                WHERE p.company_id = ?
                  AND p.payroll_year = ? AND p.payroll_month_num = ?
                  AND p.is_deleted = 0
                ORDER BY e.name
            """, (self.company_id, year_num, month_num))

            rows = cur.fetchall()
            conn.close()

            status_map = {
                "draft": "مسودة", "posted": "مرحّل",
                "paid": "مدفوع", "cancelled": "ملغى"
            }

            total_net = 0
            for row in rows:
                net = float(row["net_salary"] or 0)
                total_net += net
                tax_amt = float(row["tax_amount"] or 0)
                total_ded = float(row["deductions"] or 0)
                other_ded = total_ded - tax_amt
                loans_ded = float(row["loans_deduction"] or 0)

                self.tree.insert("", "end", iid=row["id"], values=(
                    row["emp_name"] or "-", row["payroll_month"],
                    f"{float(row['basic_salary'] or 0):,.2f}",
                    f"{float(row['allowances'] or 0):,.2f}",
                    f"{float(row['overtime_amount'] or 0):,.2f}",
                    f"{tax_amt:,.2f}",
                    f"{float(row['insurance_amount'] or 0):,.2f}",
                    f"{loans_ded:,.2f}",
                    f"{other_ded:,.2f}",
                    f"{net:,.2f}",
                    status_map.get(row["status"], row["status"]),
                ))

                self._rows_data.append({
                    "emp_name": row["emp_name"] or "-",
                    "month": row["payroll_month"],
                    "basic": float(row["basic_salary"] or 0),
                    "allowances": float(row["allowances"] or 0),
                    "overtime": float(row["overtime_amount"] or 0),
                    "deductions": float(row["deductions"] or 0),
                    "insurance": float(row["insurance_amount"] or 0),
                    "loans": float(row["loans_deduction"] or 0),
                    "net": net,
                    "status": status_map.get(row["status"], row["status"]),
                })

            self.summary_label.config(
                text=f"عدد الكشوف: {len(self._rows_data)} | إجمالي الصافي: {total_net:,.2f}"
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
            letterhead = get_letterhead(self.company_id, "hr_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "emp_name": r["emp_name"],
                    "basic": fmt_num(r["basic"]),
                    "allowances": fmt_num(r["allowances"]),
                    "overtime": fmt_num(r["overtime"]),
                    "deductions": fmt_num(r["deductions"]),
                    "insurance": fmt_num(r["insurance"]),
                    "loans": fmt_num(r["loans"]),
                    "net": fmt_num(r["net"]),
                    "status": r["status"],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("emp_name", "الموظف", 30, "RIGHT"),
                ("basic", "الأساسي", 15, "CENTER"),
                ("allowances", "البدلات", 15, "CENTER"),
                ("overtime", "إضافي", 12, "CENTER"),
                ("deductions", "خصومات", 12, "CENTER"),
                ("insurance", "تأمينات", 12, "CENTER"),
                ("loans", "سلف", 12, "CENTER"),
                ("net", "الصافي", 18, "CENTER"),
                ("status", "الحالة", 12, "CENTER"),
            ]

            total_net = sum(r["net"] for r in self._rows_data)
            totals_data = [
                ("عدد الكشوف", len(self._rows_data), False),
                ("إجمالي الصافي", total_net, True),
            ]

            signatures = [
                "مدير الموارد البشرية",
                "المدير المالي",
                "المدير العام",
            ]

            qr_data = f"PAYROLL|MONTH:{self.month_var.get()}|TOTAL:{fmt_num(total_net)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title=f"تقرير رواتب شهر {self.month_var.get()}",
                doc_header_fields=[
                    ("الشهر", self.month_var.get()),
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
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "تقرير الرواتب", "payroll_report")
# ============================================================
# 2. تقرير الحضور والانصراف
# ============================================================
class AttendanceReportTab:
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

        tk.Label(filter_frame, text="الموظف:", bg=c["bg"]).pack(side="right", padx=5)
        self.emp_var = tk.StringVar(value="الكل")
        self.emp_cb = ttk.Combobox(
            filter_frame, textvariable=self.emp_var,
            values=[], state="readonly", width=25
        )
        self.emp_cb.pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("التاريخ", "الموظف", "حضور", "انصراف",
                "ساعات العمل", "تأخير (د)", "انصراف مبكر (د)",
                "إضافي (س)", "الحالة")
        self.tree = make_tree(
            self.parent, cols,
            [100, 180, 70, 70, 100, 90, 100, 90, 100], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد السجلات: 0 | إجمالي التأخير: 0 دقيقة",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(pady=5)

        self._load_employees()
        self._refresh()

    def _load_employees(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT name FROM employees
                WHERE company_id=? AND is_deleted=0 AND is_active=1
                ORDER BY name
            """, (self.company_id,))
            emps = ["الكل"] + [r["name"] for r in cur.fetchall()]
            conn.close()
            self.emp_cb["values"] = emps
        except Exception:
            self.emp_cb["values"] = ["الكل"]

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._rows_data = []

        try:
            conn = get_conn()
            cur = conn.cursor()

            sql = """
                SELECT a.attendance_date, a.check_in, a.check_out,
                       a.worked_hours, a.overtime_hours, a.status,
                       a.late_minutes, a.early_leave_minutes,
                       e.name AS emp_name
                FROM attendance a
                LEFT JOIN employees e ON a.employee_id = e.id
                WHERE a.company_id = ?
                  AND a.attendance_date BETWEEN ? AND ?
                  AND a.is_deleted = 0
            """
            params = [self.company_id, self.from_var.get(), self.to_var.get()]

            if self.emp_var.get() != "الكل":
                sql += " AND e.name = ?"
                params.append(self.emp_var.get())

            sql += " ORDER BY a.attendance_date DESC, e.name"

            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            status_map = {
                "present": "حاضر", "absent": "غائب",
                "leave": "إجازة", "holiday": "عطلة", "weekend": "نهاية أسبوع"
            }

            total_late = 0
            for row in rows:
                late = int(row["late_minutes"] or 0)
                total_late += late

                self.tree.insert("", "end", values=(
                    row["attendance_date"], row["emp_name"] or "-",
                    row["check_in"] or "-", row["check_out"] or "-",
                    f"{float(row['worked_hours'] or 0):.2f}",
                    f"{late}",
                    f"{int(row['early_leave_minutes'] or 0)}",
                    f"{float(row['overtime_hours'] or 0):.2f}",
                    status_map.get(row["status"], row["status"]),
                ))

                self._rows_data.append({
                    "date": row["attendance_date"],
                    "emp_name": row["emp_name"] or "-",
                    "check_in": row["check_in"] or "-",
                    "check_out": row["check_out"] or "-",
                    "worked": float(row["worked_hours"] or 0),
                    "late": late,
                    "early": int(row["early_leave_minutes"] or 0),
                    "overtime": float(row["overtime_hours"] or 0),
                    "status": status_map.get(row["status"], row["status"]),
                })

            self.summary_label.config(
                text=f"عدد السجلات: {len(self._rows_data)} | إجمالي التأخير: {total_late} دقيقة"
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
            letterhead = get_letterhead(self.company_id, "hr_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "date": r["date"],
                    "emp_name": r["emp_name"],
                    "check_in": r["check_in"],
                    "check_out": r["check_out"],
                    "worked": f"{r['worked']:.2f}",
                    "late": str(r["late"]),
                    "early": str(r["early"]),
                    "overtime": f"{r['overtime']:.2f}",
                    "status": r["status"],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("date", "التاريخ", 15, "CENTER"),
                ("emp_name", "الموظف", 25, "RIGHT"),
                ("check_in", "حضور", 12, "CENTER"),
                ("check_out", "انصراف", 12, "CENTER"),
                ("worked", "ساعات", 12, "CENTER"),
                ("late", "تأخير", 12, "CENTER"),
                ("early", "انصراف مبكر", 12, "CENTER"),
                ("overtime", "إضافي", 12, "CENTER"),
                ("status", "الحالة", 12, "CENTER"),
            ]

            total_late = sum(r["late"] for r in self._rows_data)
            totals_data = [
                ("عدد السجلات", len(self._rows_data), False),
                ("إجمالي التأخير", f"{total_late} دقيقة", True),
            ]

            signatures = [
                "مدير الموارد البشرية",
                "المدير المالي",
            ]

            qr_data = f"ATTENDANCE|FROM:{self.from_var.get()}|TO:{self.to_var.get()}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير الحضور والانصراف",
                doc_header_fields=[
                    ("من تاريخ", self.from_var.get()),
                    ("إلى تاريخ", self.to_var.get()),
                    ("الموظف", self.emp_var.get()),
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
        export_tree_to_excel(self.tree, "الحضور والانصراف", "attendance_report")


# ============================================================
# 3. تقرير الإجازات
# ============================================================
class LeavesReportTab:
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
            value=datetime.now().replace(month=1, day=1).strftime("%Y-%m-%d")
        )
        tk.Entry(filter_frame, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(filter_frame, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(filter_frame, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("الموظف", "النوع", "من", "إلى", "عدد الأيام", "الحالة", "السبب")
        self.tree = make_tree(
            self.parent, cols, [200, 100, 100, 100, 90, 100, 250], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد الإجازات: 0 | إجمالي الأيام: 0",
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
                SELECT l.id, l.leave_type, l.start_date, l.end_date,
                       l.days_count, l.status, l.reason,
                       e.name AS emp_name
                FROM leaves l
                LEFT JOIN employees e ON l.employee_id = e.id
                WHERE l.company_id = ?
                  AND l.start_date BETWEEN ? AND ?
                  AND l.is_deleted = 0
                ORDER BY l.start_date DESC
            """, (self.company_id, self.from_var.get(), self.to_var.get()))

            rows = cur.fetchall()
            conn.close()

            type_map = {
                "annual": "سنوية", "sick": "مرضية",
                "unpaid": "بدون أجر", "maternity": "أمومة",
                "paternity": "أبوة", "emergency": "طارئة"
            }
            status_map = {
                "pending": "معلّقة", "approved": "موافق عليها",
                "rejected": "مرفوضة", "cancelled": "ملغاة"
            }

            total_days = 0
            for row in rows:
                days = float(row["days_count"] or 0)
                total_days += days

                self.tree.insert("", "end", values=(
                    row["emp_name"] or "-",
                    type_map.get(row["leave_type"], row["leave_type"]),
                    row["start_date"], row["end_date"],
                    f"{days:.1f}",
                    status_map.get(row["status"], row["status"]),
                    (row["reason"] or "-")[:40],
                ))

                self._rows_data.append({
                    "emp_name": row["emp_name"] or "-",
                    "type": type_map.get(row["leave_type"], row["leave_type"]),
                    "start": row["start_date"],
                    "end": row["end_date"],
                    "days": days,
                    "status": status_map.get(row["status"], row["status"]),
                    "reason": row["reason"] or "-",
                })

            self.summary_label.config(
                text=f"عدد الإجازات: {len(self._rows_data)} | إجمالي الأيام: {total_days:.1f}"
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
            letterhead = get_letterhead(self.company_id, "hr_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "emp_name": r["emp_name"],
                    "type": r["type"],
                    "start": r["start"],
                    "end": r["end"],
                    "days": f"{r['days']:.1f}",
                    "status": r["status"],
                    "reason": r["reason"][:50],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("emp_name", "الموظف", 25, "RIGHT"),
                ("type", "النوع", 15, "CENTER"),
                ("start", "من", 15, "CENTER"),
                ("end", "إلى", 15, "CENTER"),
                ("days", "الأيام", 10, "CENTER"),
                ("status", "الحالة", 15, "CENTER"),
                ("reason", "السبب", 30, "RIGHT"),
            ]

            total_days = sum(r["days"] for r in self._rows_data)
            totals_data = [
                ("عدد الإجازات", len(self._rows_data), False),
                ("إجمالي الأيام", f"{total_days:.1f}", True),
            ]

            signatures = [
                "مدير الموارد البشرية",
                "المدير المالي",
            ]

            qr_data = f"LEAVES|TOTAL_DAYS:{total_days:.1f}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير الإجازات",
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
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "الإجازات", "leaves_report")
# ============================================================
# 4. تقرير السلف
# ============================================================
class LoansReportTab:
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

        tk.Label(filter_frame, text="الحالة:", bg=c["bg"]).pack(side="right", padx=5)
        self.status_var = tk.StringVar(value="الكل")
        ttk.Combobox(
            filter_frame, textvariable=self.status_var,
            values=["الكل", "draft", "active", "paid", "cancelled"],
            state="readonly", width=18
        ).pack(side="right", padx=5)

        make_button(filter_frame, "🔄 عرض", self._refresh, "primary").pack(side="left", padx=5)
        make_button(filter_frame, "🖨️ طباعة PDF", self._print_pdf, "success").pack(side="left", padx=5)
        make_button(filter_frame, "📊 Excel", self._export_excel, "info").pack(side="left", padx=5)

        cols = ("الموظف", "رقم السلفة", "التاريخ", "المبلغ",
                "القسط", "عدد الأقساط", "المدفوع", "المتبقي", "الحالة")
        self.tree = make_tree(
            self.parent, cols,
            [180, 110, 100, 110, 100, 90, 110, 110, 90], 20
        )
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        self.summary_label = tk.Label(
            self.parent, text="عدد السلف: 0 | إجمالي المبالغ: 0.00 | المتبقي: 0.00",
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
                SELECT l.id, l.loan_no, l.loan_date, l.loan_amount,
                       l.installment_amount, l.installments_count,
                       l.paid_amount, l.remaining_amount, l.status,
                       e.name AS emp_name
                FROM loans l
                LEFT JOIN employees e ON l.employee_id = e.id
                WHERE l.company_id = ? AND l.is_deleted = 0
            """
            params = [self.company_id]

            if self.status_var.get() != "الكل":
                sql += " AND l.status = ?"
                params.append(self.status_var.get())

            sql += " ORDER BY l.loan_date DESC"

            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            status_map = {
                "draft": "مسودة", "active": "نشط",
                "paid": "مسدّد", "cancelled": "ملغى"
            }

            total_amount = 0
            total_remaining = 0
            for row in rows:
                amount = float(row["loan_amount"] or 0)
                remaining = float(row["remaining_amount"] or 0)
                total_amount += amount
                total_remaining += remaining

                self.tree.insert("", "end", iid=row["id"], values=(
                    row["emp_name"] or "-",
                    row["loan_no"],
                    row["loan_date"],
                    f"{amount:,.2f}",
                    f"{float(row['installment_amount'] or 0):,.2f}",
                    f"{int(row['installments_count'] or 0)}",
                    f"{float(row['paid_amount'] or 0):,.2f}",
                    f"{remaining:,.2f}",
                    status_map.get(row["status"], row["status"]),
                ))

                self._rows_data.append({
                    "emp_name": row["emp_name"] or "-",
                    "loan_no": row["loan_no"],
                    "loan_date": row["loan_date"],
                    "amount": amount,
                    "installment": float(row["installment_amount"] or 0),
                    "count": int(row["installments_count"] or 0),
                    "paid": float(row["paid_amount"] or 0),
                    "remaining": remaining,
                    "status": status_map.get(row["status"], row["status"]),
                })

            self.summary_label.config(
                text=f"عدد السلف: {len(self._rows_data)} | "
                     f"إجمالي المبالغ: {total_amount:,.2f} | "
                     f"المتبقي: {total_remaining:,.2f}"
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
            letterhead = get_letterhead(self.company_id, "hr_report", conn)
            conn.close()

            lines_data = []
            for idx, r in enumerate(self._rows_data, 1):
                lines_data.append({
                    "#": idx,
                    "emp_name": r["emp_name"],
                    "loan_no": r["loan_no"],
                    "loan_date": r["loan_date"],
                    "amount": fmt_num(r["amount"]),
                    "installment": fmt_num(r["installment"]),
                    "count": str(r["count"]),
                    "paid": fmt_num(r["paid"]),
                    "remaining": fmt_num(r["remaining"]),
                    "status": r["status"],
                })

            columns = [
                ("#", "#", 6, "CENTER"),
                ("emp_name", "الموظف", 25, "RIGHT"),
                ("loan_no", "رقم السلفة", 15, "CENTER"),
                ("loan_date", "التاريخ", 15, "CENTER"),
                ("amount", "المبلغ", 15, "CENTER"),
                ("installment", "القسط", 12, "CENTER"),
                ("count", "عدد الأقساط", 10, "CENTER"),
                ("paid", "المدفوع", 15, "CENTER"),
                ("remaining", "المتبقي", 15, "CENTER"),
                ("status", "الحالة", 12, "CENTER"),
            ]

            total_amount = sum(r["amount"] for r in self._rows_data)
            total_remaining = sum(r["remaining"] for r in self._rows_data)
            totals_data = [
                ("عدد السلف", len(self._rows_data), False),
                ("إجمالي المبالغ", total_amount, False),
                ("إجمالي المتبقي", total_remaining, True),
            ]

            signatures = [
                "مدير الموارد البشرية",
                "المدير المالي",
            ]

            qr_data = f"LOANS|TOTAL:{fmt_num(total_amount)}|REMAINING:{fmt_num(total_remaining)}"

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير السلف",
                doc_header_fields=[
                    ("الحالة", self.status_var.get()),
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
            messagebox.showerror("خطأ", f"فشل: {e}", parent=self.app)

    def _export_excel(self):
        export_tree_to_excel(self.tree, "السلف", "loans_report")