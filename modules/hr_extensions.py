# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, setup_dynamic_window, build_standard_screen, attach_standard_events
from core.accounting_engine import post_entry, get_mapping

# ============================================================
# 1. تاب تقييم الأداء (Appraisals)
# ============================================================
class AppraisalsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(self.parent, "📈 تقييم الأداء (Appraisals)", self._refresh, self._add, self._edit, self._delete)
        self.status_label = screen["status_label"]
        cols = ("ID", "الموظف", "تاريخ التقييم", "الدرجة", "ملاحظات")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 200, 120, 80, 300], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT a.id, e.name, a.appraisal_date, a.score, a.notes
            FROM employee_appraisals a
            JOIN employees e ON a.employee_id = e.id
            WHERE a.company_id=? AND a.is_deleted=0 ORDER BY a.id DESC
        """, (self.company_id,))
        for row in cur.fetchall():
            self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["name"], row["appraisal_date"], row["score"], row["notes"] or ""))
        conn.close()
        if self.status_label: self.status_label.config(text="جاهز")

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): AppraisalDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: AppraisalDialog(self.app, self.company_id, self._refresh, appraisal_id=iid)
    def _delete(self):
        iid = self._sel()
        if iid and messagebox.askyesno("تأكيد", "حذف التقييم؟", parent=self.app):
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE employee_appraisals SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit(); conn.close(); self._refresh()

class AppraisalDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, appraisal_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.appraisal_id = appraisal_id
        setup_dynamic_window(self, "تقييم أداء", 500, 400); self.grab_set()
        
        self._emp_map = {}
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM employees WHERE company_id=? AND is_deleted=0", (company_id,))
        for r in cur.fetchall(): self._emp_map[r["name"]] = r["id"]
        
        f = tk.Frame(self, bg=get_colors()["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(f, text="الموظف:", bg=get_colors()["bg"]).grid(row=0, column=0, sticky="e")
        self.emp_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.emp_var, values=list(self._emp_map.keys())).grid(row=0, column=1)
        
        tk.Label(f, text="التاريخ:", bg=get_colors()["bg"]).grid(row=1, column=0, sticky="e")
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(f, textvariable=self.date_var).grid(row=1, column=1)
        
        tk.Label(f, text="الدرجة (0-100):", bg=get_colors()["bg"]).grid(row=2, column=0, sticky="e")
        self.score_var = tk.StringVar(value="100"); tk.Entry(f, textvariable=self.score_var).grid(row=2, column=1)
        
        tk.Label(f, text="ملاحظات:", bg=get_colors()["bg"]).grid(row=3, column=0, sticky="ne")
        self.notes_text = tk.Text(f, width=30, height=3); self.notes_text.grid(row=3, column=1)
        
        btn = tk.Frame(f, bg=get_colors()["bg"]); btn.grid(row=4, column=0, columnspan=2, pady=10)
        make_button(btn, "💾 حفظ", self._save, "success").pack()
        
        if appraisal_id:
            cur.execute("SELECT * FROM employee_appraisals WHERE id=?", (appraisal_id,))
            r = cur.fetchone()
            if r:
                self.emp_var.set(r["employee_id"]); # we need name, wait
                for k, v in self._emp_map.items():
                    if v == r["employee_id"]: self.emp_var.set(k); break
                self.date_var.set(r["appraisal_date"]); self.score_var.set(str(r["score"]))
                self.notes_text.insert("1.0", r["notes"] or "")
        conn.close()

    def _save(self):
        emp_id = self._emp_map.get(self.emp_var.get())
        if not emp_id: return messagebox.showwarning("تنبيه", "اختر الموظف", parent=self)
        try: score = float(self.score_var.get())
        except: score = 0
        
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.appraisal_id:
                cur.execute("UPDATE employee_appraisals SET employee_id=?, appraisal_date=?, score=?, notes=? WHERE id=?", 
                            (emp_id, self.date_var.get(), score, self.notes_text.get("1.0", "end").strip(), self.appraisal_id))
            else:
                cur.execute("INSERT INTO employee_appraisals (company_id, employee_id, appraisal_date, score, notes) VALUES (?,?,?,?,?)",
                            (self.company_id, emp_id, self.date_var.get(), score, self.notes_text.get("1.0", "end").strip()))
            conn.commit(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)
        finally: conn.close()


# ============================================================
# 2. تاب مصاريف الموظفين (Employee Expenses)
# ============================================================
class ExpensesTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(self.parent, "💸 مصاريف الموظفين (Expenses)", self._refresh, self._add, None, self._delete, None, self._post)
        self.status_label = screen["status_label"]
        cols = ("ID", "الموظف", "التاريخ", "النوع", "المبلغ", "الحالة")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 200, 100, 100, 100, 100], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add, post_cb=self._post)
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT ex.id, e.name, ex.expense_date, ex.expense_type, ex.amount, ex.status
            FROM employee_expenses ex JOIN employees e ON ex.employee_id = e.id
            WHERE ex.company_id=? AND ex.is_deleted=0 ORDER BY ex.id DESC
        """, (self.company_id,))
        st_map = {"draft": "مسودة", "posted": "مرحّل"}
        for row in cur.fetchall():
            self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["name"], row["expense_date"], row["expense_type"], f"{row['amount']:,.2f}", st_map.get(row["status"], row["status"])))
        conn.close()

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): ExpenseDialog(self.app, self.company_id, self._refresh)
    
    def _delete(self):
        iid = self._sel()
        if iid and messagebox.askyesno("تأكيد", "حذف المصروف؟", parent=self.app):
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE employee_expenses SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit(); conn.close(); self._refresh()
            
    def _post(self):
        iid = self._sel()
        if not iid: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM employee_expenses WHERE id=?", (iid,))
        if cur.fetchone()["status"] == "posted":
            conn.close(); return messagebox.showwarning("تنبيه", "مرحّل بالفعل", parent=self.app)
            
        try:
            from core.accounting_engine import post_entry, get_mapping
            cur.execute("SELECT * FROM employee_expenses WHERE id=?", (iid,))
            ex = cur.fetchone()
            exp_acc = ex["account_id"] or get_mapping("additional_expenses_account", self.company_id)
            cash_acc = get_mapping("cash_account", self.company_id)
            
            entry_id = post_entry(self.company_id, f"مصروف موظف - {ex['expense_type']}", [
                {"account_id": exp_acc, "debit": ex["amount"], "credit": 0, "description": "مصروف موظف"},
                {"account_id": cash_acc, "debit": 0, "credit": ex["amount"], "description": "صرف نقدي"}
            ], "employee_expense", iid, ex["expense_date"], conn=conn)
            
            cur.execute("UPDATE employee_expenses SET status='posted', journal_entry_id=? WHERE id=?", (entry_id, iid))
            conn.commit(); self._refresh()
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()

class ExpenseDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save
        setup_dynamic_window(self, "مصروف موظف", 500, 400); self.grab_set()
        self._emp_map = {}
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM employees WHERE company_id=? AND is_deleted=0", (company_id,))
        for r in cur.fetchall(): self._emp_map[r["name"]] = r["id"]
        conn.close()
        
        f = tk.Frame(self, bg=get_colors()["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(f, text="الموظف:", bg=get_colors()["bg"]).grid(row=0, column=0, sticky="e")
        self.emp_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.emp_var, values=list(self._emp_map.keys())).grid(row=0, column=1)
        
        tk.Label(f, text="التاريخ:", bg=get_colors()["bg"]).grid(row=1, column=0, sticky="e")
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(f, textvariable=self.date_var).grid(row=1, column=1)
        
        tk.Label(f, text="النوع (بنزين/سفر):", bg=get_colors()["bg"]).grid(row=2, column=0, sticky="e")
        self.type_var = tk.StringVar(value="بنزين"); tk.Entry(f, textvariable=self.type_var).grid(row=2, column=1)
        
        tk.Label(f, text="المبلغ:", bg=get_colors()["bg"]).grid(row=3, column=0, sticky="e")
        self.amount_var = tk.StringVar(value="0"); tk.Entry(f, textvariable=self.amount_var).grid(row=3, column=1)
        
        btn = tk.Frame(f, bg=get_colors()["bg"]); btn.grid(row=4, column=0, columnspan=2, pady=10)
        make_button(btn, "💾 حفظ", self._save, "success").pack()

    def _save(self):
        emp_id = self._emp_map.get(self.emp_var.get())
        if not emp_id: return messagebox.showwarning("تنبيه", "اختر الموظف", parent=self)
        try: amt = float(self.amount_var.get())
        except: amt = 0
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("INSERT INTO employee_expenses (company_id, employee_id, expense_date, expense_type, amount, status) VALUES (?,?,?,?,?,'draft')",
                        (self.company_id, emp_id, self.date_var.get(), self.type_var.get(), amt))
            conn.commit(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)
        finally: conn.close()