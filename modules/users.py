# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
import hashlib
import json

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    attach_standard_events, generate_code_safe, build_standard_screen
)

# ============================================================
# شجرة الصلاحيات الكاملة (مطابقة لـ Odoo 17)
# ============================================================
PERMISSIONS_TREE = {
    "الرئيسية": [
        ("home_view", "عرض لوحة التحكم"),
    ],
    "المبيعات": [
        ("sales_view", "عرض المبيعات"),
        ("sales_invoices", "عرض الفواتير"),
        ("sales_create", "إنشاء فاتورة"),
        ("sales_edit", "تعديل فاتورة"),
        ("sales_delete", "حذف فاتورة"),
        ("collections_view", "عرض التحصيلات"),
        ("collections_create", "إضافة تحصيل"),
        ("returns_view", "عرض المرتجعات"),
        ("returns_create", "إضافة مرتجع"),
        ("receipt_notes_view", "عرض أذون التسليم"),
        ("receipt_notes_create", "إنشاء إذن تسليم"),
    ],
    "المشتريات": [
        ("purchases_view", "عرض المشتريات"),
        ("purchases_invoices", "عرض الفواتير"),
        ("purchases_create", "إنشاء فاتورة"),
        ("purchases_edit", "تعديل فاتورة"),
        ("purchases_delete", "حذف فاتورة"),
        ("supplier_payments_view", "عرض المدفوعات"),
        ("supplier_payments_create", "إضافة دفعة"),
        ("purchase_returns_view", "عرض مرتجعات الشراء"),
        ("purchase_returns_create", "إنشاء مرتجع شراء"),
    ],
    "المخازن": [
        ("inventory_view", "عرض المخازن"),
        ("inventory_items", "عرض الأصناف"),
        ("inventory_items_create", "إضافة صنف"),
        ("inventory_items_edit", "تعديل صنف"),
        ("inventory_items_delete", "حذف صنف"),
        ("inventory_transfers", "التحويلات"),
        ("inventory_adjustments", "التسويات"),
        ("inventory_stock_report", "تقرير الأرصدة"),
    ],
    "السيريالات": [
        ("serials_view", "عرض السيريالات"),
        ("serials_create", "إضافة سيريال"),
        ("serials_edit", "تعديل سيريال"),
        ("serials_delete", "حذف سيريال"),
    ],
    "الشركاء": [
        ("partners_view", "عرض الشركاء"),
        ("partners_create", "إضافة شريك"),
        ("partners_edit", "تعديل شريك"),
        ("partners_delete", "حذف شريك"),
        ("customers_view", "عرض العملاء"),
        ("suppliers_view", "عرض الموردين"),
    ],
    "الإنتاج": [
        ("production_view", "عرض الإنتاج"),
        ("production_orders", "أوامر الإنتاج"),
        ("production_bom", "إدارة BOM"),
        ("production_issues", "صرف المكونات"),
        ("production_finish", "استلام المنتج التام"),
        ("production_import_export", "استيراد/تصدير BOM"),
    ],
    "المحاسبة": [
        ("accounting_view", "عرض المحاسبة"),
        ("accounting_coa", "دليل الحسابات"),
        ("accounting_entries", "القيود اليومية"),
        ("accounting_trial", "ميزان المراجعة"),
        ("accounting_balance", "الميزانية العمومية"),
    ],
    "الخزينة والبنوك": [
        ("treasury_view", "عرض الخزينة والبنوك"),
        ("treasury_cash", "إدارة النقدية"),
        ("treasury_banks", "إدارة البنوك"),
        ("treasury_receipts", "سندات القبض"),
        ("treasury_payments", "سندات الصرف"),
        ("treasury_checks", "إدارة الشيكات"),
    ],
    "الأصول الثابتة": [
        ("fixed_assets_view", "عرض الأصول الثابتة"),
        ("fixed_assets_create", "إضافة أصل"),
        ("fixed_assets_edit", "تعديل أصل"),
        ("fixed_assets_delete", "حذف أصل"),
        ("fixed_assets_depreciation", "حساب الإهلاك"),
        ("fixed_assets_transfers", "تحويلات الأصول"),
        ("fixed_assets_disposal", "التخلص من الأصول"),
        ("fixed_assets_reports", "تقارير الأصول"),
    ],
    "المستخدمين": [
        ("users_view", "عرض المستخدمين"),
        ("users_create", "إضافة مستخدم"),
        ("users_edit", "تعديل مستخدم"),
        ("users_delete", "حذف مستخدم"),
        ("roles_view", "عرض الأدوار"),
        ("roles_create", "إضافة دور"),
        ("roles_edit", "تعديل دور"),
        ("roles_delete", "حذف دور"),
    ],
    "الموظفين": [
        ("hr_view", "عرض الموظفين"),
        ("hr_create", "إضافة موظف"),
        ("hr_edit", "تعديل موظف"),
        ("hr_delete", "حذف موظف"),
        ("hr_attendance", "الحضور والانصراف"),
        ("hr_payroll", "الرواتب"),
        ("hr_leaves", "الإجازات"),
        ("hr_loans", "السلف"),
    ],
    "الصيانة": [
        ("maintenance_view", "عرض الصيانة"),
        ("maintenance_create", "إضافة طلب صيانة"),
        ("maintenance_edit", "تعديل طلب صيانة"),
        ("maintenance_delete", "حذف طلب صيانة"),
        ("maintenance_reports", "تقارير الصيانة"),
    ],
    "التقارير": [
        ("reports_view", "عرض مركز التقارير"),
        ("reports_sales", "تقارير المبيعات"),
        ("reports_sales_advanced", "تقارير المبيعات المتقدمة"),
        ("reports_purchases", "تقارير المشتريات"),
        ("reports_inventory", "تقارير المخازن"),
        ("reports_inventory_advanced", "تقارير المخازن المتقدمة"),
        ("reports_production", "تقارير الإنتاج"),
        ("reports_maintenance", "تقارير الصيانة"),
        ("reports_accounting", "تقارير المحاسبة"),
        ("reports_hr", "تقارير الموظفين"),
        ("reports_designer", "مصمم التقارير"),
        ("reports_designer_save", "حفظ التقارير المخصصة"),
        ("reports_designer_delete", "حذف التقارير المخصصة"),
    ],
    "المساهمين": [
        ("shareholders_view", "عرض المساهمين"),
        ("shareholders_create", "إضافة مساهم"),
        ("shareholders_transactions", "حركات المساهمين"),
    ],
    "التخطيط الإنتاجي": [
        ("mrp_planning_view", "عرض التخطيط الإنتاجي"),
        ("mrp_planning_edit", "تعديل الخطط"),
        ("mrp_planning_reports", "تقارير التخطيط"),
    ],
    "مراكز التكلفة": [
        ("analytic_view", "عرض مراكز التكلفة"),
        ("analytic_create", "إضافة مركز تكلفة"),
        ("analytic_edit", "تعديل مركز تكلفة"),
        ("analytic_reports", "تقارير مراكز التكلفة"),
    ],
    "الإعدادات": [
        ("settings_view", "عرض الإعدادات"),
        ("settings_companies", "إدارة الشركات"),
        ("settings_warehouses", "إدارة المخازن"),
        ("settings_banks", "إدارة البنوك"),
        ("settings_departments", "إدارة الأقسام"),
        ("settings_chart_of_accounts", "شجرة الحسابات"),
        ("settings_units", "وحدات القياس"),
        ("settings_taxes", "الضرائب"),
        ("settings_production_lines", "خطوط الإنتاج"),
        ("opening_balances", "أرصدة أول المدة"),
        ("db_cleaner", "تنظيف قاعدة البيانات"),
    ],
}


class UsersModule:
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
        tk.Label(header, text="👥 المستخدمين والصلاحيات", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_users = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab_users, text="👤 المستخدمين")
        UsersTab(self.app, self.company_id, tab_users).build()

        tab_roles = tk.Frame(notebook, bg=c["bg"]); notebook.add(tab_roles, text="🛡️ الأدوار")
        RolesTab(self.app, self.company_id, tab_roles).build()


class UsersTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "👤 إدارة المستخدمين", self._refresh, self._add, self._edit, self._delete, None, None, self._on_search)
        self.search_var = screen["search_var"]; self.status_label = screen["status_label"]
        
        cols = ("م", "اسم المستخدم", "الاسم الكامل", "الإيميل", "الدور", "نشط")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 150, 200, 150, 150, 60], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT u.*, r.name AS role_name 
            FROM users u 
            LEFT JOIN user_roles r ON u.role_id = r.id 
            WHERE u.company_id=? AND u.is_deleted=0 ORDER BY u.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} مستخدم")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["username"], row["full_name"], 
                row["email"] or "-", row["role_name"] or "-", 
                "✓" if row["is_active"] else "✗"
            ))

    def _on_search(self, value):
        if not value: self._render(self._all_rows); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["username"]).lower() or v in str(r["full_name"]).lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): UserDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: UserDialog(self.app, self.company_id, self._refresh, user_id=iid)
    def _delete(self):
        iid = self._sel()
        if not iid: return
        if iid == 1: return messagebox.showwarning("تنبيه", "لا يمكن حذف مدير النظام (admin)", parent=self.app)
        if messagebox.askyesno("تأكيد", "حذف المستخدم؟", parent=self.app):
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE users SET is_deleted=1, is_active=0 WHERE id=?", (iid,)); conn.commit(); conn.close()
            self._refresh()


class UserDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, user_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.user_id = user_id
        
        c = get_colors()
        setup_dynamic_window(self, "تعديل مستخدم" if user_id else "مستخدم جديد", 850, 750)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._role_map = {}
        self._perm_vars = {}
        
        self._load_lookups()
        self._build(c)
        
        if user_id: self._load_data(user_id)
        else: self._init_new()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM user_roles WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._role_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        # 1. البيانات الأساسية
        top_frame = tk.LabelFrame(self, text=" بيانات المستخدم ", bg=c["bg"], fg=c["primary"], padx=10, pady=10)
        top_frame.pack(fill="x", padx=15, pady=10)
        
        r = 0
        tk.Label(top_frame, text="اسم المستخدم *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.username_var = tk.StringVar(); tk.Entry(top_frame, textvariable=self.username_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1
        
        tk.Label(top_frame, text="الاسم الكامل *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar(); tk.Entry(top_frame, textvariable=self.name_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1
        
        tk.Label(top_frame, text="كلمة المرور:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.pass_var = tk.StringVar(); tk.Entry(top_frame, textvariable=self.pass_var, show="*", width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1
        
        tk.Label(top_frame, text="الإيميل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.email_var = tk.StringVar(); tk.Entry(top_frame, textvariable=self.email_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1
        
        tk.Label(top_frame, text="الدور:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.role_var = tk.StringVar(); ttk.Combobox(top_frame, textvariable=self.role_var, values=list(self._role_map.keys()), state="readonly", width=27).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        self.active_var = tk.IntVar(value=1); tk.Checkbutton(top_frame, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=10)

        # 2. شجرة الصلاحيات
        perm_frame = tk.LabelFrame(self, text=" صلاحيات الوصول للشاشات والأزرار ", bg=c["bg"], fg=c["primary"], padx=10, pady=10)
        perm_frame.pack(fill="both", expand=True, padx=15, pady=10)

        btn_bar = tk.Frame(perm_frame, bg=c["bg"])
        btn_bar.pack(fill="x", pady=(0, 10))
        make_button(btn_bar, "☑️ تحديد الكل", self._check_all, "success", 15).pack(side="right", padx=5)
        make_button(btn_bar, "☐ إلغاء الكل", self._uncheck_all, "danger", 15).pack(side="right", padx=5)

        canvas = tk.Canvas(perm_frame, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(perm_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=c["bg"])
        inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        # بناء شجرة الصلاحيات
        for module_name, perms in PERMISSIONS_TREE.items():
            mod_frame = tk.Frame(inner, bg=c["primary"], pady=2)
            mod_frame.pack(fill="x", pady=(10, 2))
            
            mod_var = tk.IntVar(value=0)
            self._perm_vars[f"{module_name}_ALL"] = mod_var
            cb_mod = tk.Checkbutton(mod_frame, text=f" 📁 {module_name}", variable=mod_var, bg=c["primary"], fg="white", font=("Arial", 11, "bold"), selectcolor="#2c3e50", command=lambda m=module_name: self._toggle_module(m))
            cb_mod.pack(side="right", padx=5)

            for perm_key, perm_label in perms:
                var = tk.IntVar(value=0)
                self._perm_vars[perm_key] = var
                cb = tk.Checkbutton(inner, text=perm_label, variable=var, bg=c["bg"], anchor="e", padx=30)
                cb.pack(fill="x", pady=1)

        # 3. أزرار الحفظ
        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=10)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _toggle_module(self, module_name):
        state = self._perm_vars[f"{module_name}_ALL"].get()
        for perm_key, _ in PERMISSIONS_TREE[module_name]:
            self._perm_vars[perm_key].set(state)

    def _check_all(self):
        for var in self._perm_vars.values(): var.set(1)

    def _uncheck_all(self):
        for var in self._perm_vars.values(): var.set(0)

    def _init_new(self):
        self.active_var.set(1)

    def _load_data(self, uid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE id=?", (uid,))
        u = cur.fetchone(); 
        if not u: conn.close(); self.destroy(); return
        
        self.username_var.set(u["username"]); self.name_var.set(u["full_name"])
        self.email_var.set(u["email"] or ""); self.active_var.set(int(u["is_active"] or 1))
        if u["role_id"]:
            for k, v in self._role_map.items():
                if v == u["role_id"]: self.role_var.set(k); break
        
        cur.execute("SELECT permissions_json FROM users WHERE id=?", (uid,))
        row = cur.fetchone()
        if row and row["permissions_json"]:
            try:
                perms = json.loads(row["permissions_json"])
                for key, var in self._perm_vars.items():
                    if perms.get(key): var.set(1)
            except: pass
        conn.close()

    def _save(self):
        username = self.username_var.get().strip()
        name = self.name_var.get().strip()
        if not username or not name: return messagebox.showwarning("تنبيه", "اسم المستخدم والاسم مطلوبان", parent=self)
        
        password = self.pass_var.get()
        pwd_hash = hashlib.sha256(password.encode()).hexdigest() if password else None
        
        role_id = self._role_map.get(self.role_var.get())
        
        perms = {key: var.get() for key, var in self._perm_vars.items()}
        perms_json = json.dumps(perms, ensure_ascii=False)
        
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.user_id:
                if pwd_hash:
                    cur.execute("UPDATE users SET username=?, full_name=?, password_hash=?, email=?, role_id=?, permissions_json=?, is_active=? WHERE id=?",
                        (username, name, pwd_hash, self.email_var.get(), role_id, perms_json, self.active_var.get(), self.user_id))
                else:
                    cur.execute("UPDATE users SET username=?, full_name=?, email=?, role_id=?, permissions_json=?, is_active=? WHERE id=?",
                        (username, name, self.email_var.get(), role_id, perms_json, self.active_var.get(), self.user_id))
            else:
                if not pwd_hash: return messagebox.showwarning("تنبيه", "كلمة المرور مطلوبة للمستخدم الجديد", parent=self)
                cur.execute("INSERT INTO users (company_id, username, full_name, password_hash, email, role_id, permissions_json, is_active) VALUES (?,?,?,?,?,?,?,?)",
                    (self.company_id, username, name, pwd_hash, self.email_var.get(), role_id, perms_json, self.active_var.get()))
            conn.commit(); conn.close(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)


class RolesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(self.parent, "🛡️ إدارة الأدوار", self._refresh, self._add, self._edit, self._delete, None, None, None)
        self.status_label = screen["status_label"]
        
        cols = ("م", "الكود", "الاسم", "الوصف")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 100, 200, 400], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM user_roles WHERE company_id=? AND is_deleted=0", (self.company_id,))
        for row in cur.fetchall():
            self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"], row["description"] or "-"))
        conn.close()
        if self.status_label: self.status_label.config(text="جاهز")

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): RoleDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: RoleDialog(self.app, self.company_id, self._refresh, role_id=iid)
    def _delete(self):
        iid = self._sel()
        if not iid: return
        if iid == 1: return messagebox.showwarning("تنبيه", "لا يمكن حذف دور مدير النظام", parent=self.app)
        if messagebox.askyesno("تأكيد", "حذف الدور؟", parent=self.app):
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE user_roles SET is_deleted=1 WHERE id=?", (iid,)); conn.commit(); conn.close()
            self._refresh()


class RoleDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, role_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.role_id = role_id
        
        c = get_colors()
        setup_dynamic_window(self, "تعديل دور" if role_id else "دور جديد", 500, 400)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()
        self._build(c)
        if role_id: self._load_data(role_id)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15); r=0
        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar(); tk.Entry(f, textvariable=self.code_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5); r+=1
        
        tk.Label(f, text="الاسم *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar(); tk.Entry(f, textvariable=self.name_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5); r+=1
        
        tk.Label(f, text="الوصف:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.desc_var = tk.StringVar(); tk.Entry(f, textvariable=self.desc_var, width=30).grid(row=r, column=1, sticky="w", padx=5, pady=5); r+=1

        btn = tk.Frame(self, bg=c["bg"]); btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_data(self, rid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM user_roles WHERE id=?", (rid,))
        r = cur.fetchone(); conn.close()
        if r:
            self.code_var.set(r["code"]); self.name_var.set(r["name"]); self.desc_var.set(r["description"] or "")

    def _save(self):
        code = self.code_var.get().strip(); name = self.name_var.get().strip()
        if not code or not name: return messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.role_id:
                cur.execute("UPDATE user_roles SET code=?, name=?, description=? WHERE id=?", (code, name, self.desc_var.get(), self.role_id))
            else:
                cur.execute("INSERT INTO user_roles (company_id, code, name, description) VALUES (?,?,?,?)", (self.company_id, code, name, self.desc_var.get()))
            conn.commit(); conn.close(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)

# [LOCALIZE_v2]
