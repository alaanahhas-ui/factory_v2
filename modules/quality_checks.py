# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, setup_dynamic_window

class QualityCheckDialog(tk.Toplevel):
    def __init__(self, parent, company_id, order_id, on_save):
        super().__init__(parent)
        self.parent = parent
        self.company_id = company_id
        self.order_id = order_id
        self.on_save = on_save
        
        c = get_colors()
        setup_dynamic_window(self, "فحص الجودة (Quality Check)", 550, 600)
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        self._emp_map = {}
        self._load_employees()
        self._load_order_qty()
        self._build(c)
        self._load_history()

    def _load_employees(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM employees WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name", (self.company_id,))
        self._emp_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _load_order_qty(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT quantity FROM production_orders WHERE id=?", (self.order_id,))
        po = cur.fetchone()
        self._order_qty = float(po["quantity"] or 0) if po else 0.0
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        
        # 0: إجمالي الكمية
        tk.Label(f, text="إجمالي كمية الأمر:", bg=c["bg"], fg="blue", font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=5, pady=6)
        tk.Label(f, text=f"{self._order_qty:,.2f}", bg=c["bg"], fg="blue", font=("Arial", 10, "bold")).grid(row=0, column=1, sticky="w", padx=5, pady=6)

        # 1: نوع الفحص
        tk.Label(f, text="نوع الفحص:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=1, column=0, sticky="e", padx=5, pady=6)
        self.type_var = tk.StringVar(value="فحص بصري (Visual)")
        ttk.Combobox(f, textvariable=self.type_var, values=["فحص بصري (Visual)", "فحص أبعاد (Dimensions)", "فحص وزن (Weight)", "فحص وظيفي (Functional)"], width=28).grid(row=1, column=1, sticky="w", padx=5, pady=6)

        # 2: التاريخ
        tk.Label(f, text="تاريخ الفحص:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=30).grid(row=2, column=1, sticky="w", padx=5, pady=6)

        # 3: الموظف
        tk.Label(f, text="بواسطة الموظف:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=6)
        self.emp_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.emp_var, values=list(self._emp_map.keys()), state="readonly", width=28).grid(row=3, column=1, sticky="w", padx=5, pady=6)

        # 4: الكمية المفحوصة
        tk.Label(f, text="الكمية المفحوصة *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=4, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.qty_var, width=30).grid(row=4, column=1, sticky="w", padx=5, pady=6)

        # 5: النتيجة
        tk.Label(f, text="النتيجة:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=5, column=0, sticky="e", padx=5, pady=6)
        self.result_var = tk.StringVar(value="pass")
        res_frame = tk.Frame(f, bg=c["bg"]); res_frame.grid(row=5, column=1, sticky="w", padx=5, pady=6)
        tk.Radiobutton(res_frame, text="مقبول (Pass)", variable=self.result_var, value="pass", bg=c["bg"], fg="green", font=("Arial", 10, "bold")).pack(side="right", padx=10)
        tk.Radiobutton(res_frame, text="مرفوض (Fail)", variable=self.result_var, value="fail", bg=c["bg"], fg="red", font=("Arial", 10, "bold")).pack(side="right", padx=10)

        # 6: ملاحظات
        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=6, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=30, height=3)
        self.notes_text.grid(row=6, column=1, sticky="w", padx=5, pady=6)

        # 7: أزرار
        btn = tk.Frame(f, bg=c["bg"]); btn.grid(row=7, column=0, columnspan=2, pady=10)
        make_button(btn, "💾 حفظ النتيجة", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "إغلاق", self.destroy, "danger", 15).pack(side="right", padx=10)
        make_button(btn, "🗑️ مسح سجل الفحص", self._clear_history, "warning", 16).pack(side="left", padx=10)

        # 8: سجل الفحوصات
        tk.Label(f, text="سجل الفحوصات السابقة:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=8, column=0, columnspan=2, sticky="w", padx=5, pady=(15, 0))
        self.tree = ttk.Treeview(f, columns=("#", "التاريخ", "النوع", "الكمية", "النتيجة"), show="headings", height=5)
        for col in ("#", "التاريخ", "النوع", "الكمية", "النتيجة"):
            self.tree.heading(col, text=col)
        self.tree.column("#", width=30)
        self.tree.column("التاريخ", width=90)
        self.tree.column("النوع", width=140)
        self.tree.column("الكمية", width=60)
        self.tree.column("النتيجة", width=80)
        self.tree.grid(row=9, column=0, columnspan=2, sticky="we", padx=5, pady=5)

    def _load_history(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM production_quality_checks WHERE order_id=? AND is_deleted=0 ORDER BY id DESC", (self.order_id,))
        for i, r in enumerate(cur.fetchall(), 1):
            res_text = "مقبول" if r["result"] == "pass" else "مرفوض"
            qty_val = r["quantity"] if "quantity" in r.keys() and r["quantity"] is not None else 1.0
            self.tree.insert("", "end", values=(i, r["check_date"], r["check_type"], f"{qty_val:,.2f}", res_text))
        conn.close()

    def _save(self):
        res = self.result_var.get()
        check_type = self.type_var.get()
        
        try:
            qty = float(self.qty_var.get() or 0)
        except ValueError:
            return messagebox.showwarning("تنبيه", "الكمية غير صحيحة", parent=self)
            
        if qty <= 0:
            return messagebox.showwarning("تنبيه", "الكمية يجب أن تكون أكبر من صفر", parent=self)

        conn = get_conn(); cur = conn.cursor()
        
        try:
            # حساب الكميات السابقة (لنفس نوع الفحص فقط)
            cur.execute("""
                SELECT COALESCE(SUM(qty_passed),0) as p, COALESCE(SUM(qty_failed),0) as f
                FROM production_quality_checks 
                WHERE order_id=? AND check_type=? AND is_deleted=0
            """, (self.order_id, check_type))
            sums = cur.fetchone()
            prev_passed = float(sums["p"])
            prev_failed = float(sums["f"])
            
            # التحقق من عدم تجاوز إجمالي الكمية المخصصة لهذا النوع
            if prev_passed + prev_failed + qty > self._order_qty + 0.01:
                conn.close()
                remaining = self._order_qty - prev_passed - prev_failed
                return messagebox.showwarning("تنبيه", f"إجمالي الكميات المفحوصة لنوع ({check_type}) سيتخطى كمية أمر الإنتاج ({self._order_qty}).\nالمتبقي للفحص لهذا النوع: {remaining:,.2f}", parent=self)

            # حساب الكميات الجديدة
            if res == "pass":
                passed = qty
                failed = 0
            else:
                passed = 0
                failed = qty
                
            emp_name = self.emp_var.get()
            emp_id = self._emp_map.get(emp_name)
            notes = self.notes_text.get("1.0", "end").strip()

            # 1. حفظ الفحص
            cur.execute("""
                INSERT INTO production_quality_checks 
                (company_id, order_id, check_date, check_type, result, checked_by, notes, quantity, qty_passed, qty_failed)
                VALUES (?,?,?,?,?,?,?,?,?,?)
            """, (self.company_id, self.order_id, self.date_var.get(), check_type, res, emp_id, notes, qty, passed, failed))
            
            # 2. تحديث حالة الجودة الإجمالية في أمر الإنتاج
            # إذا كان هناك أي "مرفوض" في أي نوع فحص، تكون الحالة الإجمالية "مرفوض"
            cur.execute("SELECT COALESCE(SUM(qty_failed),0) as total_f FROM production_quality_checks WHERE order_id=? AND is_deleted=0", (self.order_id,))
            total_fail_all = cur.fetchone()["total_f"] or 0
            
            # حساب إجمالي المقبول في كل الفحوصات
            cur.execute("SELECT COALESCE(SUM(qty_passed),0) as total_p FROM production_quality_checks WHERE order_id=? AND is_deleted=0", (self.order_id,))
            total_pass_all = cur.fetchone()["total_p"] or 0

            # تحديد الحالة بناءً على النسب
            if total_fail_all > 0 and total_pass_all > 0:
                final_status = "partial"
            elif total_fail_all > 0:
                final_status = "fail"
            elif total_pass_all >= self._order_qty - 0.01:
                final_status = "pass"
            else:
                final_status = "pending"
                
            cur.execute("UPDATE production_orders SET quality_status=? WHERE id=?", (final_status, self.order_id))
            
            conn.commit()
            self.on_save()
            self._load_history()
            messagebox.showinfo("تم", "تم تسجيل الفحص بنجاح", parent=self)
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
        finally:
            conn.close()

    def _clear_history(self):
        if not messagebox.askyesno("تأكيد", "هل أنت متأكد من مسح جميع سجلات الفحص لهذا الأمر؟\nسيتم إرجاع حالة الجودة إلى (بانتظار الفحص).", parent=self):
            return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE production_quality_checks SET is_deleted=1 WHERE order_id=?", (self.order_id,))
            cur.execute("UPDATE production_orders SET quality_status='pending' WHERE id=?", (self.order_id,))
            conn.commit()
            self._load_history()
            self.on_save()
            messagebox.showinfo("تم", "تم مسح سجلات الفحص بنجاح.", parent=self)
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
        finally:
            conn.close()