# -*- coding: utf-8 -*-
"""
Factory v3 — Maintenance Module (v1.2 — Full)
"""
import os
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    bind_windows_shortcuts, attach_standard_events, generate_code_safe,
    build_standard_screen,
)
from core.accounting_engine import post_maintenance_spare_part
import modules.maintenance_dialogs as maintenance_dialogs

PRIORITY_LABELS = {
    "low": "منخفضة",
    "normal": "عادية",
    "high": "عالية",
    "urgent": "عاجلة",
}


class MaintenanceModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="🔧 الصيانة", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # [P23] Safe Tab Builds
        def _safe_build(tab_frame, tab_cls, *args, **kwargs):
            try:
                if isinstance(tab_cls, str):
                    import importlib
                    mod_path, cls_name = tab_cls.rsplit('.', 1)
                    mod = importlib.import_module(mod_path)
                    cls = getattr(mod, cls_name)
                    cls(*args, **kwargs).build()
                else:
                    tab_cls(*args, **kwargs).build()
            except Exception as e:
                import traceback; traceback.print_exc()
                print(f"[MAINT/{tab_frame}] {e}")
                tk.Label(tab_frame, text=f"⚠️ خطأ في تحميل التاب:\n{e}", bg=c["bg"], fg="red").pack(pady=50)

        tab1 = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab1, text="🖥️ الأجهزة")
        _safe_build(tab1, DevicesTab, self.app, self.company_id, tab1)

        tab2 = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab2, text="🛠️ طلبات الصيانة")
        _safe_build(tab2, RequestsTab, self.app, self.company_id, tab2)

        tab3 = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab3, text="⚙️ قطع الغيار")
        _safe_build(tab3, SparePartsTab, self.app, self.company_id, tab3)

        tab4 = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab4, text="🔧 إصلاحات خارجية")
        _safe_build(tab4, ExternalRepairsTab, self.app, self.company_id, tab4)

        tab5 = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab5, text="💰 مصروفات الصيانة")
        _safe_build(tab5, ExpensesTab, self.app, self.company_id, tab5)

        tab6 = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab6, text="📋 سجلات الإرجاع")
        _safe_build(tab6, ReturnLogsTab, self.app, self.company_id, tab6)

        tab_prev = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab_prev, text="📅 الصيانة الوقائية")
        _safe_build(tab_prev, "modules.maintenance_preventive.PreventiveMaintenanceTab", self.app, self.company_id, tab_prev)

        # تاب التقارير
        try:
            from modules.maintenance_reports import MaintenanceReportsModule
            tab7 = tk.Frame(notebook, bg=c["bg"])
            notebook.add(tab7, text="📊 التقارير")
            MaintenanceReportsModule(self.app).show(parent=tab7)
        except Exception as e:
            tk.Label(tab6, text=f"⚠️ التقارير غير متوفرة: {e}",
                     bg=c["bg"], fg="red").pack()

# ============================================================
# TAB 1: DEVICES
# ============================================================
class DevicesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "🖥️ الأجهزة", self._refresh, self._add, self._edit, self._delete, None, None, self._on_search)
        self.search_var = screen["search_var"]; self.status_label = screen["status_label"]
        cols = ("ID", "الكود", "اسم الجهاز", "الفئة", "الماركة", "الموديل",
                "السيريال", "تاريخ الشراء", "نهاية الضمان", "الموقع",
                "العميل/المالك", "الحالة")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 100, 180, 100, 100, 100, 120, 100, 100, 120, 150, 100], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT d.id, d.code, d.device_name, d.category, d.brand, d.model,
                   d.serial_no, d.purchase_date, d.warranty_end_date, d.location,
                   d.status, d.partner_id,
                   p.name AS partner_name
            FROM maintenance_devices d
            LEFT JOIN partners p ON d.partner_id = p.id
            WHERE d.company_id=? AND d.is_deleted=0
            ORDER BY d.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} جهاز")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            status_ar = {"active": "نشط", "in_repair": "تحت الصيانة", "retired": "خارج الخدمة"}.get(row["status"], row["status"])
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"], (row["device_name"] if "device_name" in row.keys() else None),
                row["category"] or "-",
                row["brand"] or "-", row["model"] or "-",
                row["serial_no"] or "-",
                row["purchase_date"] or "-",
                row["warranty_end_date"] or "-",
                row["location"] or "-",
                (row["partner_name"] if "partner_name" in row.keys() else None) or "-",
                status_ar,
            ))

    def _on_search(self, value):
        if not value: self._render(self._all_rows); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["device_name"]).lower() or v in str(r["serial_no"] or "").lower() or v in str(r["partner_name"] or "").lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): DeviceDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: DeviceDialog(self.app, self.company_id, self._refresh, device_id=iid)
    def _delete(self):
        iid = self._sel()
        if not iid: return
        if messagebox.askyesno("تأكيد", "حذف الجهاز؟ (حذف منطقي)", parent=self.app):
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE maintenance_devices SET is_deleted=1 WHERE id=?", (iid,)); conn.commit(); conn.close()
            self._refresh()

class DeviceDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, device_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.device_id = device_id
        c = get_colors(); setup_dynamic_window(self, "تعديل جهاز" if device_id else "جهاز جديد", 700, 600)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()
        
        self._partner_map = {}
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 AND type IN ('customer', 'both')", (company_id,))
        self._partner_map = {"": None}
        for r in cur.fetchall(): self._partner_map[r["name"]] = r["id"]
        conn.close()

        self._build(c)
        if device_id: self._load(device_id)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0
        tk.Label(f, text="الكود:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar(value=generate_code_safe("maintenance_devices", "DEV-", self.company_id, 3) if not self.device_id else "")
        tk.Entry(f, textvariable=self.code_var, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1
        
        tk.Label(f, text="اسم الجهاز *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar(); tk.Entry(f, textvariable=self.name_var, width=40).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="الفئة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.category_var = tk.StringVar(); tk.Entry(f, textvariable=self.category_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1
        
        tk.Label(f, text="الماركة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.brand_var = tk.StringVar(); tk.Entry(f, textvariable=self.brand_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1
        
        tk.Label(f, text="الموديل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.model_var = tk.StringVar(); tk.Entry(f, textvariable=self.model_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1
        
        tk.Label(f, text="السيريال:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.serial_var = tk.StringVar(); tk.Entry(f, textvariable=self.serial_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="تاريخ الشراء:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.purchase_date_var = tk.StringVar(); tk.Entry(f, textvariable=self.purchase_date_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="نهاية الضمان:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.warranty_var = tk.StringVar(); tk.Entry(f, textvariable=self.warranty_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="الموقع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.location_var = tk.StringVar(); tk.Entry(f, textvariable=self.location_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1
        
        tk.Label(f, text="العميل/المالك:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.partner_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.partner_var, values=list(self._partner_map.keys()), state="readonly", width=37).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="دورية الصيانة (أيام):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.freq_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.freq_var).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        self.active_var = tk.IntVar(value=1); tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=10)
        
        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load(self, did):
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT * FROM maintenance_devices WHERE id=?", (did,)); d = cur.fetchone(); conn.close()
        if d:
            self.code_var.set(d["code"]); self.name_var.set(d["device_name"])
            self.category_var.set(d["category"] or "")
            self.brand_var.set(d["brand"] or "")
            self.model_var.set(d["model"] or ""); self.serial_var.set(d["serial_no"] or "")
            self.purchase_date_var.set(d["purchase_date"] or "")
            self.warranty_var.set(d["warranty_end_date"] or "")
            self.location_var.set(d["location"] or "")
            self.active_var.set(int(d["is_active"] or 1))
            if "preventive_frequency_days" in d.keys():
                self.freq_var.set(str(d["preventive_frequency_days"] or 0))
            if "preventive_frequency_days" in d.keys():
                self.freq_var.set(str(d["preventive_frequency_days"] or 0))
            if d["partner_id"]:
                for k, v in self._partner_map.items():
                    if v == d["partner_id"]: self.partner_var.set(k); break

    def _save(self):
        if not self.name_var.get().strip():
            messagebox.showwarning("تنبيه", "اسم الجهاز مطلوب", parent=self)
            return
        conn = get_conn(); cur = conn.cursor()
        try:
            pid = self._partner_map.get(self.partner_var.get())
            if self.device_id:
                cur.execute("""
                    UPDATE maintenance_devices SET
                        device_name=?, category=?, brand=?, model=?, serial_no=?,
                        purchase_date=?, warranty_end_date=?, location=?,
                        partner_id=?, is_active=?, preventive_frequency_days=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.name_var.get(), self.category_var.get() or None,
                    self.brand_var.get() or None, self.model_var.get() or None,
                    self.serial_var.get() or None,
                    self.purchase_date_var.get() or None,
                    self.warranty_var.get() or None,
                    self.location_var.get() or None,
                    pid, self.active_var.get(), int(float(self.freq_var.get() or 0)), self.device_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO maintenance_devices
                    (company_id, code, device_name, category, brand, model,
                     serial_no, purchase_date, warranty_end_date, location,
                     partner_id, is_active, preventive_frequency_days)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, self.code_var.get(),
                    self.name_var.get(), self.category_var.get() or None,
                    self.brand_var.get() or None, self.model_var.get() or None,
                    self.serial_var.get() or None,
                    self.purchase_date_var.get() or None,
                    self.warranty_var.get() or None,
                    self.location_var.get() or None,
                    pid, self.active_var.get(), int(float(self.freq_var.get() or 0)),
                ))
            conn.commit(); conn.close(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)
# ============================================================
# TAB 2: REQUESTS
# ============================================================
class RequestsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "🛠️ طلبات الصيانة", self._refresh, self._add, self._edit, self._delete, self._print, None, self._on_search)
        self.search_var = screen["search_var"]; self.status_label = screen["status_label"]
        cols = ("ID", "رقم الطلب", "التاريخ", "الجهاز", "العميل",
                "الفني", "الأولوية", "الوقت المستغرق", "الحالة", "التكلفة")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 110, 100, 180, 150, 130, 90, 100, 100, 100], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, print_cb=self._print, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT r.id, r.request_no, r.request_date, r.status, r.total_cost,
                   r.priority, r.actual_hours,
                   d.device_name, p.name AS partner_name,
                   e.name AS technician_name
            FROM maintenance_requests r
            LEFT JOIN maintenance_devices d ON r.device_id = d.id
            LEFT JOIN partners p ON r.partner_id = p.id
            LEFT JOIN employees e ON r.technician_id = e.id
            WHERE r.company_id=? AND r.is_deleted=0
            ORDER BY r.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} طلب")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            status_ar = {
                "received": "مستلم", "diagnosing": "فحص",
                "repairing": "تحت الإصلاح", "done": "منتهي",
                "delivered": "تم التسليم", "cancelled": "ملغي",
            }.get(row["status"], row["status"])
            priority_ar = PRIORITY_LABELS.get(row["priority"], row["priority"] or "عادية")
            actual = row["actual_hours"] or 0
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], (row["request_no"] if "request_no" in row.keys() else None), (row["request_date"] if "request_date" in row.keys() else None),
                (row["device_name"] if "device_name" in row.keys() else None) or "-", (row["partner_name"] if "partner_name" in row.keys() else None) or "-",
                (row["technician_name"] if "technician_name" in row.keys() else None) or "-",
                priority_ar,
                f"{actual:.1f} س" if actual > 0 else "-",
                status_ar,
                f"{row['total_cost']:,.2f}",
            ))

    def _on_search(self, value):
        if not value: self._render(self._all_rows); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["request_no"]).lower() or v in str(r["device_name"] or "").lower() or v in str(r["partner_name"] or "").lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): RequestDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: RequestDialog(self.app, self.company_id, self._refresh, request_id=iid)
    def _delete(self):
        iid = self._sel()
        if not iid: return
        if messagebox.askyesno("تأكيد", "حذف الطلب؟", parent=self.app):
            conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE maintenance_requests SET is_deleted=1 WHERE id=?", (iid,)); conn.commit(); conn.close(); self._refresh()
    def _print(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر طلباً أولاً", parent=self.app)
        try:
            from printing.maintenance_pdf import preview_maintenance_request
            preview_maintenance_request(iid, self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المعاينة: {e}", parent=self.app)

class RequestDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, request_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.request_id = request_id
        c = get_colors(); setup_dynamic_window(self, "طلب صيانة", 700, 600); self.configure(bg=c["bg"]); self.transient(app); self.grab_set()
        
        self._device_map = {}
        self._tech_map = {"": None}
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, device_name FROM maintenance_devices WHERE company_id=? AND is_deleted=0", (company_id,))
        self._device_map = {r["device_name"]: r["id"] for r in cur.fetchall()}
        cur.execute("""
            SELECT id, name FROM employees
            WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name
        """, (company_id,))
        for r in cur.fetchall():
            self._tech_map[r["name"]] = r["id"]
        conn.close()

        self._build(c)
        if request_id: self._load(request_id)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0
        tk.Label(f, text="رقم الطلب:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.no_var = tk.StringVar(value=generate_code_safe("maintenance_requests", "REQ-", self.company_id, 4) if not self.request_id else "")
        tk.Entry(f, textvariable=self.no_var, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="الجهاز *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.device_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.device_var, values=list(self._device_map.keys()), state="readonly", width=37).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="الفني المسؤول:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.tech_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.tech_var, values=list(self._tech_map.keys()), state="readonly", width=37).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="الأولوية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.priority_var = tk.StringVar(value="normal")
        ttk.Combobox(f, textvariable=self.priority_var, values=list(PRIORITY_LABELS.keys()), state="readonly", width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="تاريخ التسليم المتوقع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.expected_var = tk.StringVar()
        tk.Entry(f, textvariable=self.expected_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="المشكلة:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=5)
        self.problem_text = tk.Text(f, width=40, height=3); self.problem_text.grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="التكلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.cost_var = tk.StringVar(value="0"); tk.Entry(f, textvariable=self.cost_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        tk.Label(f, text="الوقت المستغرق (ساعة):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.hours_var = tk.StringVar(value="0"); tk.Entry(f, textvariable=self.hours_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load(self, rid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT r.*, e.name AS technician_name FROM maintenance_requests r
            LEFT JOIN employees e ON r.technician_id = e.id
            WHERE r.id=?
        """, (rid,))
        r = cur.fetchone(); conn.close()
        if r:
            self.no_var.set(r["request_no"])
            self.problem_text.insert("1.0", r["problem_description"] or "")
            self.cost_var.set(str(r["total_cost"] or 0))
            self.priority_var.set(r["priority"] or "normal")
            self.expected_var.set(r["estimated_delivery_date"] or "")
            self.hours_var.set(str(r["actual_hours"] or 0))
            for k, v in self._device_map.items():
                if v == r["device_id"]: self.device_var.set(k); break
            if r["technician_id"]:
                for k, v in self._tech_map.items():
                    if v == r["technician_id"]: self.tech_var.set(k); break

    def _save(self):
        did = self._device_map.get(self.device_var.get())
        if not did:
            messagebox.showwarning("تنبيه", "اختر الجهاز", parent=self)
            return
        try:
            cost = float(self.cost_var.get())
            hours = float(self.hours_var.get() or 0)
        except Exception:
            cost = 0.0
            hours = 0.0
        tech_id = self._tech_map.get(self.tech_var.get())
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.request_id:
                cur.execute("""
                    UPDATE maintenance_requests SET
                        device_id=?, technician_id=?, priority=?, estimated_delivery_date=?,
                        problem_description=?, total_cost=?, actual_hours=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    did, tech_id, self.priority_var.get(), self.expected_var.get() or None,
                    self.problem_text.get("1.0", "end").strip(), cost, hours,
                    self.request_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO maintenance_requests
                    (company_id, request_no, request_date, device_id, technician_id,
                     priority, estimated_delivery_date, problem_description,
                     total_cost, actual_hours)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, self.no_var.get(),
                    datetime.now().strftime("%Y-%m-%d"), did, tech_id,
                    self.priority_var.get(), self.expected_var.get() or None,
                    self.problem_text.get("1.0", "end").strip(), cost, hours,
                ))
            conn.commit(); conn.close(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)
# ============================================================
# TAB 3: SPARE PARTS
# ============================================================
class SparePartsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "⚙️ قطع الغيار", self._refresh, self._add, self._edit, self._delete, None, self._post, self._on_search)
        self.search_var = screen["search_var"]; self.status_label = screen["status_label"]
        cols = ("م", "التاريخ", "الطلب المرتبط", "الصنف", "الكمية", "التكلفة", "الحالة")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 100, 150, 250, 80, 100, 100], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, post_cb=self._post, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT sp.*, i.name AS item_name, r.request_no 
            FROM maintenance_spare_parts sp
            LEFT JOIN items i ON sp.item_id = i.id
            LEFT JOIN maintenance_requests r ON sp.request_id = r.id
            WHERE sp.company_id=? AND sp.is_deleted=0 ORDER BY sp.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} قطعة")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            status_ar = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى"}.get(row["status"], row["status"])
            self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["created_at"][:10], (row["request_no"] if "request_no" in row.keys() else None) or "-", row["item_name"] or "-", f"{row['quantity']:,.2f}", f"{row['total_cost']:,.2f}", status_ar))

    def _on_search(self, value):
        if not value: self._render(self._all_rows); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["item_name"]).lower() or v in str(r["request_no"] or "").lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _get_status(self, iid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM maintenance_spare_parts WHERE id=?", (iid,)); r = cur.fetchone(); conn.close()
        return r["status"] if r else None

    def _add(self): SparePartDialog(self.app, self.company_id, self._refresh)
    
    def _edit(self):
        iid = self._sel()
        if not iid: return
        if self._get_status(iid) == "posted": return messagebox.showwarning("تنبيه", "لا يمكن تعديل قطعة مرحّلة", parent=self.app)
        SparePartDialog(self.app, self.company_id, self._refresh, part_id=iid)
        
    def _delete(self):
        iid = self._sel()
        if not iid: return
        if self._get_status(iid) == "posted": return messagebox.showwarning("تنبيه", "لا يمكن حذف قطعة مرحّلة", parent=self.app)
        if messagebox.askyesno("تأكيد", "حذف القطعة؟", parent=self.app):
            conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE maintenance_spare_parts SET is_deleted=1 WHERE id=?", (iid,)); conn.commit(); conn.close(); self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid: return
        if self._get_status(iid) == "posted": return messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "ترحيل القطعة؟ (سيتم خصمها من المخزون وإضافة قيد محاسبي)", parent=self.app): return
        try:
            post_maintenance_spare_part(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

class SparePartDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, part_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.part_id = part_id
        c = get_colors(); setup_dynamic_window(self, "قطعة غيار", 600, 500); self.configure(bg=c["bg"]); self.transient(app); self.grab_set()
        
        self._item_map = {}; self._req_map = {}
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name, cost FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1", (company_id,))
        self._item_map = {r["name"]: {"id": r["id"], "cost": r["cost"]} for r in cur.fetchall()}
        cur.execute("SELECT id, request_no FROM maintenance_requests WHERE company_id=? AND is_deleted=0", (company_id,))
        self._req_map = {"": None}
        for r in cur.fetchall(): self._req_map[r["request_no"]] = r["id"]
        conn.close()

        self._build(c)
        if part_id: self._load(part_id)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0
        tk.Label(f, text="الطلب المرتبط:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.req_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.req_var, values=list(self._req_map.keys()), state="readonly", width=37).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1
        
        tk.Label(f, text="الصنف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.item_var = tk.StringVar(); cb = ttk.Combobox(f, textvariable=self.item_var, values=list(self._item_map.keys()), state="readonly", width=37)
        cb.grid(row=r, column=1, sticky="w", padx=5, pady=5); cb.bind("<<ComboboxSelected>>", lambda e: self._on_item_change()); r += 1
        
        tk.Label(f, text="الكمية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.qty_var = tk.StringVar(value="1"); tk.Entry(f, textvariable=self.qty_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1
        
        tk.Label(f, text="تكلفة الوحدة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.cost_var = tk.StringVar(value="0"); tk.Entry(f, textvariable=self.cost_var).grid(row=r, column=1, sticky="w", padx=5, pady=5); r += 1

        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _on_item_change(self):
        item = self.item_var.get()
        if item in self._item_map:
            self.cost_var.set(str(self._item_map[item]["cost"] or 0))

    def _load(self, pid):
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT * FROM maintenance_spare_parts WHERE id=?", (pid,)); p = cur.fetchone(); conn.close()
        if p:
            self.qty_var.set(str(p["quantity"])); self.cost_var.set(str(p["unit_cost"] or 0))
            for k, v in self._item_map.items():
                if v["id"] == p["item_id"]: self.item_var.set(k); break
            for k, v in self._req_map.items():
                if v == p["request_id"]: self.req_var.set(k); break

    def _save(self):
        item_name = self.item_var.get()
        if item_name not in self._item_map: return messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
        item_id = self._item_map[item_name]["id"]
        try: qty = float(self.qty_var.get()); cost = float(self.cost_var.get())
        except: return messagebox.showwarning("تنبيه", "أرقام غير صحيحة", parent=self)
        
        req_id = self._req_map.get(self.req_var.get())
        
        conn = get_conn(); cur = conn.cursor()
        try:
            # [P24] Added ref_id to satisfy NOT NULL constraint
            if self.part_id:
                cur.execute("UPDATE maintenance_spare_parts SET item_id=?, quantity=?, unit_cost=?, total_cost=?, request_id=?, ref_id=? WHERE id=?",
                    (item_id, qty, cost, qty*cost, req_id, req_id, self.part_id))
            else:
                cur.execute("INSERT INTO maintenance_spare_parts (company_id, request_id, item_id, quantity, unit_cost, total_cost, ref_type, ref_id) VALUES (?,?,?,?,?,?, 'request', ?)",
                    (self.company_id, req_id, item_id, qty, cost, qty*cost, req_id))
            conn.commit(); conn.close(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# TAB 4: EXTERNAL REPAIRS
# ============================================================
class ExternalRepairsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "🔧 الإصلاحات الخارجية",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None
        )
        self.status_label = screen["status_label"]
        cols = ("ID", "رقم الإصلاح", "التاريخ", "الجهاز", "الورشة",
                "التكلفة", "الحالة")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 120, 100, 200, 150, 100, 100], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add
        )
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT er.id, er.repair_no, er.repair_date,
                   COALESCE(er.technician_name, er.vendor_contact, '-') AS workshop,
                   er.total_cost, er.status, d.device_name
            FROM maintenance_external_repairs er
            LEFT JOIN maintenance_devices d ON er.device_id = d.id
            WHERE er.company_id=? AND er.is_deleted=0
            ORDER BY er.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        status_map = {
            "sent": "مُرسل", "in_repair": "تحت الإصلاح",
            "returned": "تم الإرجاع", "cancelled": "ملغى"
        }
        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["repair_no"], row["repair_date"],
                (row["device_name"] if "device_name" in row.keys() else None) or "-", (row["workshop"] if "workshop" in row.keys() else "-") or "-",
                f"{row['total_cost'] or 0:,.2f}",
                status_map.get(row["status"], row["status"]),
            ))
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} إصلاح")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        maintenance_dialogs.ExternalRepairDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            return
        maintenance_dialogs.ExternalRepairDialog(self.app, self.company_id, self._refresh, repair_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if messagebox.askyesno("تأكيد", "حذف الإصلاح؟", parent=self.app):
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE maintenance_external_repairs SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
            conn.close()
            self._refresh()


# ============================================================
# TAB 5: EXPENSES
# ============================================================
class ExpensesTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "💰 مصروفات الصيانة",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None
        )
        self.status_label = screen["status_label"]
        cols = ("ID", "رقم المصروف", "التاريخ", "النوع",
                "المبلغ", "الوصف", "الطلب")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 120, 100, 100, 100, 250, 120], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add
        )
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT e.id, e.expense_date, e.expense_type, e.amount, e.description,
                   e.ref_type, e.ref_id,
                   CASE
                       WHEN e.ref_type = 'request' THEN r.request_no
                       WHEN e.ref_type = 'external_repair' THEN er.repair_no
                       ELSE '-'
                   END AS ref_no
            FROM maintenance_expenses e
            LEFT JOIN maintenance_requests r ON e.ref_type = 'request' AND e.ref_id = r.id
            LEFT JOIN maintenance_external_repairs er ON e.ref_type = 'external_repair' AND e.ref_id = er.id
            WHERE e.company_id=? AND e.is_deleted=0
            ORDER BY e.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        type_map = {
            "spare_part": "قطعة غيار", "labor": "أجرة",
            "transport": "نقل", "other": "أخرى"
        }
        for idx, row in enumerate(self._all_rows, 1):
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], f"EXP-{row['id']:04d}", row["expense_date"],
                type_map.get(row["expense_type"], row["expense_type"] or "-"),
                f"{row['amount'] or 0:,.2f}",
                (row["description"] or "-")[:40],
                (row["request_no"] if "request_no" in row.keys() else None) or "-",
            ))
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} مصروف")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        maintenance_dialogs.ExpenseDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            return
        maintenance_dialogs.ExpenseDialog(self.app, self.company_id, self._refresh, expense_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if messagebox.askyesno("تأكيد", "حذف المصروف؟", parent=self.app):
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE maintenance_expenses SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
            conn.close()
            self._refresh()


# ============================================================
# TAB 6: RETURN LOGS
# ============================================================
class ReturnLogsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📋 سجلات الإرجاع",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None
        )
        self.status_label = screen["status_label"]
        cols = ("ID", "التاريخ", "الجهاز", "المستلم",
                "التوقيع", "ملاحظات")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 100, 200, 150, 100, 250], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add
        )
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT rl.id, rl.log_date, rl.received_by, rl.notes,
                   d.device_name
            FROM maintenance_return_logs rl
            LEFT JOIN maintenance_devices d ON rl.device_id = d.id
            WHERE rl.company_id=?
            ORDER BY rl.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], (row["log_date"] if "log_date" in row.keys() else None),
                (row["device_name"] if "device_name" in row.keys() else None) or "-",
                (row["received_by"] if "received_by" in row.keys() else None) or "-",
                "✓",  # توقيع
                ((row["notes"] if "notes" in row.keys() else None) or "-")[:40],
            ))
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} سجل إرجاع")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        maintenance_dialogs.ReturnLogDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            return
        maintenance_dialogs.ReturnLogDialog(self.app, self.company_id, self._refresh, log_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if messagebox.askyesno("تأكيد", "حذف السجل؟", parent=self.app):
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM maintenance_return_logs WHERE id=?", (iid,))
            conn.commit()
            conn.close()
            self._refresh()


# [LOCALIZE_v2]
