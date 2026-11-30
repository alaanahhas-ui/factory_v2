# -*- coding: utf-8 -*-
"""
Factory v3 — Payroll Batch Dialog (v1.0)
=========================================
كشف مجمّع للرواتب مع:
- Checkbox لكل موظف (Select All / Clear All).
- فلترة حسب الإدارة والقسم.
- استبعاد من صُرف له راتب كامل في نفس الشهر.
- احتساب الجزء غير المصروف (للصرف الجزئي).
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button
from modules.payroll_enhanced import calculate_insurance, calculate_income_tax


class PayrollBatchDialog(tk.Toplevel):
    """نافذة كشف الرواتب المجمّع."""

    def __init__(self, app, company_id, on_save):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save

        c = get_colors()
        self.configure(bg=c["bg"])
        self.title("💰 كشف رواتب مجمّع")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = int(sw * 0.90)
        h = int(sh * 0.90)
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.transient(app)
        self.grab_set()

        self._dept_map = {}
        self._section_map = {}
        self._employees = []
        self._all_employees = []
        self._selected = {}

        self._load_lookups()
        self._build(c)
        self._refresh()

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM departments
            WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name
        """, (self.company_id,))
        self._dept_map = {"الكل": None}
        for r in cur.fetchall():
            self._dept_map[r["name"]] = r["id"]

        cur.execute("""
            SELECT id, name FROM sections
            WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name
        """, (self.company_id,))
        self._section_map = {"الكل": None}
        for r in cur.fetchall():
            self._section_map[r["name"]] = r["id"]
        conn.close()

    def _build(self, c):
        # Header
        header = tk.Frame(self, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="💰 كشف الرواتب المجمّع",
            bg=c["primary"], fg="white", font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        # Toolbar
        toolbar = tk.Frame(self, bg=c["bg"], height=50)
        toolbar.pack(fill="x", padx=10, pady=8)
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text="الشهر:", bg=c["bg"]).pack(side="right", padx=5)
        self.month_var = tk.StringVar(value=datetime.now().strftime("%m/%Y"))
        tk.Entry(toolbar, textvariable=self.month_var, width=10).pack(side="right", padx=5)

        tk.Label(toolbar, text="الإدارة:", bg=c["bg"]).pack(side="right", padx=5)
        self.dept_var = tk.StringVar(value="الكل")
        dept_cb = ttk.Combobox(
            toolbar, textvariable=self.dept_var,
            values=list(self._dept_map.keys()),
            state="readonly", width=20
        )
        dept_cb.pack(side="right", padx=5)
        dept_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        tk.Label(toolbar, text="القسم:", bg=c["bg"]).pack(side="right", padx=5)
        self.section_var = tk.StringVar(value="الكل")
        section_cb = ttk.Combobox(
            toolbar, textvariable=self.section_var,
            values=list(self._section_map.keys()),
            state="readonly", width=20
        )
        section_cb.pack(side="right", padx=5)
        section_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=5)
        make_button(toolbar, "☑️ تحديد الكل", self._select_all, "info", 14).pack(side="left", padx=5)
        make_button(toolbar, "☐ إلغاء التحديد", self._clear_all, "warning", 14).pack(side="left", padx=5)

        # Body: Treeview
        body = tk.Frame(self, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=10, pady=5)

        cols = (
            "✓", "ID", "الاسم", "الإدارة", "القسم", "الأساسي",
            "البدلات", "إضافي", "خصومات", "تأمينات", "ضريبة", "سلف", "الصافي", "الحالة"
        )
        widths = [40, 50, 180, 120, 120, 100, 100, 80, 80, 80, 80, 80, 110, 100]

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="white", foreground="black", rowheight=26)
        style.configure("Treeview.Heading", background=c["primary"],
                        foreground="white", font=("Arial", 10, "bold"))

        self.tree = ttk.Treeview(body, columns=cols, show="headings", height=20)
        for col, w in zip(cols, widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=w, anchor="center")

        vsb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True, side="right")

        self.tree.bind("<Button-1>", self._on_click)

        # Bottom
        bottom = tk.Frame(self, bg=c["bg"], height=50)
        bottom.pack(fill="x", padx=10, pady=8)
        bottom.pack_propagate(False)

        self.summary_label = tk.Label(
            bottom, text="عدد الموظفين: 0 | المحدد: 0",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")
        )
        self.summary_label.pack(side="right", padx=10)

        make_button(bottom, "💾 إصدار كشوف الرواتب", self._save, "success", 22).pack(side="left", padx=5)
        make_button(bottom, "❌ إلغاء", self.destroy, "danger", 15).pack(side="left", padx=5)

    def _refresh(self):
        """تحميل الموظفين مع حساباتهم."""
        for r in self.tree.get_children():
            self.tree.delete(r)
        self._employees = []
        self._selected = {}

        dept_id = self._dept_map.get(self.dept_var.get())
        section_id = self._section_map.get(self.section_var.get())

        conn = get_conn()
        cur = conn.cursor()

        sql = """
            SELECT e.id, e.name, e.basic_salary, e.allowances, e.deductions,
                   e.insurance_amount,
                   d.name AS dept_name, s.name AS section_name
            FROM employees e
            LEFT JOIN departments d ON e.department_id = d.id
            LEFT JOIN sections s ON e.section_id = s.id
            WHERE e.company_id = ? AND e.is_deleted = 0 AND e.is_active = 1
        """
        params = [self.company_id]
        if dept_id:
            sql += " AND e.department_id = ?"
            params.append(dept_id)
        if section_id:
            sql += " AND e.section_id = ?"
            params.append(section_id)
        sql += " ORDER BY e.name"

        cur.execute(sql, params)
        employees = cur.fetchall()

        # الشهر المحدد
        try:
            mm, yyyy = self.month_var.get().split("/")
            month_num = int(mm)
            year_num = int(yyyy)
        except Exception:
            messagebox.showwarning("تنبيه", "صيغة الشهر: MM/YYYY", parent=self)
            conn.close()
            return

        for emp in employees:
            emp = dict(emp)
            basic = float(emp["basic_salary"] or 0)
            allowances = float(emp["allowances"] or 0)

            # حساب التأمينات والضريبة
            insurance = calculate_insurance(basic)
            tax = calculate_income_tax(basic + allowances)

            # خصم السلف
            cur.execute("""
                SELECT COALESCE(installment_amount, 0) AS inst
                FROM loans
                WHERE company_id=? AND employee_id=? AND status='active'
            """, (self.company_id, emp["id"]))
            loans_row = cur.fetchone()
            loans_ded = float(loans_row["inst"]) if loans_row else 0.0

            # إضافي (من الحضور)
            cur.execute("""
                SELECT COALESCE(SUM(overtime_hours), 0) AS ot
                FROM attendance
                WHERE employee_id=? AND is_deleted=0
                  AND strftime('%m', attendance_date)=?
                  AND strftime('%Y', attendance_date)=?
            """, (emp["id"], f"{month_num:02d}", str(year_num)))
            ot_hours = float(cur.fetchone()["ot"] or 0)
            hourly = basic / (30 * 8) if basic > 0 else 0
            ot_amount = ot_hours * hourly * 1.5

            net = basic + allowances + ot_amount - tax - insurance - loans_ded - float(emp["deductions"] or 0)

            # حالة الصرف السابق
            cur.execute("""
                SELECT status, net_salary FROM payroll
                WHERE company_id=? AND employee_id=?
                  AND payroll_year=? AND payroll_month_num=?
                  AND is_deleted=0
            """, (self.company_id, emp["id"], year_num, month_num))
            prev = cur.fetchone()
            if prev:
                if prev["status"] == "paid":
                    status = "✅ مدفوع بالكامل"
                    net = 0
                elif prev["status"] == "posted":
                    status = "📌 مرحّل"
                else:
                    status = "📝 مسودة"
            else:
                status = "🆕 جديد"

            emp["insurance"] = insurance
            emp["tax"] = tax
            emp["loans"] = loans_ded
            emp["ot"] = ot_amount
            emp["net"] = net
            emp["status"] = status

            self._employees.append(emp)

            iid = str(emp["id"])
            self._selected[iid] = False

            self.tree.insert("", "end", iid=iid, values=(
                "☐", emp["id"], emp["name"],
                emp["dept_name"] or "-", emp["section_name"] or "-",
                f"{basic:,.2f}", f"{allowances:,.2f}", f"{ot_amount:,.2f}",
                f"{float(emp['deductions'] or 0):,.2f}",
                f"{insurance:,.2f}", f"{tax:,.2f}", f"{loans_ded:,.2f}",
                f"{net:,.2f}", status
            ))

        conn.close()
        self._update_summary()

    def _on_click(self, event):
        """عند النقر على صف — تبديل حالة الـ Checkbox."""
        item = self.tree.identify_row(event.y)
        if not item:
            return

        # تبديل
        current = self._selected.get(item, False)
        new = not current
        self._selected[item] = new

        # تحديث القيمة
        values = list(self.tree.item(item, "values"))
        values[0] = "☑" if new else "☐"
        self.tree.item(item, values=values)

        self._update_summary()

    def _select_all(self):
        for iid in self._selected:
            self._selected[iid] = True
            values = list(self.tree.item(iid, "values"))
            values[0] = "☑"
            self.tree.item(iid, values=values)
        self._update_summary()

    def _clear_all(self):
        for iid in self._selected:
            self._selected[iid] = False
            values = list(self.tree.item(iid, "values"))
            values[0] = "☐"
            self.tree.item(iid, values=values)
        self._update_summary()

    def _update_summary(self):
        selected_count = sum(1 for v in self._selected.values() if v)
        self.summary_label.config(
            text=f"عدد الموظفين: {len(self._employees)} | المحدد: {selected_count}"
        )

    def _save(self):
        """إصدار كشوف رواتب للمحددين."""
        selected = [e for e in self._employees if self._selected.get(str(e["id"]), False)]
        if not selected:
            messagebox.showwarning("تنبيه", "اختر موظفاً واحداً على الأقل", parent=self)
            return

        try:
            mm, yyyy = self.month_var.get().split("/")
            month_num = int(mm)
            year_num = int(yyyy)
        except Exception:
            messagebox.showwarning("تنبيه", "صيغة الشهر: MM/YYYY", parent=self)
            return

        conn = get_conn()
        cur = conn.cursor()
        created = 0
        skipped = 0

        try:
            for emp in selected:
                # منع التكرار (إذا كان مدفوعاً بالكامل)
                cur.execute("""
                    SELECT id, status FROM payroll
                    WHERE company_id=? AND employee_id=?
                      AND payroll_year=? AND payroll_month_num=?
                      AND is_deleted=0
                """, (self.company_id, emp["id"], year_num, month_num))
                existing = cur.fetchone()
                if existing and existing["status"] == "paid":
                    skipped += 1
                    continue

                # رقم الكشف
                cur.execute("""
                    SELECT COUNT(*) FROM payroll
                    WHERE company_id=? AND payroll_no LIKE ?
                """, (self.company_id, f"PRL-{year_num}{month_num:02d}-%"))
                seq = cur.fetchone()[0] + 1
                payroll_no = f"PRL-{year_num}{month_num:02d}-{str(seq).zfill(4)}"

                # التأكد من عدم التكرار
                while True:
                    cur.execute("SELECT id FROM payroll WHERE company_id=? AND payroll_no=?",
                                (self.company_id, payroll_no))
                    if not cur.fetchone():
                        break
                    seq += 1
                    payroll_no = f"PRL-{year_num}{month_num:02d}-{str(seq).zfill(4)}"

                basic = float(emp["basic_salary"] or 0)
                allowances = float(emp["allowances"] or 0)
                insurance = emp["insurance"]
                tax = emp["tax"]
                loans_ded = emp["loans"]
                ot = emp["ot"]
                other_ded = float(emp["deductions"] or 0)
                net = emp["net"]

                if existing:
                    # تحديث الكشف الموجود
                    cur.execute("""
                        UPDATE payroll SET
                            basic_salary=?, allowances=?, overtime_amount=?,
                            deductions=?, tax_amount=?, insurance_amount=?, loans_deduction=?,
                            net_salary=?, updated_at=CURRENT_TIMESTAMP
                        WHERE id=?
                    """, (basic, allowances, ot, tax + other_ded, tax,
                          insurance, loans_ded, net, existing["id"]))
                else:
                    # إنشاء كشف جديد
                    cur.execute("""
                        INSERT INTO payroll
                        (company_id, payroll_no, employee_id, payroll_month,
                         payroll_year, payroll_month_num, basic_salary, allowances,
                         overtime_amount, deductions, tax_amount, insurance_amount,
                         loans_deduction, net_salary, status)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft')
                    """, (
                        self.company_id, payroll_no, emp["id"],
                        f"{month_num:02d}/{year_num}", year_num, month_num,
                        basic, allowances, ot, tax + other_ded, tax,
                        insurance, loans_ded, net,
                    ))
                created += 1

            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
            return
        finally:
            conn.close()

        messagebox.showinfo(
            "تم",
            f"✅ تم إصدار {created} كشف راتب\n"
            f"⏭️ تم تخطي {skipped} (مدفوع بالكامل)",
            parent=self
        )
        self.destroy()
        self.on_save()