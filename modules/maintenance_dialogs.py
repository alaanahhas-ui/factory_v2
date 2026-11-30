# -*- coding: utf-8 -*-
"""
Factory v3 — Maintenance Dialogs (Full Restored Version)
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, generate_code_safe

class ExternalRepairDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, repair_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.repair_id = repair_id

        c = get_colors()
        self.configure(bg=c["bg"])
        self.title("تعديل إصلاح خارجي" if repair_id else "إصلاح خارجي جديد")
        
        # استخدام نافذة قابلة للتمرير
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w = min(int(sw * 0.70), 900)
        h = min(int(sh * 0.85), 700)
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.transient(app)
        self.grab_set()

        self._device_map = {}
        self._partner_map = {}
        self._load_lookups()
        self._build(c)

        if repair_id:
            self._load(repair_id)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id, device_name FROM maintenance_devices WHERE company_id=? AND is_deleted=0 ORDER BY device_name", (self.company_id,))
        self._device_map = {r["device_name"]: r["id"] for r in cur.fetchall()}

        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 ORDER BY name", (self.company_id,))
        self._partner_map = {"": None}
        for r in cur.fetchall():
            self._partner_map[r["name"]] = r["id"]
        conn.close()

    def _build(self, c):
        # 1. Bottom Buttons (Fixed)
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)
        make_button(btn_frame, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        # 2. Scrollable Body
        canvas_frame = tk.Frame(self, bg=c["bg"])
        canvas_frame.pack(fill="both", expand=True)
        canvas = tk.Canvas(canvas_frame, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        f = tk.Frame(canvas, bg=c["bg"])
        f_id = canvas.create_window((0, 0), window=f, anchor="nw")
        f.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(f_id, width=e.width))
        
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        self.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>"))

        r = 0
        # البيانات الأساسية
        tk.Label(f, text="رقم الإصلاح:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.no_var, width=25, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الجهاز *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.device_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.device_var, values=list(self._device_map.keys()), state="readonly", width=40).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="اسم الفني/الورشة *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.tech_var = tk.StringVar()
        tk.Entry(f, textvariable=self.tech_var, width=40).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="جهة الاتصال:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.contact_var = tk.StringVar()
        tk.Entry(f, textvariable=self.contact_var, width=40).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="المورد:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.partner_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.partner_var, values=list(self._partner_map.keys()), state="readonly", width=40).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تاريخ الإرسال:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.sent_var = tk.StringVar()
        tk.Entry(f, textvariable=self.sent_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تاريخ الإرجاع المتوقع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.expected_var = tk.StringVar()
        tk.Entry(f, textvariable=self.expected_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تاريخ الإرجاع الفعلي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.actual_var = tk.StringVar()
        tk.Entry(f, textvariable=self.actual_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="💰 التكاليف", bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).grid(row=r, column=0, columnspan=2, sticky="w", padx=5, pady=10)
        r += 1

        tk.Label(f, text="تكلفة قطع الغيار:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.spare_cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.spare_cost_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تكلفة العمالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.labor_cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.labor_cost_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تكلفة النقل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.transport_cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.transport_cost_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="تكاليف أخرى:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.other_cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.other_cost_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="إجمالي التكلفة:", bg=c["bg"], font=("Arial", 11, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.total_cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.total_cost_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.status_var = tk.StringVar(value="sent")
        ttk.Combobox(f, textvariable=self.status_var, values=["sent", "in_repair", "returned", "cancelled"], state="readonly", width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="وصف المشكلة:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=5)
        self.problem_text = tk.Text(f, width=40, height=3)
        self.problem_text.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=5)
        self.notes_text = tk.Text(f, width=40, height=3)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        make_button(f, "🔄 حساب الإجمالي", self._calc_total, "info", 15).grid(row=r, column=0, columnspan=2, pady=10)

    def _calc_total(self):
        try:
            spare = float(self.spare_cost_var.get() or 0)
            labor = float(self.labor_cost_var.get() or 0)
            transport = float(self.transport_cost_var.get() or 0)
            other = float(self.other_cost_var.get() or 0)
            total = spare + labor + transport + other
            self.total_cost_var.set(f"{total:.2f}")
        except ValueError:
            pass

    def _load(self, rid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM maintenance_external_repairs WHERE id=?", (rid,))
        row = cur.fetchone()
        conn.close()
        if not row: return

        self.no_var.set(row["repair_no"] or "")
        self.date_var.set(row["repair_date"] or "")
        self.sent_var.set(row["sent_date"] or "")
        self.expected_var.set(row["expected_return_date"] or "")
        self.actual_var.set(row["actual_return_date"] or "")
        self.tech_var.set(row["technician_name"] or "")
        self.contact_var.set(row["vendor_contact"] or "")
        self.spare_cost_var.set(str(row["total_spare_cost"] or 0))
        self.labor_cost_var.set(str(row["total_labor_cost"] or 0))
        self.transport_cost_var.set(str(row["total_transport_cost"] or 0))
        self.other_cost_var.set(str(row["total_other_cost"] or 0))
        self.total_cost_var.set(str(row["total_cost"] or 0))
        self.status_var.set(row["status"] or "sent")
        if row["problem_description"]: self.problem_text.insert("1.0", row["problem_description"])
        if row["notes"]: self.notes_text.insert("1.0", row["notes"])
        
        for k, v in self._device_map.items():
            if v == row["device_id"]: self.device_var.set(k); break
        if row["partner_id"]:
            for k, v in self._partner_map.items():
                if v == row["partner_id"]: self.partner_var.set(k); break

    def _save(self):
        device_name = self.device_var.get()
        if not device_name or device_name not in self._device_map:
            return messagebox.showwarning("تنبيه", "اختر الجهاز", parent=self)
        if not self.tech_var.get().strip():
            return messagebox.showwarning("تنبيه", "اسم الفني/الورشة مطلوب", parent=self)

        device_id = self._device_map[device_name]
        partner_id = self._partner_map.get(self.partner_var.get())

        try:
            spare = float(self.spare_cost_var.get() or 0)
            labor = float(self.labor_cost_var.get() or 0)
            transport = float(self.transport_cost_var.get() or 0)
            other = float(self.other_cost_var.get() or 0)
        except ValueError:
            spare = labor = transport = other = 0
        total = spare + labor + transport + other

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.repair_id:
                cur.execute("""
                    UPDATE maintenance_external_repairs SET
                        repair_date=?, device_id=?, partner_id=?, problem_description=?,
                        sent_date=?, expected_return_date=?, actual_return_date=?,
                        technician_name=?, vendor_contact=?, total_spare_cost=?,
                        total_labor_cost=?, total_transport_cost=?, total_other_cost=?,
                        total_cost=?, status=?, notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.date_var.get(), device_id, partner_id, self.problem_text.get("1.0", "end").strip(),
                    self.sent_var.get() or None, self.expected_var.get() or None, self.actual_var.get() or None,
                    self.tech_var.get(), self.contact_var.get() or None, spare, labor, transport, other, total,
                    self.status_var.get(), self.notes_text.get("1.0", "end").strip() or None, self.repair_id,
                ))
            else:
                code = generate_code_safe("maintenance_external_repairs", "EXT-", self.company_id, pad=4)
                cur.execute("""
                    INSERT INTO maintenance_external_repairs
                    (company_id, repair_no, repair_date, device_id, partner_id,
                     problem_description, sent_date, expected_return_date,
                     actual_return_date, technician_name, vendor_contact,
                     total_spare_cost, total_labor_cost, total_transport_cost,
                     total_other_cost, total_cost, status, notes)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, code, self.date_var.get(), device_id, partner_id,
                    self.problem_text.get("1.0", "end").strip(), self.sent_var.get() or None,
                    self.expected_var.get() or None, self.actual_var.get() or None,
                    self.tech_var.get(), self.contact_var.get() or None, spare, labor,
                    transport, other, total, self.status_var.get(),
                    self.notes_text.get("1.0", "end").strip() or None,
                ))
            conn.commit()
            messagebox.showinfo("تم", "تم حفظ الإصلاح الخارجي", parent=self.app)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
        finally:
            conn.close()

class ExpenseDialog(tk.Toplevel):
    # (نفس الكود السابق، لا يحتاج تعديل)
    def __init__(self, app, company_id, on_save, expense_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.expense_id = expense_id
        c = get_colors()
        self.configure(bg=c["bg"])
        self.title("تعديل مصروف" if expense_id else "مصروف جديد")
        self.geometry("600x500")
        self.transient(app)
        self.grab_set()
        self._build(c)
        if expense_id: self._load(expense_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10)
        btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(f, text="التاريخ:", bg=c["bg"]).pack(anchor="e", pady=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var).pack(fill="x", pady=5)
        tk.Label(f, text="المبلغ:", bg=c["bg"]).pack(anchor="e", pady=5)
        self.amount_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.amount_var).pack(fill="x", pady=5)
        tk.Label(f, text="الوصف:", bg=c["bg"]).pack(anchor="e", pady=5)
        self.desc_text = tk.Text(f, height=3)
        self.desc_text.pack(fill="x", pady=5)

    def _load(self, eid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM maintenance_expenses WHERE id=?", (eid,))
        row = cur.fetchone()
        conn.close()
        if row:
            self.date_var.set(row["expense_date"] or "")
            self.amount_var.set(str(row["amount"] or 0))
            if row["description"]: self.desc_text.insert("1.0", row["description"])

    def _save(self):
        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.expense_id:
                cur.execute("UPDATE maintenance_expenses SET expense_date=?, amount=?, description=? WHERE id=?",
                    (self.date_var.get(), float(self.amount_var.get() or 0), self.desc_text.get("1.0", "end").strip(), self.expense_id))
            else:
                cur.execute("INSERT INTO maintenance_expenses (company_id, expense_date, amount, description) VALUES (?, ?, ?, ?)",
                    (self.company_id, self.date_var.get(), float(self.amount_var.get() or 0), self.desc_text.get("1.0", "end").strip()))
            conn.commit()
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
        finally:
            conn.close()

class ReturnLogDialog(tk.Toplevel):
    # (نفس الكود السابق، لا يحتاج تعديل)
    def __init__(self, app, company_id, on_save, log_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.log_id = log_id
        c = get_colors()
        self.configure(bg=c["bg"])
        self.title("تعديل سجل إرجاع" if log_id else "سجل إرجاع جديد")
        self.geometry("600x500")
        self.transient(app)
        self.grab_set()
        self._build(c)
        if log_id: self._load(log_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10)
        btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(f, text="التاريخ:", bg=c["bg"]).pack(anchor="e", pady=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var).pack(fill="x", pady=5)
        tk.Label(f, text="المستلم:", bg=c["bg"]).pack(anchor="e", pady=5)
        self.receiver_var = tk.StringVar()
        tk.Entry(f, textvariable=self.receiver_var).pack(fill="x", pady=5)
        tk.Label(f, text="ملاحظات:", bg=c["bg"]).pack(anchor="e", pady=5)
        self.notes_text = tk.Text(f, height=3)
        self.notes_text.pack(fill="x", pady=5)

    def _load(self, lid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM maintenance_return_logs WHERE id=?", (lid,))
        row = cur.fetchone()
        conn.close()
        if row:
            self.date_var.set(row["log_date"] or "")
            self.receiver_var.set(row["received_by"] or "")
            if row["notes"]: self.notes_text.insert("1.0", row["notes"])

    def _save(self):
        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.log_id:
                cur.execute("UPDATE maintenance_return_logs SET log_date=?, received_by=?, notes=? WHERE id=?",
                    (self.date_var.get(), self.receiver_var.get(), self.notes_text.get("1.0", "end").strip(), self.log_id))
            else:
                cur.execute("INSERT INTO maintenance_return_logs (company_id, log_date, received_by, notes) VALUES (?, ?, ?, ?)",
                    (self.company_id, self.date_var.get(), self.receiver_var.get(), self.notes_text.get("1.0", "end").strip()))
            conn.commit()
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
        finally:
            conn.close()
