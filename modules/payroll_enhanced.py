# -*- coding: utf-8 -*-
"""
Factory v3 — Enhanced Payroll (v2.0)
=====================================
- حساب التأمينات تلقائياً (نسبة من الأساسي).
- حساب ضريبة الدخل (حسب الشرائح).
- بدلات (سكن، مواصلات، طعام).
- خصم السلف التلقائي.
- صرف جزئي.
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, setup_dynamic_window


# ============================================================
# ثوابت الضرائب والتأمينات (مصر 2026)
# ============================================================
INSURANCE_RATE_EMPLOYEE = 0.11  # 11% من الأساسي (حصة الموظف)
INSURANCE_RATE_EMPLOYER = 0.1875  # 18.75% (حصة الشركة)
INSURANCE_MIN_SALARY = 1700  # الحد الأدنى للتأمين
INSURANCE_MAX_SALARY = 10900  # الحد الأقصى للتأمين


def calculate_income_tax(monthly_income):
    """
    حساب ضريبة الدخل الشهرية (مصر 2026).
    الشرائح السنوية:
    - 0 - 30,000: 0%
    - 30,001 - 45,000: 10%
    - 45,001 - 60,000: 15%
    - 60,001 - 200,000: 20%
    - 200,001 - 400,000: 22.5%
    - > 400,000: 25%
    """
    # تحويل إلى سنوي
    annual = monthly_income * 12

    # خصم الإعفاء الشخصي (9,000 جنيه/سنة)
    annual_taxable = max(0, annual - 9000)

    tax = 0
    if annual_taxable <= 30000:
        tax = 0
    elif annual_taxable <= 45000:
        tax = (annual_taxable - 30000) * 0.10
    elif annual_taxable <= 60000:
        tax = 1500 + (annual_taxable - 45000) * 0.15
    elif annual_taxable <= 200000:
        tax = 1500 + 2250 + (annual_taxable - 60000) * 0.20
    elif annual_taxable <= 400000:
        tax = 1500 + 2250 + 28000 + (annual_taxable - 200000) * 0.225
    else:
        tax = 1500 + 2250 + 28000 + 45000 + (annual_taxable - 400000) * 0.25

    # تحويل إلى شهري
    monthly_tax = tax / 12
    return round(monthly_tax, 2)


def calculate_insurance(basic_salary):
    """حساب التأمينات (حصة الموظف) شهرياً."""
    insurable = max(INSURANCE_MIN_SALARY, min(basic_salary, INSURANCE_MAX_SALARY))
    return round(insurable * INSURANCE_RATE_EMPLOYEE, 2)


class EnhancedPayrollDialog(tk.Toplevel):
    """نافذة إنشاء / تعديل كشف راتب — محسّنة."""

    def __init__(self, app, company_id, on_save, payroll_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.payroll_id = payroll_id

        c = get_colors()
        setup_dynamic_window(self, "كشف راتب" if payroll_id else "كشف راتب جديد", 800, 750)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._emp_map = {}
        self._load_lookups()
        self._build(c)

        if payroll_id:
            self._load(payroll_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name, basic_salary, allowances, deductions, insurance_amount
            FROM employees
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._emp_map = {
            r["name"]: dict(r) for r in cur.fetchall()
        }
        conn.close()

    def _build(self, c):
        # Header
        header = tk.Frame(self, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="💰 كشف راتب محسّن",
            bg=c["primary"], fg="white", font=("Arial", 14, "bold")
        ).pack(pady=10)

        # Body
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        # الموظف + الشهر
        tk.Label(f, text="الموظف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.emp_var = tk.StringVar()
        self.emp_combo = ttk.Combobox(
            f, textvariable=self.emp_var,
            values=list(self._emp_map.keys()),
            state="readonly", width=40
        )
        self.emp_combo.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.emp_combo.bind("<<ComboboxSelected>>", lambda e: self._on_emp_change())

        tk.Label(f, text="الشهر *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.month_var = tk.StringVar(value=datetime.now().strftime("%m/%Y"))
        tk.Entry(f, textvariable=self.month_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        # الإيرادات
        tk.Label(f, text="📊 الإيرادات", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 11, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=5, pady=10)
        r += 1

        # الأساسي
        tk.Label(f, text="الراتب الأساسي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.basic_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.basic_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.basic_var.trace_add("write", lambda *a: self._calc())

        tk.Label(f, text="العمل الإضافي:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.ot_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.ot_var, width=20).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        self.ot_var.trace_add("write", lambda *a: self._calc())
        r += 1

        # البدلات
        tk.Label(f, text="بدل سكن:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.housing_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.housing_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.housing_var.trace_add("write", lambda *a: self._calc())

        tk.Label(f, text="بدل مواصلات:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.transport_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.transport_var, width=20).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        self.transport_var.trace_add("write", lambda *a: self._calc())
        r += 1

        tk.Label(f, text="بدل طعام:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.food_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.food_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.food_var.trace_add("write", lambda *a: self._calc())

        tk.Label(f, text="بدلات أخرى:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.other_allow_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.other_allow_var, width=20).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        self.other_allow_var.trace_add("write", lambda *a: self._calc())
        r += 1

        # الخصومات
        tk.Label(f, text="📉 الخصومات", bg=c["bg"], fg=c["danger"],
                 font=("Arial", 11, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=5, pady=10)
        r += 1

        # التأمينات (تلقائي)
        tk.Label(f, text="التأمينات (11%):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.insurance_var = tk.StringVar(value="0")
        ins_entry = tk.Entry(f, textvariable=self.insurance_var, width=20, state="readonly")
        ins_entry.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        tk.Label(f, text="(تلقائي من الأساسي)", bg=c["bg"], fg="gray",
                 font=("Arial", 8)).grid(row=r, column=2, sticky="w", padx=5, pady=5)
        r += 1

        # ضريبة الدخل (تلقائي)
        tk.Label(f, text="ضريبة الدخل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.tax_var = tk.StringVar(value="0")
        tax_entry = tk.Entry(f, textvariable=self.tax_var, width=20, state="readonly")
        tax_entry.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        tk.Label(f, text="(تلقائي حسب الشرائح)", bg=c["bg"], fg="gray",
                 font=("Arial", 8)).grid(row=r, column=2, sticky="w", padx=5, pady=5)
        r += 1

        # خصم السلف (تلقائي من جدول loans)
        tk.Label(f, text="خصم السلف:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.loans_var = tk.StringVar(value="0")
        loans_entry = tk.Entry(f, textvariable=self.loans_var, width=20, state="readonly")
        loans_entry.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        tk.Label(f, text="(تلقائي من الأقساط)", bg=c["bg"], fg="gray",
                 font=("Arial", 8)).grid(row=r, column=2, sticky="w", padx=5, pady=5)
        r += 1

        # خصومات أخرى
        tk.Label(f, text="خصومات أخرى:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.other_ded_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.other_ded_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.other_ded_var.trace_add("write", lambda *a: self._calc())
        r += 1

        # Net
        tk.Label(f, text="💰 صافي الراتب:", bg=c["bg"], fg=c["success"],
                 font=("Arial", 14, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=15)
        self.net_var = tk.StringVar(value="0")
        net_entry = tk.Entry(f, textvariable=self.net_var, width=25, state="readonly",
                              font=("Arial", 14, "bold"))
        net_entry.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=15)
        r += 1

        # الأزرار
        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _on_emp_change(self):
        emp_name = self.emp_var.get()
        if emp_name in self._emp_map:
            emp = self._emp_map[emp_name]
            self.basic_var.set(str(emp.get("basic_salary") or 0))
            self._calc()

    def _calc(self):
        """حساب تلقائي للتأمينات والضريبة والصافي."""
        try:
            basic = float(self.basic_var.get() or 0)
            ot = float(self.ot_var.get() or 0)
            housing = float(self.housing_var.get() or 0)
            transport = float(self.transport_var.get() or 0)
            food = float(self.food_var.get() or 0)
            other_allow = float(self.other_allow_var.get() or 0)
            other_ded = float(self.other_ded_var.get() or 0)
        except ValueError:
            return

        # حساب التأمينات
        insurance = calculate_insurance(basic)
        self.insurance_var.set(f"{insurance:.2f}")

        # حساب ضريبة الدخل
        total_income = basic + housing + transport + food + other_allow
        tax = calculate_income_tax(total_income)
        self.tax_var.set(f"{tax:.2f}")

        # خصم السلف (من جدول loans)
        loans_ded = 0
        emp_name = self.emp_var.get()
        if emp_name in self._emp_map:
            emp_id = self._emp_map[emp_name]["id"]
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT COALESCE(installment_amount, 0) AS inst
                FROM loans
                WHERE company_id=? AND employee_id=? AND status='active'
            """, (self.company_id, emp_id))
            row = cur.fetchone()
            if row:
                loans_ded = float(row["inst"] or 0)
            conn.close()
        self.loans_var.set(f"{loans_ded:.2f}")

        # الصافي
        total_additions = basic + ot + housing + transport + food + other_allow
        total_deductions = insurance + tax + loans_ded + other_ded
        net = total_additions - total_deductions
        self.net_var.set(f"{net:.2f}")

    def _load(self, pid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT p.*, e.name AS emp_name
            FROM payroll p
            LEFT JOIN employees e ON p.employee_id = e.id
            WHERE p.id=?
        """, (pid,))
        row = cur.fetchone()
        conn.close()
        if not row:
            self.destroy()
            return
        self.emp_var.set(row["emp_name"] or "")
        self.month_var.set(row["payroll_month"] or "")
        self.basic_var.set(str(row["basic_salary"] or 0))
        self.ot_var.set(str(row["overtime_amount"] or 0))
        
        # [P18] Load separate Allowances
        h_val = row["housing_allowance"] if "housing_allowance" in row.keys() else 0.0
        t_val = row["transport_allowance"] if "transport_allowance" in row.keys() else 0.0
        f_val = row["food_allowance"] if "food_allowance" in row.keys() else 0.0
        
        self.housing_var.set(str(h_val or 0))
        self.transport_var.set(str(t_val or 0))
        self.food_var.set(str(f_val or 0))
        
        total_allow = float(row["allowances"] or 0)
        other_allow = total_allow - (float(h_val or 0) + float(t_val or 0) + float(f_val or 0))
        if other_allow < 0: other_allow = 0
        self.other_allow_var.set(str(other_allow))
            
        tax_amt = float(row["tax_amount"] or 0) if "tax_amount" in row.keys() else 0.0
        total_ded = float(row["deductions"] or 0)
        other_ded = total_ded - tax_amt
        if other_ded < 0: other_ded = 0
        self.other_ded_var.set(str(other_ded))
        
        self._calc()

    def _save(self):
        emp_name = self.emp_var.get()
        if not emp_name or emp_name not in self._emp_map:
            messagebox.showwarning("تنبيه", "اختر الموظف", parent=self)
            return

        emp_id = self._emp_map[emp_name]["id"]
        month_str = self.month_var.get().strip()
        try:
            mm, yyyy = month_str.split("/")
            month_num = int(mm)
            year_num = int(yyyy)
        except Exception:
            messagebox.showwarning("تنبيه", "صيغة الشهر: MM/YYYY", parent=self)
            return

        try:
            basic = float(self.basic_var.get() or 0)
            ot = float(self.ot_var.get() or 0)
            housing = float(self.housing_var.get() or 0)
            transport = float(self.transport_var.get() or 0)
            food = float(self.food_var.get() or 0)
            other_allow = float(self.other_allow_var.get() or 0)
            insurance = float(self.insurance_var.get() or 0)
            tax = float(self.tax_var.get() or 0)
            loans_ded = float(self.loans_var.get() or 0)
            other_ded = float(self.other_ded_var.get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "قيم غير صحيحة", parent=self)
            return

        allowances = housing + transport + food + other_allow
        deductions = tax + other_ded
        net = basic + allowances + ot - deductions - insurance - loans_ded

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.payroll_id:
                cur.execute("""
                    UPDATE payroll SET
                        basic_salary=?, allowances=?, overtime_amount=?,
                        deductions=?, tax_amount=?, insurance_amount=?, loans_deduction=?,
                        net_salary=?, housing_allowance=?, transport_allowance=?, food_allowance=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (basic, allowances, ot, deductions, tax, insurance, loans_ded, net, housing, transport, food, self.payroll_id))
            else:
                # رقم الكشف
                cur.execute("""
                    SELECT COALESCE(MAX(CAST(SUBSTR(payroll_no, 6) AS INTEGER)), 0) + 1
                    FROM payroll
                    WHERE company_id=? AND payroll_no LIKE ?
                """, (self.company_id, f"PRL-{year_num}{month_num:02d}-%"))
                seq = cur.fetchone()[0]
                payroll_no = f"PRL-{year_num}{month_num:02d}-{str(seq).zfill(4)}"

                cur.execute("""
                    INSERT INTO payroll
                    (company_id, payroll_no, employee_id, payroll_month,
                     payroll_year, payroll_month_num, basic_salary, allowances,
                     overtime_amount, deductions, tax_amount, insurance_amount, loans_deduction,
                     net_salary, status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, payroll_no, emp_id,
                    f"{month_num:02d}/{year_num}", year_num, month_num,
                    basic, allowances, ot, deductions, tax, insurance, loans_ded, net,
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم حفظ كشف الراتب", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)