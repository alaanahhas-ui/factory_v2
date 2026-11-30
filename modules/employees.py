# -*- coding: utf-8 -*-
"""
Factory v3 — HR Module (v4.0 — Full Odoo Style)
================================================
إدارة الموارد البشرية — نسخة كاملة 100%.

التابات:
1. 🏢 الإدارات (departments) — List + Form
2. 📂 الأقسام (sections) — List + Form
3. 👤 الموظفين (employees) — List + Form كامل (كل الحقول الـ 27)
4. 📅 الحضور والانصراف (attendance) — List + Form
5. 🏖️ الإجازات (leaves) — List + Form
6. 💰 الرواتب (payroll) — List + Form + ترحيل
7. 💳 السلف (loans) — List + Form + ترحيل

المبادئ:
- ✅ Soft delete (is_deleted=1) بدلاً من DELETE
- ✅ استخدام post_payroll من accounting_engine
- ✅ idempotent: منع الترحيل المزدوج
- ✅ Odoo-style UI (Header + Toolbar + Treeview + Status)
- ✅ حقول كاملة (contract_type, gender, emergency_contact, bank_id, insurance_number...)

Author: Factory v3 Team
Date: 2026-10-25
Version: 4.0
"""

import os
import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    bind_windows_shortcuts, attach_standard_events, generate_code_safe,
    build_standard_screen, enable_tab_drag_drop,
)
from core.accounting_engine import post_payroll
from modules.payroll_enhanced import EnhancedPayrollDialog, calculate_insurance, calculate_income_tax
from modules.payroll_batch_dialog import PayrollBatchDialog


# ============================================================
# CONSTANTS
# ============================================================
CONTRACT_TYPE_LABELS = {
    "full_time": "دوام كامل",
    "part_time": "دوام جزئي",
    "contract": "عقد",
}
GENDER_LABELS = {"male": "ذكر", "female": "أنثى"}
MARITAL_STATUS_LABELS = {
    "single": "أعزب",
    "married": "متزوج",
    "divorced": "مطلق",
    "widowed": "أرمل",
}
LEAVE_TYPE_LABELS = {
    "annual": "سنوية",
    "sick": "مرضية",
    "unpaid": "بدون أجر",
    "maternity": "أمومة",
    "paternity": "أبوة",
    "emergency": "طارئة",
}
LEAVE_STATUS_LABELS = {
    "pending": "معلّقة",
    "approved": "موافق عليها",
    "rejected": "مرفوضة",
    "cancelled": "ملغاة",
}
ATTENDANCE_STATUS_LABELS = {
    "present": "حاضر",
    "absent": "غائب",
    "leave": "إجازة",
    "holiday": "عطلة",
    "weekend": "نهاية أسبوع",
}
PAYROLL_STATUS_LABELS = {
    "draft": "مسودة",
    "posted": "مرحّل",
    "paid": "مدفوع",
    "cancelled": "ملغى",
}
LOAN_STATUS_LABELS = {
    "draft": "مسودة",
    "active": "نشط",
    "paid": "مسدّد",
    "cancelled": "ملغى",
}


# ============================================================
# MAIN MODULE (Container)
# ============================================================
class HRModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="👥 الموارد البشرية",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold"),
        ).pack(side="right", padx=20, pady=10)

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # Tab 1: Departments
        tab_depts = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_depts, text="🏢 الإدارات")
        DepartmentsTab(self.app, self.company_id, tab_depts).build()

        # Tab 2: Sections
        tab_sections = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_sections, text="📂 الأقسام")
        SectionsTab(self.app, self.company_id, tab_sections).build()

        # Tab 3: Employees
        tab_employees = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_employees, text="👤 الموظفين")
        EmployeesTab(self.app, self.company_id, tab_employees).build()

        # Tab 4: Attendance
        tab_att = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_att, text="📅 الحضور والانصراف")
        AttendanceTab(self.app, self.company_id, tab_att).build()

        # Tab 5: Leaves
        tab_leaves = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_leaves, text="🏖️ الإجازات")
        LeavesTab(self.app, self.company_id, tab_leaves).build()

        # Tab 6: Payroll
        tab_payroll = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_payroll, text="💰 الرواتب")
        PayrollTab(self.app, self.company_id, tab_payroll).build()

        # Tab 7: Loans
        tab_loans = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_loans, text="💳 السلف")
        LoansTab(self.app, self.company_id, tab_loans).build()

        # Tab 8: Reports
        try:
            from modules.hr_reports import HRReportsModule
            tab_reports = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(tab_reports, text="📊 التقارير")
            HRReportsModule(self.app).show(parent=tab_reports)
        except Exception as e:
            tk.Label(tab_loans, text=f"⚠️ التقارير غير متوفرة: {e}",
                     bg=c["bg"], fg="red").pack()

        # --- HR EXTENSIONS ---
        try:
            from modules.hr_extensions import AppraisalsTab, ExpensesTab
            tab_app = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(tab_app, text="📈 تقييم الأداء")
            AppraisalsTab(self.app, self.company_id, tab_app).build()

            tab_exp = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(tab_exp, text="💸 مصاريف الموظفين")
            ExpensesTab(self.app, self.company_id, tab_exp).build()
        except Exception as e:
            print(f"[HR EXT ERROR]: {e}")
        # --------------------

        enable_tab_drag_drop(self.notebook)


# ============================================================
# TAB 1: DEPARTMENTS
# ============================================================
class DepartmentsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "🏢 الإدارات",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None,
        )
        self.status_label = screen["status_label"]

        cols = ("م", "الكود", "الاسم", "الاسم (EN)", "المدير", "نشط")
        widths = [50, 100, 200, 200, 200, 60]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT d.id, d.code, d.name, d.name_en, d.is_active,
                   e.name AS manager_name
            FROM departments d
            LEFT JOIN employees e ON d.manager_id = e.id
            WHERE d.company_id=? AND d.is_deleted=0
            ORDER BY d.code
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} إدارة")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"] or "",
                row["name_en"] or "-",
                row["manager_name"] or "-",
                "✓" if row["is_active"] else "✗",
            ))

    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "الرواتب", "payroll", self.company_id)

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        DepartmentDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إدارة أولاً", parent=self.app)
            return
        DepartmentDialog(self.app, self.company_id, self._refresh, dept_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إدارة أولاً", parent=self.app)
            return
        # تحقق: لا موظفين
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) AS cnt FROM employees
            WHERE department_id=? AND is_deleted=0
        """, (iid,))
        cnt = cur.fetchone()["cnt"]
        conn.close()
        if cnt > 0:
            messagebox.showwarning(
                "تنبيه",
                f"لا يمكن حذف إدارة بها {cnt} موظف. انقلهم أولاً.",
                parent=self.app,
            )
            return
        if not messagebox.askyesno("تأكيد", "حذف الإدارة؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE departments SET is_deleted=1, is_active=0, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


class DepartmentDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, dept_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.dept_id = dept_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل إدارة" if dept_id else "إدارة جديدة", 600, 500,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._mgr_map = {}
        self._load_lookups()
        self._build(c)
        if dept_id:
            self._load_dept(dept_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM employees
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._mgr_map = {"": None}
        for r in cur.fetchall():
            self._mgr_map[r["name"]] = r["id"]
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_var, width=40)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="الاسم (EN):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_en_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_en_var, width=40)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المدير:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.mgr_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.mgr_var,
            values=list(self._mgr_map.keys()), state="readonly", width=40,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=40, height=3)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(
            row=r, column=1, sticky="w", padx=5, pady=6,
        )

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_dept(self, did):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM departments WHERE id=?", (did,))
        d = cur.fetchone()
        if not d:
            conn.close()
            self.destroy()
            return
        self.code_var.set(d["code"] or "")
        self.name_var.set(d["name"] or "")
        self.name_en_var.set(d["name_en"] or "")
        self.notes_text.insert("1.0", d["notes"] or "")
        self.active_var.set(int(d["is_active"] or 1))
        if d["manager_id"]:
            for k, v in self._mgr_map.items():
                if v == d["manager_id"]:
                    self.mgr_var.set(k)
                    break
        conn.close()

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
            return
        mgr_id = self._mgr_map.get(self.mgr_var.get())
        notes = self.notes_text.get("1.0", "end").strip()
        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.dept_id:
                cur.execute("""
                    UPDATE departments SET
                        name=?, name_en=?, manager_id=?, notes=?, is_active=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    name, self.name_en_var.get() or None, mgr_id,
                    notes or None, self.active_var.get(), self.dept_id,
                ))
            else:
                code = self.code_var.get() or generate_code_safe(
                    "departments", "DEPT-", self.company_id, pad=3
                )
                cur.execute("""
                    INSERT INTO departments
                    (company_id, code, name, name_en, manager_id, notes, is_active)
                    VALUES (?,?,?,?,?,?,?)
                """, (
                    self.company_id, code, name,
                    self.name_en_var.get() or None, mgr_id,
                    notes or None, self.active_var.get(),
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 2: SECTIONS
# ============================================================
class SectionsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📂 الأقسام",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None,
        )
        self.status_label = screen["status_label"]

        cols = ("م", "الكود", "الاسم", "الإدارة", "نشط")
        widths = [50, 100, 200, 200, 60]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT s.id, s.code, s.name, s.is_active,
                   d.name AS dept_name
            FROM sections s
            LEFT JOIN departments d ON s.department_id = d.id
            WHERE s.company_id=? AND s.is_deleted=0
            ORDER BY s.code
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} قسم")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"] or "",
                row["dept_name"] or "-",
                "✓" if row["is_active"] else "✗",
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        SectionDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر قسماً أولاً", parent=self.app)
            return
        SectionDialog(self.app, self.company_id, self._refresh, section_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر قسماً أولاً", parent=self.app)
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) AS cnt FROM employees
            WHERE section_id=? AND is_deleted=0
        """, (iid,))
        cnt = cur.fetchone()["cnt"]
        conn.close()
        if cnt > 0:
            messagebox.showwarning(
                "تنبيه",
                f"لا يمكن حذف قسم به {cnt} موظف. انقلهم أولاً.",
                parent=self.app,
            )
            return
        if not messagebox.askyesno("تأكيد", "حذف القسم؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE sections SET is_deleted=1, is_active=0, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


class SectionDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, section_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.section_id = section_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل قسم" if section_id else "قسم جديد", 600, 450,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._dept_map = {}
        self._load_lookups()
        self._build(c)
        if section_id:
            self._load_section(section_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM departments
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._dept_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_var, width=40)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="الإدارة *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.dept_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.dept_var,
            values=list(self._dept_map.keys()), state="readonly", width=40,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(
            row=r, column=1, sticky="w", padx=5, pady=6,
        )

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_section(self, sid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM sections WHERE id=?", (sid,))
        s = cur.fetchone()
        if not s:
            conn.close()
            self.destroy()
            return
        self.code_var.set(s["code"] or "")
        self.name_var.set(s["name"] or "")
        self.active_var.set(int(s["is_active"] or 1))
        if s["department_id"]:
            for k, v in self._dept_map.items():
                if v == s["department_id"]:
                    self.dept_var.set(k)
                    break
        conn.close()

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
            return
        dept_key = self.dept_var.get()
        if not dept_key or dept_key not in self._dept_map:
            messagebox.showwarning("تنبيه", "اختر الإدارة", parent=self)
            return

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.section_id:
                cur.execute("""
                    UPDATE sections SET
                        name=?, department_id=?, is_active=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    name, self._dept_map[dept_key],
                    self.active_var.get(), self.section_id,
                ))
            else:
                code = self.code_var.get() or generate_code_safe(
                    "sections", "SECT-", self.company_id, pad=3
                )
                cur.execute("""
                    INSERT INTO sections
                    (company_id, department_id, code, name, is_active)
                    VALUES (?,?,?,?,?)
                """, (
                    self.company_id, self._dept_map[dept_key], code, name,
                    self.active_var.get(),
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 3: EMPLOYEES (List + Full Form)
# ============================================================
class EmployeesTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "👤 الموظفين",
            self._refresh, self._add, self._edit, self._delete,
            self._print, None, None,
            extra_buttons=[("📤 تصدير CSV", self._export_csv, "info")]
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الكود", "الاسم", "الوظيفة", "الإدارة", "القسم",
            "الراتب الأساسي", "نشط",
        )
        widths = [50, 90, 180, 130, 130, 130, 120, 60]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT e.id, e.code, e.name, e.job_title,
                   e.basic_salary, e.is_active,
                   d.name AS dept_name, s.name AS section_name
            FROM employees e
            LEFT JOIN departments d ON e.department_id = d.id
            LEFT JOIN sections s ON e.section_id = s.id
            WHERE e.company_id=? AND e.is_deleted=0
            ORDER BY e.code
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} موظف")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"] or "",
                row["job_title"] or "-",
                row["dept_name"] or "-", row["section_name"] or "-",
                f"{row['basic_salary'] or 0:,.2f}",
                "✓" if row["is_active"] else "✗",
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        EmployeeDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر موظفاً أولاً", parent=self.app)
            return
        EmployeeDialog(self.app, self.company_id, self._refresh, employee_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر موظفاً أولاً", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الموظف؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE employees SET is_deleted=1, is_active=0, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _print(self):
        # [P10] Print Employees PDF
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "قائمة الموظفين", "employees", self.company_id)

    def _export_csv(self):
        if not self._all_rows:
            messagebox.showinfo("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile=f"employees_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["ID", "الكود", "الاسم", "الوظيفة", "الإدارة",
                            "القسم", "الراتب الأساسي", "نشط"])
                for r in self._all_rows:
                    w.writerow([
                        r["id"], r["code"], r["name"], r["job_title"] or "",
                        r["dept_name"] or "", r["section_name"] or "",
                        r["basic_salary"] or 0,
                        "نعم" if r["is_active"] else "لا",
                    ])
            messagebox.showinfo("تم", f"تم التصدير إلى:\n{path}", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# EMPLOYEE DIALOG (Full Odoo-style)
# ============================================================
class EmployeeDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, employee_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.employee_id = employee_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل موظف" if employee_id else "موظف جديد", 1000, 800,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._dept_map = {}
        self._section_map = {}
        self._bank_map = {}
        self._load_lookups()

        self._build(c)
        if employee_id:
            self._load_employee(employee_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM departments
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._dept_map = {"": None}
        for r in cur.fetchall():
            self._dept_map[r["name"]] = r["id"]

        cur.execute("""
            SELECT id, name FROM sections
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._section_map = {"": None}
        for r in cur.fetchall():
            self._section_map[r["name"]] = r["id"]

        cur.execute("""
            SELECT id, name FROM banks
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._bank_map = {"": None}
        for r in cur.fetchall():
            self._bank_map[r["name"]] = r["id"]

        conn.close()

    def _build(self, c):
        # Buttons
        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=10)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        # Notebook
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_basic = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_basic, text="📋 البيانات الأساسية")
        self._build_basic_tab(tab_basic, c)

        tab_job = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_job, text="💼 الوظيفة")
        self._build_job_tab(tab_job, c)

        tab_finance = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_finance, text="💰 المالية")
        self._build_finance_tab(tab_finance, c)

    def _build_basic_tab(self, parent, c):
        f = tk.Frame(parent, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="الكود:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_var, width=50)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="الاسم (EN):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.name_en_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_en_var, width=50)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الرقم القومي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.nid_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.nid_var, width=20)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تاريخ الميلاد:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.birth_var = tk.StringVar()
        tk.Entry(f, textvariable=self.birth_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الجنس:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.gender_var = tk.StringVar(value="male")
        ttk.Combobox(
            f, textvariable=self.gender_var,
            values=list(GENDER_LABELS.keys()), state="readonly", width=18,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الحالة الاجتماعية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.marital_var = tk.StringVar(value="single")
        ttk.Combobox(
            f, textvariable=self.marital_var,
            values=list(MARITAL_STATUS_LABELS.keys()), state="readonly", width=18,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="📞 جهة الاتصال", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).grid(row=r, column=0, columnspan=2, sticky="w", padx=5, pady=10)
        r += 1

        tk.Label(f, text="الهاتف 1:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.phone_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.phone_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الهاتف 2:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.phone2_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.phone2_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الإيميل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.email_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.email_var, width=50); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="العنوان:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.address_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.address_var, width=50); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="جهة اتصال طارئة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.emg_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.emg_var, width=30); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="هاتف الطارئة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.emg_phone_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.emg_phone_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)

    def _build_job_tab(self, parent, c):
        f = tk.Frame(parent, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="المسمى الوظيفي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.job_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.job_var, width=40); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الإدارة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.dept_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.dept_var, values=list(self._dept_map.keys()), state="readonly", width=38).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="القسم:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.section_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.section_var, values=list(self._section_map.keys()), state="readonly", width=38).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="نوع العقد:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.contract_var = tk.StringVar(value="full_time")
        ttk.Combobox(f, textvariable=self.contract_var, values=list(CONTRACT_TYPE_LABELS.keys()), state="readonly", width=18).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تاريخ التعيين:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.hire_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.hire_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="نهاية العقد:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.contract_end_var = tk.StringVar()
        tk.Entry(f, textvariable=self.contract_end_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=10)

    def _build_finance_tab(self, parent, c):
        f = tk.Frame(parent, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="الراتب الأساسي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.basic_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.basic_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="البدلات:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.allowances_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.allowances_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الخصومات الثابتة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.deductions_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.deductions_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="التأمينات:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.insurance_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.insurance_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="رقم التأمينات:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.insurance_no_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.insurance_no_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="🏦 البيانات البنكية", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).grid(row=r, column=0, columnspan=2, sticky="w", padx=5, pady=10)
        r += 1

        tk.Label(f, text="البنك:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.bank_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.bank_var, values=list(self._bank_map.keys()), state="readonly", width=38).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="رقم الحساب البنكي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.bank_account_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.bank_account_var, width=40); e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=5)
        self.notes_text = tk.Text(f, width=50, height=4)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=5)

    def _load_employee(self, eid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM employees WHERE id=?", (eid,))
        e = cur.fetchone()
        if not e:
            conn.close()
            self.destroy()
            return

        self.code_var.set(e["code"] or "")
        self.name_var.set(e["name"] or "")
        self.name_en_var.set(e["name_en"] or "")
        self.nid_var.set(e["national_id"] or "")
        self.birth_var.set(e["birth_date"] or "")
        self.gender_var.set(e["gender"] or "male")
        self.marital_var.set(e["marital_status"] or "single")
        self.phone_var.set(e["phone"] or "")
        self.phone2_var.set(e["phone2"] or "")
        self.email_var.set(e["email"] or "")
        self.address_var.set(e["address"] or "")
        self.emg_var.set(e["emergency_contact"] or "")
        self.emg_phone_var.set(e["emergency_phone"] or "")
        self.job_var.set(e["job_title"] or "")
        self.contract_var.set(e["contract_type"] or "full_time")
        self.hire_var.set(e["hire_date"] or "")
        self.contract_end_var.set(e["contract_end_date"] or "")
        self.active_var.set(int(e["is_active"] or 1))
        self.basic_var.set(str(e["basic_salary"] or 0))
        self.allowances_var.set(str(e["allowances"] or 0))
        self.deductions_var.set(str(e["deductions"] or 0))
        self.insurance_var.set(str(e["insurance_amount"] or 0))
        self.insurance_no_var.set(e["insurance_number"] or "")
        self.bank_account_var.set(e["bank_account"] or "")
        self.notes_text.insert("1.0", e["notes"] or "")

        for k, v in self._dept_map.items():
            if v == e["department_id"]:
                self.dept_var.set(k); break
        for k, v in self._section_map.items():
            if v == e["section_id"]:
                self.section_var.set(k); break
        for k, v in self._bank_map.items():
            if v == e["bank_id"]:
                self.bank_var.set(k); break
        conn.close()

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
            return
        try:
            basic = float(self.basic_var.get() or 0)
            allowances = float(self.allowances_var.get() or 0)
            deductions = float(self.deductions_var.get() or 0)
            insurance = float(self.insurance_var.get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "القيم المالية يجب أن تكون أرقام", parent=self)
            return

        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.employee_id:
                cur.execute("""
                    UPDATE employees SET
                        name=?, name_en=?, national_id=?, birth_date=?,
                        gender=?, marital_status=?, phone=?, phone2=?, email=?,
                        address=?, emergency_contact=?, emergency_phone=?,
                        job_title=?, department_id=?, section_id=?,
                        contract_type=?, hire_date=?, contract_end_date=?,
                        basic_salary=?, allowances=?, deductions=?,
                        insurance_amount=?, insurance_number=?,
                        bank_id=?, bank_account=?, notes=?, is_active=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    name, self.name_en_var.get() or None,
                    self.nid_var.get() or None, self.birth_var.get() or None,
                    self.gender_var.get(), self.marital_var.get(),
                    self.phone_var.get() or None, self.phone2_var.get() or None,
                    self.email_var.get() or None, self.address_var.get() or None,
                    self.emg_var.get() or None, self.emg_phone_var.get() or None,
                    self.job_var.get() or None,
                    self._dept_map.get(self.dept_var.get()),
                    self._section_map.get(self.section_var.get()),
                    self.contract_var.get(), self.hire_var.get() or None,
                    self.contract_end_var.get() or None,
                    basic, allowances, deductions, insurance,
                    self.insurance_no_var.get() or None,
                    self._bank_map.get(self.bank_var.get()),
                    self.bank_account_var.get() or None,
                    notes or None, self.active_var.get(), self.employee_id,
                ))
            else:
                code = self.code_var.get() or generate_code_safe(
                    "employees", "EMP-", self.company_id, pad=4
                )
                cur.execute("""
                    INSERT INTO employees
                    (company_id, code, name, name_en, national_id, birth_date,
                     gender, marital_status, phone, phone2, email, address,
                     emergency_contact, emergency_phone,
                     job_title, department_id, section_id,
                     contract_type, hire_date, contract_end_date,
                     basic_salary, allowances, deductions,
                     insurance_amount, insurance_number,
                     bank_id, bank_account, notes, is_active)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, code, name,
                    self.name_en_var.get() or None,
                    self.nid_var.get() or None, self.birth_var.get() or None,
                    self.gender_var.get(), self.marital_var.get(),
                    self.phone_var.get() or None, self.phone2_var.get() or None,
                    self.email_var.get() or None, self.address_var.get() or None,
                    self.emg_var.get() or None, self.emg_phone_var.get() or None,
                    self.job_var.get() or None,
                    self._dept_map.get(self.dept_var.get()),
                    self._section_map.get(self.section_var.get()),
                    self.contract_var.get(), self.hire_var.get() or None,
                    self.contract_end_var.get() or None,
                    basic, allowances, deductions, insurance,
                    self.insurance_no_var.get() or None,
                    self._bank_map.get(self.bank_var.get()),
                    self.bank_account_var.get() or None,
                    notes or None, self.active_var.get(),
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم حفظ الموظف", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ═══════════════════════════════════════════════════════════
# ⚠️ الجزء B (Attendance + Leaves + Payroll + Loans) سيأتي في الرسالة التالية
# ═══════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════
# (تكملة الملف: 49_employees_FULL.txt — الجزء B)
# أضف هذا بعد EmployeeDialog وقبل نهاية الملف
# ═══════════════════════════════════════════════════════════


# ============================================================
# TAB 4: ATTENDANCE (List + Form)
# ============================================================
class AttendanceTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📅 الحضور والانصراف",
            self._refresh, self._add, self._edit, self._delete,
            self._print, None, None,
            extra_buttons=[("📤 تصدير CSV", self._export_csv, "info")]
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الموظف", "التاريخ", "حضور", "انصراف",
            "ساعات العمل", "إضافي (ساعة)", "الحالة", "ملاحظات",
        )
        widths = [50, 180, 100, 80, 80, 100, 100, 90, 150]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT a.id, a.attendance_date, a.check_in, a.check_out,
                   a.worked_hours, a.overtime_hours, a.status, a.notes,
                   e.name AS emp_name
            FROM attendance a
            LEFT JOIN employees e ON a.employee_id = e.id
            WHERE a.company_id=? AND a.is_deleted=0
            ORDER BY a.attendance_date DESC, a.id DESC
            LIMIT 500
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} سجل")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["emp_name"] or "-",
                row["attendance_date"] or "",
                row["check_in"] or "-", row["check_out"] or "-",
                f"{row['worked_hours'] or 0:.2f}",
                f"{row['overtime_hours'] or 0:.2f}",
                ATTENDANCE_STATUS_LABELS.get(row["status"], row["status"]),
                (row["notes"] or "")[:30],
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        AttendanceDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر سجلاً أولاً", parent=self.app)
            return
        AttendanceDialog(self.app, self.company_id, self._refresh, attendance_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر سجلاً أولاً", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف سجل الحضور؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE attendance SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _print(self):
        # [P10] Print Attendance PDF
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "تقرير الحضور والانصراف", "attendance", self.company_id)

    def _export_csv(self):
        if not self._all_rows:
            messagebox.showinfo("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile=f"attendance_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["ID", "الموظف", "التاريخ", "حضور", "انصراف",
                            "ساعات العمل", "إضافي", "الحالة", "ملاحظات"])
                for r in self._all_rows:
                    w.writerow([
                        r["id"], r["emp_name"] or "", r["attendance_date"] or "",
                        r["check_in"] or "", r["check_out"] or "",
                        r["worked_hours"] or 0, r["overtime_hours"] or 0,
                        ATTENDANCE_STATUS_LABELS.get(r["status"], r["status"]),
                        r["notes"] or "",
                    ])
            messagebox.showinfo("تم", f"تم التصدير إلى:\n{path}", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


class AttendanceDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, attendance_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.attendance_id = attendance_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل سجل حضور" if attendance_id else "تسجيل حضور جديد",
            600, 550,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._emp_map = {}
        self._load_lookups()
        self._build(c)
        if attendance_id:
            self._load_attendance(attendance_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM employees
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._emp_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="الموظف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.emp_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.emp_var,
            values=list(self._emp_map.keys()), state="readonly", width=40,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # وقت الحضور (مع وقت الدوام الرسمي)
        tk.Label(f, text="وقت الحضور:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.check_in_var = tk.StringVar(value="09:00")
        tk.Entry(f, textvariable=self.check_in_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="وقت الانصراف:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.check_out_var = tk.StringVar(value="17:00")
        tk.Entry(f, textvariable=self.check_out_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # وقت الدوام الرسمي
        tk.Label(f, text="بداية الدوام الرسمي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.scheduled_in_var = tk.StringVar(value="09:00")
        tk.Entry(f, textvariable=self.scheduled_in_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="نهاية الدوام الرسمي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.scheduled_out_var = tk.StringVar(value="17:00")
        tk.Entry(f, textvariable=self.scheduled_out_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # حساب تلقائي
        tk.Label(f, text="ساعات العمل (تلقائي):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.worked_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.worked_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تأخير (دقيقة):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.late_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.late_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="انصراف مبكر (دقيقة):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.early_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.early_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # ساعات إضافية (تلقائي)
        tk.Label(f, text="ساعات إضافية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.ot_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.ot_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.status_var = tk.StringVar(value="present")
        ttk.Combobox(
            f, textvariable=self.status_var,
            values=list(ATTENDANCE_STATUS_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=40, height=3)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # زر حساب تلقائي
        tk.Button(f, text="🔄 حساب تلقائي", command=self._auto_calc,
                  bg=c["info"], fg="white", font=("Arial", 10, "bold")).grid(
            row=r, column=0, columnspan=2, pady=10)

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_attendance(self, aid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM attendance WHERE id=?", (aid,))
        a = cur.fetchone()
        if not a:
            conn.close()
            self.destroy()
            return
        self.date_var.set(a["attendance_date"] or "")
        self.check_in_var.set(a["check_in"] or "")
        self.check_out_var.set(a["check_out"] or "")
        self.ot_var.set(str(a["overtime_hours"] or 0))
        self.status_var.set(a["status"] or "present")
        self.notes_text.insert("1.0", a["notes"] or "")
        for k, v in self._emp_map.items():
            if v == a["employee_id"]:
                self.emp_var.set(k)
                break
        conn.close()

    def _calc_worked_hours(self):
        try:
            in_h, in_m = [int(x) for x in self.check_in_var.get().split(":")]
            out_h, out_m = [int(x) for x in self.check_out_var.get().split(":")]
            return max(0, (out_h * 60 + out_m - in_h * 60 - in_m) / 60.0)
        except Exception:
            return 0.0

    def _auto_calc(self):
        """حساب تلقائي لساعات العمل والتأخير والانصراف المبكر والإضافي."""
        try:
            in_h, in_m = [int(x) for x in self.check_in_var.get().split(":")]
            out_h, out_m = [int(x) for x in self.check_out_var.get().split(":")]
            sch_in_h, sch_in_m = [int(x) for x in self.scheduled_in_var.get().split(":")]
            sch_out_h, sch_out_m = [int(x) for x in self.scheduled_out_var.get().split(":")]
        except Exception:
            messagebox.showwarning("تنبيه", "تأكد من صيغة الوقت (HH:MM)", parent=self)
            return

        # حساب دقائق العمل
        actual_in = in_h * 60 + in_m
        actual_out = out_h * 60 + out_m
        scheduled_in = sch_in_h * 60 + sch_in_m
        scheduled_out = sch_out_h * 60 + sch_out_m

        worked_minutes = max(0, actual_out - actual_in)
        self.worked_var.set(f"{worked_minutes / 60:.2f}")

        # التأخير
        late_minutes = max(0, actual_in - scheduled_in)
        self.late_var.set(f"{late_minutes}")

        # الانصراف المبكر
        early_minutes = max(0, scheduled_out - actual_out)
        self.early_var.set(f"{early_minutes}")

        # ساعات إضافية
        scheduled_minutes = scheduled_out - scheduled_in
        overtime_minutes = max(0, worked_minutes - scheduled_minutes)
        self.ot_var.set(f"{overtime_minutes / 60:.2f}")

    def _save(self):
        emp_key = self.emp_var.get()
        if not emp_key or emp_key not in self._emp_map:
            messagebox.showwarning("تنبيه", "اختر الموظف", parent=self)
            return
        # حساب تلقائي قبل الحفظ
        self._auto_calc()
        try:
            ot = float(self.ot_var.get() or 0)
            worked = float(self.worked_var.get() or 0)
            late = int(float(self.late_var.get() or 0))
            early = int(float(self.early_var.get() or 0))
        except ValueError:
            ot = 0.0
            worked = 0.0
            late = 0
            early = 0

        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.attendance_id:
                cur.execute("""
                    UPDATE attendance SET
                        employee_id=?, attendance_date=?, check_in=?, check_out=?,
                        worked_hours=?, overtime_hours=?,
                        late_minutes=?, early_leave_minutes=?,
                        scheduled_in=?, scheduled_out=?,
                        status=?, notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self._emp_map[emp_key], self.date_var.get(),
                    self.check_in_var.get() or None, self.check_out_var.get() or None,
                    worked, ot, late, early,
                    self.scheduled_in_var.get(), self.scheduled_out_var.get(),
                    self.status_var.get(), notes or None,
                    self.attendance_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO attendance
                    (company_id, employee_id, attendance_date,
                     check_in, check_out, worked_hours, overtime_hours,
                     late_minutes, early_leave_minutes,
                     scheduled_in, scheduled_out,
                     status, notes)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, self._emp_map[emp_key],
                    self.date_var.get(),
                    self.check_in_var.get() or None,
                    self.check_out_var.get() or None,
                    worked, ot, late, early,
                    self.scheduled_in_var.get(), self.scheduled_out_var.get(),
                    self.status_var.get(), notes or None,
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 5: LEAVES (List + Form)
# ============================================================
class LeavesTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "🏖️ الإجازات",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الموظف", "النوع", "من", "إلى",
            "الأيام", "الحالة", "السبب",
        )
        widths = [50, 180, 100, 100, 100, 70, 100, 250]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT l.id, l.leave_type, l.start_date, l.end_date,
                   l.days_count, l.status, l.reason,
                   e.name AS emp_name
            FROM leaves l
            LEFT JOIN employees e ON l.employee_id = e.id
            WHERE l.company_id=? AND l.is_deleted=0
            ORDER BY l.id DESC
            LIMIT 500
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} إجازة")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["emp_name"] or "-",
                LEAVE_TYPE_LABELS.get(row["leave_type"], row["leave_type"]),
                row["start_date"] or "", row["end_date"] or "",
                f"{row['days_count'] or 0:.1f}",
                LEAVE_STATUS_LABELS.get(row["status"], row["status"]),
                (row["reason"] or "")[:40],
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        LeaveDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إجازة أولاً", parent=self.app)
            return
        LeaveDialog(self.app, self.company_id, self._refresh, leave_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر إجازة أولاً", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الإجازة؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE leaves SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


class LeaveDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, leave_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.leave_id = leave_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل إجازة" if leave_id else "إجازة جديدة",
            600, 550,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._emp_map = {}
        self._load_lookups()
        self._build(c)
        if leave_id:
            self._load_leave(leave_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM employees
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._emp_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="الموظف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.emp_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.emp_var,
            values=list(self._emp_map.keys()), state="readonly", width=40,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="النوع *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.type_var = tk.StringVar(value="annual")
        ttk.Combobox(
            f, textvariable=self.type_var,
            values=list(LEAVE_TYPE_LABELS.keys()), state="readonly", width=20,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="من تاريخ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.from_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.from_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="إلى تاريخ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.to_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="عدد الأيام *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.days_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.days_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.status_var = tk.StringVar(value="pending")
        ttk.Combobox(
            f, textvariable=self.status_var,
            values=list(LEAVE_STATUS_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="السبب:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.reason_text = tk.Text(f, width=40, height=3)
        self.reason_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_leave(self, lid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM leaves WHERE id=?", (lid,))
        l = cur.fetchone()
        if not l:
            conn.close()
            self.destroy()
            return
        self.type_var.set(l["leave_type"] or "annual")
        self.from_var.set(l["start_date"] or "")
        self.to_var.set(l["end_date"] or "")
        self.days_var.set(str(l["days_count"] or 1))
        self.status_var.set(l["status"] or "pending")
        self.reason_text.insert("1.0", l["reason"] or "")
        for k, v in self._emp_map.items():
            if v == l["employee_id"]:
                self.emp_var.set(k)
                break
        conn.close()

    def _save(self):
        emp_key = self.emp_var.get()
        if not emp_key or emp_key not in self._emp_map:
            messagebox.showwarning("تنبيه", "اختر الموظف", parent=self)
            return
        try:
            days = float(self.days_var.get() or 1)
        except ValueError:
            days = 1.0
        reason = self.reason_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.leave_id:
                cur.execute("""
                    UPDATE leaves SET
                        employee_id=?, leave_type=?, start_date=?, end_date=?,
                        days_count=?, status=?, reason=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self._emp_map[emp_key], self.type_var.get(),
                    self.from_var.get(), self.to_var.get(),
                    days, self.status_var.get(), reason or None, self.leave_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO leaves
                    (company_id, employee_id, leave_type, start_date, end_date,
                     days_count, status, reason)
                    VALUES (?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, self._emp_map[emp_key], self.type_var.get(),
                    self.from_var.get(), self.to_var.get(),
                    days, self.status_var.get(), reason or None,
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 6: PAYROLL (List + Form + Post)
# ============================================================
class PayrollTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "💰 الرواتب",
            self._refresh, self._create_payroll, self._edit, self._delete,
            self._print, self._post, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الموظف", "الشهر", "الأساسي", "البدلات", "إضافي",
            "ضرائب", "تأمينات", "سلف", "خصومات", "الصافي", "الحالة",
        )
        widths = [50, 150, 80, 90, 90, 80, 80, 80, 80, 80, 100, 80]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._create_payroll,
            post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())

        # إضافة زر "صرف جزئي"
        toolbar = self.tree.master.master  # الوصول إلى toolbar
        for widget in toolbar.winfo_children():
            if isinstance(widget, tk.Frame):
                make_button(widget, "💵 صرف جزئي", self._partial_payment, "success", 14).pack(side="right", padx=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT p.id, p.payroll_no, p.payroll_month, p.payroll_year,
                   p.basic_salary, p.allowances, p.overtime_amount,
                   COALESCE(p.tax_amount, 0) AS tax_amount,
                   p.insurance_amount, COALESCE(p.loans_deduction, 0) AS loans_deduction,
                   p.deductions, p.net_salary, p.status,
                   e.name AS emp_name
            FROM payroll p
            LEFT JOIN employees e ON p.employee_id = e.id
            WHERE p.company_id=? AND p.is_deleted=0
            ORDER BY p.id DESC
            LIMIT 500
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} كشف")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            tax_amt = float(row["tax_amount"] or 0)
            total_ded = float(row["deductions"] or 0)
            other_ded = total_ded - tax_amt
            loans_ded = float(row["loans_deduction"] or 0) if "loans_deduction" in row.keys() else 0.0

            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["emp_name"] or "-",
                row["payroll_month"] or "",
                f"{row['basic_salary'] or 0:,.2f}",
                f"{row['allowances'] or 0:,.2f}",
                f"{row['overtime_amount'] or 0:,.2f}",
                f"{tax_amt:,.2f}",
                f"{row['insurance_amount'] or 0:,.2f}",
                f"{loans_ded:,.2f}",
                f"{other_ded:,.2f}",
                f"{row['net_salary'] or 0:,.2f}",
                PAYROLL_STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM payroll WHERE id=?", (iid,))
        row = cur.fetchone()
        conn.close()
        return row["status"] if row else None

    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "الرواتب", "payroll", self.company_id)

    def _create_payroll(self):
        """يفتح PayrollBatchDialog (كشف مجمّع مع Checkboxes)."""
        PayrollBatchDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر كشفاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن تعديل كشف مرحّل", parent=self.app)
            return
        # استخدام النافذة المحسّنة
        EnhancedPayrollDialog(self.app, self.company_id, self._refresh, payroll_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر كشفاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن حذف كشف مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الكشف؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE payroll SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر كشفاً أولاً", parent=self.app)
            return
        if self._get_status(iid) == "posted":
            messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد", "ترحيل الكشف محاسبياً؟", parent=self.app,
        ):
            return
        try:
            post_payroll(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

    def _partial_payment(self):
        """تسجيل صرف جزئي للراتب."""
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر كشفاً أولاً", parent=self.app)
            return

        # حوار إدخال المبلغ
        dialog = tk.Toplevel(self.app)
        dialog.title("صرف جزئي")
        dialog.geometry("400x250")
        dialog.transient(self.app)
        dialog.grab_set()
        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(dialog, text="💵 صرف جزئي للراتب",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 14, "bold")).pack(pady=15)

        tk.Label(dialog, text="المبلغ المصروف:", bg=c["bg"]).pack(anchor="e", padx=20)
        amount_var = tk.StringVar()
        tk.Entry(dialog, textvariable=amount_var, width=40).pack(pady=5)

        tk.Label(dialog, text="تاريخ الصرف:", bg=c["bg"]).pack(anchor="e", padx=20)
        date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(dialog, textvariable=date_var, width=40).pack(pady=5)

        def _save():
            try:
                amount = float(amount_var.get() or 0)
            except ValueError:
                messagebox.showwarning("تنبيه", "أدخل مبلغاً صحيحاً", parent=dialog)
                return
            if amount <= 0:
                messagebox.showwarning("تنبيه", "المبلغ يجب أن يكون > 0", parent=dialog)
                return

            conn = get_conn()
            cur = conn.cursor()
            try:
                cur.execute("""
                    UPDATE payroll SET
                        payment_date=?,
                        notes = COALESCE(notes, '') || ' | صرف جزئي: ' || ? || ' في ' || ?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (date_var.get(), amount, date_var.get(), iid))
                conn.commit()
                conn.close()
                messagebox.showinfo("تم", f"تم تسجيل صرف جزئي: {amount:,.2f}", parent=self.app)
                dialog.destroy()
                self._refresh()
            except Exception as e:
                conn.rollback()
                conn.close()
                messagebox.showerror("خطأ", str(e), parent=dialog)

        btn_frame = tk.Frame(dialog, bg=c["bg"])
        btn_frame.pack(pady=20)
        make_button(btn_frame, "💾 حفظ", _save, "success", 15).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)


class CreatePayrollDialog(tk.Toplevel):
    """توليد كشوف رواتب من كل الموظفين النشطين"""

    def __init__(self, app, company_id, on_save):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "توليد كشوف رواتب", 600, 500)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="شهر الراتب (MM/YYYY) *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6,
        )
        now = datetime.now()
        self.month_var = tk.StringVar(value=now.strftime("%m/%Y"))
        tk.Entry(f, textvariable=self.month_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6,
        )
        r += 1

        tk.Label(
            f, text="سيتم توليد كشوف رواتب لكل الموظفين النشطين\n"
                    "باستخدام راتبهم الأساسي + بدلاتهم + إضافي الحضور - خصوماتهم - تأميناتهم",
            bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9, "italic"), justify="right",
        ).grid(row=r, column=0, columnspan=2, sticky="w", padx=5, pady=10)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "🚀 توليد الكشوف", self._save, "success", 18).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _save(self):
        month_str = self.month_var.get().strip()
        try:
            mm, yyyy = month_str.split("/")
            month_num = int(mm)
            year_num = int(yyyy)
            if not 1 <= month_num <= 12:
                raise ValueError("month")
        except Exception:
            messagebox.showwarning("تنبيه", "الصيغة: MM/YYYY (مثل 10/2026)", parent=self)
            return

        # نولّد كشوف لموظفين نشطين اللي مش عندهم كشف في نفس الشهر
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name, basic_salary, allowances, deductions,
                   insurance_amount
            FROM employees
            WHERE company_id=? AND is_deleted=0 AND is_active=1
        """, (self.company_id,))
        employees = cur.fetchall()
        if not employees:
            conn.close()
            messagebox.showwarning("تنبيه", "لا يوجد موظفون نشطون", parent=self)
            return

        created = 0
        skipped = 0
        try:
            for emp in employees:
                # منع التكرار
                cur.execute("""
                    SELECT id FROM payroll
                    WHERE company_id=? AND employee_id=?
                      AND payroll_year=? AND payroll_month_num=?
                      AND is_deleted=0
                """, (self.company_id, emp["id"], year_num, month_num))
                if cur.fetchone():
                    skipped += 1
                    continue

                basic = float(emp["basic_salary"] or 0)
                allowances = float(emp["allowances"] or 0)
                deductions = float(emp["deductions"] or 0)

                # حساب التأمينات تلقائياً
                insurance = calculate_insurance(basic)

                # حساب ضريبة الدخل تلقائياً
                tax = calculate_income_tax(basic + allowances)

                # إضافي من جدول attendance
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

                # خصم السلف
                cur.execute("""
                    SELECT COALESCE(installment_amount, 0) AS inst
                    FROM loans
                    WHERE company_id=? AND employee_id=? AND status='active'
                """, (self.company_id, emp["id"]))
                loans_row = cur.fetchone()
                loans_ded = float(loans_row["inst"]) if loans_row else 0.0

                net = basic + allowances + ot_amount - tax - deductions - insurance - loans_ded

                # رقم الكشف (نستخدم COUNT + 1 لتجنب التكرار)
                cur.execute("""
                    SELECT COUNT(*) FROM payroll
                    WHERE company_id=? AND payroll_no LIKE ?
                """, (self.company_id, f"PRL-{year_num}{month_num:02d}-%"))
                seq = cur.fetchone()[0] + 1
                payroll_no = f"PRL-{year_num}{month_num:02d}-{str(seq).zfill(4)}"

                # التأكد من عدم التكرار (للمرونة)
                while True:
                    cur.execute("SELECT id FROM payroll WHERE company_id=? AND payroll_no=?",
                                (self.company_id, payroll_no))
                    if not cur.fetchone():
                        break
                    seq += 1
                    payroll_no = f"PRL-{year_num}{month_num:02d}-{str(seq).zfill(4)}"

                cur.execute("""
                    INSERT INTO payroll
                    (company_id, payroll_no, employee_id,
                     payroll_month, payroll_year, payroll_month_num,
                     basic_salary, allowances, overtime_amount,
                     deductions, insurance_amount, net_salary, status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'draft')
                """, (
                    self.company_id, payroll_no, emp["id"],
                    f"{month_num:02d}/{year_num}", year_num, month_num,
                    basic, allowances, ot_amount,
                    deductions, insurance, net,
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
            f"تم إنشاء {created} كشف راتب\n"
            f"تم تخطي {skipped} (موجود بالفعل)",
            parent=self,
        )
        self.destroy()
        self.on_save()


class PayrollEditDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, payroll_id):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.payroll_id = payroll_id

        c = get_colors()
        setup_dynamic_window(self, "تعديل كشف راتب", 600, 600)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        self._load()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        self.emp_lbl = tk.Label(f, text="", bg=c["bg"], font=("Arial", 11, "bold"))
        self.emp_lbl.grid(row=r, column=0, columnspan=2, sticky="w", padx=5, pady=8)
        r += 1

        self.month_lbl = tk.Label(f, text="", bg=c["bg"])
        self.month_lbl.grid(row=r, column=0, columnspan=2, sticky="w", padx=5, pady=4)
        r += 1

        fields = [
            ("basic_salary", "الأساسي:"),
            ("allowances", "البدلات:"),
            ("overtime_amount", "إضافي:"),
            ("deductions", "خصومات:"),
            ("insurance_amount", "تأمينات:"),
        ]
        self.vars = {}
        for key, label in fields:
            tk.Label(f, text=label, bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
            v = tk.StringVar(value="0")
            self.vars[key] = v
            e = tk.Entry(f, textvariable=v, width=20)
            e.grid(row=r, column=1, sticky="w", padx=5, pady=5)
            v.trace_add("write", lambda *a: self._calc_net())
            r += 1

        self.net_lbl = tk.Label(f, text="الصافي: 0.00", bg=c["bg"],
                                fg=c["primary"], font=("Arial", 14, "bold"))
        self.net_lbl.grid(row=r, column=0, columnspan=2, sticky="w", padx=5, pady=15)

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT p.*, e.name AS emp_name
            FROM payroll p
            LEFT JOIN employees e ON p.employee_id = e.id
            WHERE p.id=?
        """, (self.payroll_id,))
        r = cur.fetchone()
        conn.close()
        if not r:
            self.destroy()
            return
        self.emp_lbl.config(text=f"الموظف: {r['emp_name'] or '-'}")
        self.month_lbl.config(text=f"الشهر: {r['payroll_month']}")
        for k in self.vars:
            self.vars[k].set(str(r[k] or 0))
        self._calc_net()

    def _calc_net(self):
        try:
            basic = float(self.vars["basic_salary"].get() or 0)
            allowances = float(self.vars["allowances"].get() or 0)
            ot = float(self.vars["overtime_amount"].get() or 0)
            deductions = float(self.vars["deductions"].get() or 0)
            insurance = float(self.vars["insurance_amount"].get() or 0)
            net = basic + allowances + ot - deductions - insurance
            self.net_lbl.config(text=f"الصافي: {net:,.2f}")
        except Exception:
            pass

    def _save(self):
        try:
            basic = float(self.vars["basic_salary"].get() or 0)
            allowances = float(self.vars["allowances"].get() or 0)
            ot = float(self.vars["overtime_amount"].get() or 0)
            deductions = float(self.vars["deductions"].get() or 0)
            insurance = float(self.vars["insurance_amount"].get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "قيم غير صحيحة", parent=self)
            return
        net = basic + allowances + ot - deductions - insurance

        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE payroll SET
                    basic_salary=?, allowances=?, overtime_amount=?,
                    deductions=?, insurance_amount=?, net_salary=?,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (
                basic, allowances, ot, deductions, insurance, net,
                self.payroll_id,
            ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 7: LOANS (List + Form + Post)
# ============================================================
class LoansTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.status_label = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "💳 السلف",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "رقم السلفة", "الموظف", "التاريخ", "المبلغ",
            "القسط", "عدد الأقساط", "المدفوع", "المتبقي", "الحالة",
        )
        widths = [50, 130, 180, 100, 100, 100, 100, 100, 100, 90]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT l.id, l.loan_no, l.loan_date, l.loan_amount,
                   l.installment_amount, l.installments_count,
                   l.paid_amount, l.remaining_amount, l.status,
                   e.name AS emp_name
            FROM loans l
            LEFT JOIN employees e ON l.employee_id = e.id
            WHERE l.company_id=? AND l.is_deleted=0
            ORDER BY l.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} سلفة")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["loan_no"], row["emp_name"] or "-",
                row["loan_date"] or "",
                f"{row['loan_amount'] or 0:,.2f}",
                f"{row['installment_amount'] or 0:,.2f}",
                f"{row['installments_count'] or 0}",
                f"{row['paid_amount'] or 0:,.2f}",
                f"{row['remaining_amount'] or 0:,.2f}",
                LOAN_STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        LoanDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر سلفة أولاً", parent=self.app)
            return
        LoanDialog(self.app, self.company_id, self._refresh, loan_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر سلفة أولاً", parent=self.app)
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM loans WHERE id=?", (iid,))
        r = cur.fetchone()
        conn.close()
        if r and r["status"] == "active":
            messagebox.showwarning("تنبيه", "لا يمكن حذف سلفة نشطة", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف السلفة؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE loans SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


class LoanDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, loan_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.loan_id = loan_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل سلفة" if loan_id else "سلفة جديدة", 600, 600,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._emp_map = {}
        self._load_lookups()
        self._build(c)
        if loan_id:
            self._load_loan(loan_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name FROM employees
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._emp_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        tk.Label(f, text="رقم السلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.loan_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.loan_no_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الموظف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.emp_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.emp_var,
            values=list(self._emp_map.keys()), state="readonly", width=40,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="مبلغ السلفة *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.amount_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.amount_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        self.amount_var.trace_add("write", lambda *a: self._calc_installment())
        r += 1

        tk.Label(f, text="عدد الأقساط *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.count_var = tk.StringVar(value="1")
        e = tk.Entry(f, textvariable=self.count_var, width=20); e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        self.count_var.trace_add("write", lambda *a: self._calc_installment())
        r += 1

        tk.Label(f, text="قيمة القسط:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.installment_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.installment_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تاريخ البداية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.start_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.start_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تاريخ النهاية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.end_var = tk.StringVar()
        tk.Entry(f, textvariable=self.end_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=40, height=3)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _calc_installment(self):
        try:
            amount = float(self.amount_var.get() or 0)
            count = int(self.count_var.get() or 1)
            if count > 0:
                self.installment_var.set(f"{amount / count:.2f}")
        except Exception:
            self.installment_var.set("0")

    def _load_loan(self, lid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM loans WHERE id=?", (lid,))
        l = cur.fetchone()
        if not l:
            conn.close()
            self.destroy()
            return
        self.loan_no_var.set(l["loan_no"] or "")
        self.date_var.set(l["loan_date"] or "")
        self.amount_var.set(str(l["loan_amount"] or 0))
        self.count_var.set(str(l["installments_count"] or 1))
        self.installment_var.set(str(l["installment_amount"] or 0))
        self.start_var.set(l["start_date"] or "")
        self.end_var.set(l["end_date"] or "")
        self.notes_text.insert("1.0", l["notes"] or "")
        for k, v in self._emp_map.items():
            if v == l["employee_id"]:
                self.emp_var.set(k)
                break
        conn.close()

    def _save(self):
        emp_key = self.emp_var.get()
        if not emp_key or emp_key not in self._emp_map:
            messagebox.showwarning("تنبيه", "اختر الموظف", parent=self)
            return
        try:
            amount = float(self.amount_var.get() or 0)
            count = int(self.count_var.get() or 1)
        except ValueError:
            messagebox.showwarning("تنبيه", "أرقام غير صحيحة", parent=self)
            return
        if amount <= 0 or count < 1:
            messagebox.showwarning("تنبيه", "المبلغ وعدد الأقساط > 0", parent=self)
            return

        installment = amount / count
        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.loan_id:
                cur.execute("""
                    UPDATE loans SET
                        loan_date=?, loan_amount=?, installment_amount=?,
                        installments_count=?, start_date=?, end_date=?,
                        notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), amount, installment, count,
                    self.start_var.get() or None, self.end_var.get() or None,
                    notes or None, self.loan_id,
                ))
            else:
                cur.execute("""
                    SELECT COALESCE(MAX(CAST(SUBSTR(loan_no, 5) AS INTEGER)), 0) + 1
                    FROM loans
                    WHERE company_id=? AND loan_no LIKE 'LOAN-%'
                """, (self.company_id,))
                seq = cur.fetchone()[0]
                loan_no = f"LOAN-{str(seq).zfill(4)}"
                self.loan_no_var.set(loan_no)

                cur.execute("""
                    INSERT INTO loans
                    (company_id, loan_no, employee_id, loan_date,
                     loan_amount, installment_amount, installments_count,
                     paid_amount, remaining_amount,
                     start_date, end_date, status, notes)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,'active',?)
                """, (
                    self.company_id, loan_no, self._emp_map[emp_key],
                    self.date_var.get(), amount, installment, count,
                    0, amount,
                    self.start_var.get() or None,
                    self.end_var.get() or None,
                    notes or None,
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# END OF employees.py v4.0
# ============================================================

# [LOCALIZE_v2]
