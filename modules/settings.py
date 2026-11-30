# -*- coding: utf-8 -*-
"""
Factory v3 — Settings Module (v6.0 - Odoo Standards)
=====================================================
- توليد تلقائي للأكواد في كل شاشات الإضافة
- Context Manager لاتصالات قاعدة البيانات
- التحقق من صحة البيانات
- معايير أودو للحذف الناعم والأمان
"""
import os
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from contextlib import contextmanager

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window, generate_code_safe
)

# ============================================================
#   Context Manager لاتصالات قاعدة البيانات
# ============================================================
@contextmanager
def db_connection():
    """Context manager لفتح وإغلاق اتصال قاعدة البيانات تلقائياً"""
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()

# ============================================================
#   دوال التحقق من صحة البيانات
# ============================================================
def validate_positive_number(value, field_name="القيمة"):
    """التحقق من أن القيمة رقم موجب"""
    try:
        num = float(value)
        if num < 0:
            messagebox.showwarning("تنبيه", f"{field_name} يجب أن تكون قيمة موجبة", parent=None)
            return False
        return True
    except ValueError:
        messagebox.showwarning("تنبيه", f"{field_name} يجب أن تكون رقماً", parent=None)
        return False

def validate_required(value, field_name="الحقل"):
    """التحقق من أن الحقل مطلوب"""
    if not value or not value.strip():
        messagebox.showwarning("تنبيه", f"{field_name} مطلوب", parent=None)
        return False
    return True


class SettingsModule:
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
        tk.Label(header, text="⚙️ الإعدادات الرئيسية", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_companies = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_companies, text="🏢 الشركات")
        from modules.companies import CompaniesTab as NewCompaniesTab
        NewCompaniesTab(self.app, self.company_id, tab_companies).build()

        tab_warehouses = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_warehouses, text="🏬 المخازن")
        WarehousesSettingsTab(self.app, tab_warehouses).build()

        tab_banks = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_banks, text="🏦 البنوك")
        BanksSettingsTab(self.app, tab_banks).build()

        tab_depts = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_depts, text="🏢 الإدارات")
        DepartmentsTab(self.app, tab_depts).build()

        tab_sections = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_sections, text="📂 الأقسام")
        SectionsTab(self.app, tab_sections).build()

        tab_coa = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_coa, text="📒 دليل الحسابات")
        ChartOfAccountsTab(self.app, tab_coa).build()

        tab_curr = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_curr, text="💶 أسعار الصرف")
        CurrencyRatesTab(self.app, tab_curr).build()

        tab_uoms = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_uoms, text="⚖️ الوحدات")
        UomsTab(self.app, tab_uoms).build()

        tab_taxes = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_taxes, text="💰 الضرائب")
        TaxesTab(self.app, tab_taxes).build()

        # --- [AUTO-INJECTED] Letterheads Tab ---
        try:
            from modules.company_letterheads import CompanyLetterheadsModule
            tab_letterheads = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(tab_letterheads, text="🎨 الترويسات")
            CompanyLetterheadsModule(self.app).show(parent=tab_letterheads)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"Error loading letterheads tab: {e}")
        # ---------------------------------------

        tab_wc = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_wc, text="🏭 خطوط الإنتاج")
        WorkcentersTab(self.app, tab_wc).build()

        try:
            tab_mapping = tk.Frame(self.notebook, bg=c["bg"]); self.notebook.add(tab_mapping, text="🔗 ربط الحسابات")
            AccountMappingTab(self.app, tab_mapping).build()
        except NameError:
            pass # In case class didn't append properly

        # تاب أرصدة أول المدة (جديد)
        try:
            from modules.opening_balances import OpeningBalancesModule
            tab_opening = tk.Frame(self.notebook, bg=c["bg"])
            self.notebook.add(tab_opening, text="📊 أرصدة أول المدة")
            OpeningBalancesModule(self.app).show(parent=tab_opening)
        except Exception as e:
            tk.Label(
                tab_wc, text=f"⚠️ أرصدة أول المدة غير متوفرة: {e}",
                bg=c["bg"], fg="red"
            ).pack()


# ============================================================
# 1. Warehouses (Auto Code: WH-)
# ============================================================
class WarehousesSettingsTab:
    """شاشة إدارة المخازن"""
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة المخازن"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)

        cols = ("م", "الكود", "الاسم", "النوع", "نشط")
        self.tree = make_tree(self.parent, cols, [50, 100, 200, 100, 60], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة المخازن"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, code, name, warehouse_type, is_active FROM warehouses WHERE company_id=? AND is_deleted=0", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"], row["warehouse_type"], "✓" if row["is_active"] else "✗"))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة مخزن جديد"""
        WarehouseDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل مخزن موجود"""
        iid = self._sel()
        if iid: WarehouseDialog(self.app, self.company_id, self._refresh, iid)

    def _delete(self):
        """حذف مخزن (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف المخزن؟", parent=self.app): return
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE warehouses SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        self._refresh()

class WarehouseDialog(tk.Toplevel):
    """نافذة إضافة/تعديل مخزن"""
    def __init__(self, app, company_id, on_save, wid=None):
        super().__init__(app); self.app=app; self.company_id=company_id; self.on_save=on_save; self.wid=wid
        c=get_colors(); setup_dynamic_window(self, "مخزن", 500, 450); self.configure(bg=c["bg"]); self.grab_set()
        f=tk.Frame(self,bg=c["bg"]); f.pack(fill="both",expand=True,padx=20,pady=20)
        tk.Label(f,text="الكود:",bg=c["bg"]).grid(row=0,column=0,sticky="e",pady=5)
        self.code=tk.StringVar()
        tk.Entry(f,textvariable=self.code, state="readonly").grid(row=0,column=1,pady=5)

        if not wid:
            self.code.set(generate_code_safe("warehouses", "WH-", self.company_id, 3))

        tk.Label(f,text="الاسم:",bg=c["bg"]).grid(row=1,column=0,sticky="e",pady=5)
        self.name=tk.StringVar(); tk.Entry(f,textvariable=self.name).grid(row=1,column=1,pady=5)
        tk.Label(f,text="النوع:",bg=c["bg"]).grid(row=2,column=0,sticky="e",pady=5)
        self.type=tk.StringVar(value="main"); ttk.Combobox(f,textvariable=self.type,values=["main","production_floor","returns"]).grid(row=2,column=1,pady=5)
        make_button(f,"حفظ",self._save,"success").grid(row=3,column=0,columnspan=2,pady=15)
        if wid: self._load()

    def _load(self):
        """تحميل بيانات المخزن"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM warehouses WHERE id=?",(self.wid,))
            r = cur.fetchone()
        if r: self.code.set(r["code"]); self.name.set(r["name"]); self.type.set(r["warehouse_type"])

    def _save(self):
        """حفظ بيانات المخزن"""
        if not validate_required(self.name.get(), "الاسم"): return
        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.wid:
                    cur.execute("SELECT id FROM warehouses WHERE code=? AND id!=?", (self.code.get(), self.wid))
                else:
                    cur.execute("SELECT id FROM warehouses WHERE code=?", (self.code.get(),))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                if self.wid:
                    cur.execute("UPDATE warehouses SET code=?,name=?,warehouse_type=? WHERE id=?",(self.code.get(),self.name.get(),self.type.get(),self.wid))
                else:
                    cur.execute("INSERT INTO warehouses (company_id,code,name,warehouse_type) VALUES (?,?,?,?)",(self.company_id,self.code.get(),self.name.get(),self.type.get()))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ المخزن بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# ============================================================
# 2. Banks (Auto Code: BNK-)
# ============================================================
class BanksSettingsTab:
    """شاشة إدارة البنوك"""
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة البنوك"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)

        cols = ("م", "الكود", "الاسم", "النوع", "الرصيد")
        self.tree = make_tree(self.parent, cols, [50, 100, 200, 100, 100], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة البنوك"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, code, name, bank_type, current_balance FROM banks WHERE company_id=? AND is_deleted=0", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"], row["bank_type"], f"{row['current_balance']:,.2f}"))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة بنك جديد"""
        BankDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل بنك موجود"""
        iid = self._sel()
        if iid: BankDialog(self.app, self.company_id, self._refresh, iid)

    def _delete(self):
        """حذف بنك (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف البنك؟", parent=self.app): return
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE banks SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        self._refresh()

class BankDialog(tk.Toplevel):
    """نافذة إضافة/تعديل بنك"""
    def __init__(self, app, company_id, on_save, bid=None):
        super().__init__(app); self.app=app; self.company_id=company_id; self.on_save=on_save; self.bid=bid
        c=get_colors(); setup_dynamic_window(self, "بنك", 500, 450); self.configure(bg=c["bg"]); self.grab_set()
        f=tk.Frame(self,bg=c["bg"]); f.pack(fill="both",expand=True,padx=20,pady=20)
        tk.Label(f,text="الكود:",bg=c["bg"]).grid(row=0,column=0,sticky="e",pady=5)
        self.code=tk.StringVar()
        tk.Entry(f,textvariable=self.code, state="readonly").grid(row=0,column=1,pady=5)

        if not bid:
            self.code.set(generate_code_safe("banks", "BNK-", self.company_id, 3))

        tk.Label(f,text="الاسم:",bg=c["bg"]).grid(row=1,column=0,sticky="e",pady=5)
        self.name=tk.StringVar(); tk.Entry(f,textvariable=self.name).grid(row=1,column=1,pady=5)
        tk.Label(f,text="النوع:",bg=c["bg"]).grid(row=2,column=0,sticky="e",pady=5)
        self.type=tk.StringVar(value="bank"); ttk.Combobox(f,textvariable=self.type,values=["bank","cash"], state="readonly").grid(row=2,column=1,pady=5)
        
        tk.Label(f,text="الفرع:",bg=c["bg"]).grid(row=3,column=0,sticky="e",pady=5)
        self.branch=tk.StringVar(); tk.Entry(f,textvariable=self.branch).grid(row=3,column=1,pady=5)
        
        tk.Label(f,text="IBAN:",bg=c["bg"]).grid(row=4,column=0,sticky="e",pady=5)
        self.iban=tk.StringVar(); tk.Entry(f,textvariable=self.iban).grid(row=4,column=1,pady=5)
        
        tk.Label(f,text="SWIFT:",bg=c["bg"]).grid(row=5,column=0,sticky="e",pady=5)
        self.swift=tk.StringVar(); tk.Entry(f,textvariable=self.swift).grid(row=5,column=1,pady=5)
        
        tk.Label(f,text="العملة:",bg=c["bg"]).grid(row=6,column=0,sticky="e",pady=5)
        self.currency=tk.StringVar(value="EGP"); ttk.Combobox(f,textvariable=self.currency,values=["EGP","USD","EUR"], state="readonly").grid(row=6,column=1,pady=5)
        
        tk.Label(f,text="الحساب المحاسبي:",bg=c["bg"]).grid(row=7,column=0,sticky="e",pady=5)
        self.account_id=tk.StringVar()
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, code, name FROM chart_of_accounts WHERE company_id=? AND account_type='asset' AND is_group=0", (self.company_id,))
            self._accounts = {f"{r['code']} - {r['name']}": r['id'] for r in cur.fetchall()}
        self.acc_combo = ttk.Combobox(f, textvariable=self.account_id, values=list(self._accounts.keys()), state="readonly")
        self.acc_combo.grid(row=7,column=1,pady=5)

        make_button(f,"حفظ",self._save,"success").grid(row=8,column=0,columnspan=2,pady=15)
        if bid: self._load()

    def _load(self):
        """تحميل بيانات البنك"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM banks WHERE id=?",(self.bid,))
            r = cur.fetchone()
        if r: 
            self.code.set(r["code"]); self.name.set(r["name"]); self.type.set(r["bank_type"])
            self.branch.set(r["branch_name"] or ""); self.iban.set(r["iban"] or "")
            self.swift.set(r["swift"] or ""); self.currency.set(r["currency"] or "EGP")
            for k, v in self._accounts.items():
                if v == r["account_id"]: self.account_id.set(k); break

    def _save(self):
        """حفظ بيانات البنك"""
        if not validate_required(self.name.get(), "الاسم"): return
        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.bid:
                    cur.execute("SELECT id FROM banks WHERE code=? AND id!=?", (self.code.get(), self.bid))
                else:
                    cur.execute("SELECT id FROM banks WHERE code=?", (self.code.get(),))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                acc_id = self._accounts.get(self.account_id.get())
                if self.bid:
                    cur.execute("UPDATE banks SET code=?,name=?,bank_type=?,branch_name=?,iban=?,swift=?,currency=?,account_id=? WHERE id=?",
                                (self.code.get(),self.name.get(),self.type.get(),self.branch.get(),self.iban.get(),self.swift.get(),self.currency.get(),acc_id,self.bid))
                else:
                    cur.execute("INSERT INTO banks (company_id,code,name,bank_type,branch_name,iban,swift,currency,account_id) VALUES (?,?,?,?,?,?,?,?,?)",
                                (self.company_id,self.code.get(),self.name.get(),self.type.get(),self.branch.get(),self.iban.get(),self.swift.get(),self.currency.get(),acc_id))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ البنك بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# ============================================================
# 3. Departments (Auto Code: DEPT-)
# ============================================================
class DepartmentsTab:
    """شاشة إدارة الإدارات"""
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة الإدارات"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)

        cols = ("م", "الكود", "الاسم")
        self.tree = make_tree(self.parent, cols, [50, 100, 200], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة الإدارات"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, code, name FROM departments WHERE company_id=? AND is_deleted=0", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"]))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة إدارة جديدة"""
        DepartmentDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل إدارة موجودة"""
        iid = self._sel()
        if iid: DepartmentDialog(self.app, self.company_id, self._refresh, iid)

    def _delete(self):
        """حذف إدارة (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف الإدارة؟", parent=self.app): return
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE departments SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        self._refresh()

class DepartmentDialog(tk.Toplevel):
    """نافذة إضافة/تعديل إدارة"""
    def __init__(self, app, company_id, on_save, did=None):
        super().__init__(app); self.app=app; self.company_id=company_id; self.on_save=on_save; self.did=did
        c=get_colors(); setup_dynamic_window(self, "إدارة", 500, 450); self.configure(bg=c["bg"]); self.grab_set()
        f=tk.Frame(self,bg=c["bg"]); f.pack(fill="both",expand=True,padx=20,pady=20)
        tk.Label(f,text="الكود:",bg=c["bg"]).grid(row=0,column=0,sticky="e",pady=5)
        self.code=tk.StringVar()
        tk.Entry(f,textvariable=self.code, state="readonly").grid(row=0,column=1,pady=5)

        if not did:
            self.code.set(generate_code_safe("departments", "DEPT-", self.company_id, 3))

        tk.Label(f,text="الاسم:",bg=c["bg"]).grid(row=1,column=0,sticky="e",pady=5)
        self.name=tk.StringVar(); tk.Entry(f,textvariable=self.name).grid(row=1,column=1,pady=5)
        make_button(f,"حفظ",self._save,"success").grid(row=2,column=0,columnspan=2,pady=15)
        if did: self._load()

    def _load(self):
        """تحميل بيانات الإدارة"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM departments WHERE id=?",(self.did,))
            r = cur.fetchone()
        if r: self.code.set(r["code"]); self.name.set(r["name"])

    def _save(self):
        """حفظ بيانات الإدارة"""
        if not validate_required(self.name.get(), "الاسم"): return
        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.did:
                    cur.execute("SELECT id FROM departments WHERE code=? AND id!=?", (self.code.get(), self.did))
                else:
                    cur.execute("SELECT id FROM departments WHERE code=?", (self.code.get(),))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                if self.did:
                    cur.execute("UPDATE departments SET code=?,name=? WHERE id=?",(self.code.get(),self.name.get(),self.did))
                else:
                    cur.execute("INSERT INTO departments (company_id,code,name) VALUES (?,?,?)",(self.company_id,self.code.get(),self.name.get()))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ الإدارة بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# ============================================================
# 4. Sections (Auto Code: SECT-)
# ============================================================
class SectionsTab:
    """شاشة إدارة الأقسام"""
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة الأقسام"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)

        cols = ("م", "الكود", "الاسم", "الإدارة")
        self.tree = make_tree(self.parent, cols, [50, 100, 200, 150], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة الأقسام"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT s.id, s.code, s.name, d.name as dept FROM sections s LEFT JOIN departments d ON s.department_id = d.id WHERE s.company_id=? AND s.is_deleted=0", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"], row["dept"]))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة قسم جديد"""
        SectionDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل قسم موجود"""
        iid = self._sel()
        if iid: SectionDialog(self.app, self.company_id, self._refresh, iid)

    def _delete(self):
        """حذف قسم (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف القسم؟", parent=self.app): return
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE sections SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        self._refresh()

class SectionDialog(tk.Toplevel):
    """نافذة إضافة/تعديل قسم"""
    def __init__(self, app, company_id, on_save, sid=None):
        super().__init__(app); self.app=app; self.company_id=company_id; self.on_save=on_save; self.sid=sid
        c=get_colors(); setup_dynamic_window(self, "قسم", 500, 450); self.configure(bg=c["bg"]); self.grab_set()
        f=tk.Frame(self,bg=c["bg"]); f.pack(fill="both",expand=True,padx=20,pady=20)
        tk.Label(f,text="الكود:",bg=c["bg"]).grid(row=0,column=0,sticky="e",pady=5)
        self.code=tk.StringVar()
        tk.Entry(f,textvariable=self.code, state="readonly").grid(row=0,column=1,pady=5)

        if not sid:
            self.code.set(generate_code_safe("sections", "SECT-", self.company_id, 3))

        tk.Label(f,text="الاسم:",bg=c["bg"]).grid(row=1,column=0,sticky="e",pady=5)
        self.name=tk.StringVar(); tk.Entry(f,textvariable=self.name).grid(row=1,column=1,pady=5)
        tk.Label(f,text="الإدارة:",bg=c["bg"]).grid(row=2,column=0,sticky="e",pady=5)
        self.dept=tk.StringVar();
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id,name FROM departments WHERE company_id=? AND is_deleted=0",(self.company_id,))
            self._depts={r["name"]:r["id"] for r in cur.fetchall()}
        ttk.Combobox(f,textvariable=self.dept,values=list(self._depts.keys())).grid(row=2,column=1,pady=5)
        make_button(f,"حفظ",self._save,"success").grid(row=3,column=0,columnspan=2,pady=15)
        if sid: self._load()

    def _load(self):
        """تحميل بيانات القسم"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT s.*, d.name as dname FROM sections s LEFT JOIN departments d ON s.department_id=d.id WHERE s.id=?",(self.sid,))
            r = cur.fetchone()
        if r: self.code.set(r["code"]); self.name.set(r["name"]); self.dept.set(r["dname"] or "")

    def _save(self):
        """حفظ بيانات القسم"""
        if not validate_required(self.name.get(), "الاسم"): return
        did=self._depts.get(self.dept.get())
        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.sid:
                    cur.execute("SELECT id FROM sections WHERE code=? AND id!=?", (self.code.get(), self.sid))
                else:
                    cur.execute("SELECT id FROM sections WHERE code=?", (self.code.get(),))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                if self.sid:
                    cur.execute("UPDATE sections SET code=?,name=?,department_id=? WHERE id=?",(self.code.get(),self.name.get(),did,self.sid))
                else:
                    cur.execute("INSERT INTO sections (company_id,code,name,department_id) VALUES (?,?,?,?)",(self.company_id,self.code.get(),self.name.get(),did))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ القسم بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# ============================================================
# 5. Chart of Accounts (Auto Code: ACC-)
# ============================================================
class ChartOfAccountsTab:
    """شاشة إدارة دليل الحسابات"""
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة دليل الحسابات"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)

        cols = ("م", "الكود", "الاسم", "النوع")
        self.tree = make_tree(self.parent, cols, [50, 100, 250, 100], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة الحسابات"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, code, name, account_type FROM chart_of_accounts WHERE company_id=? AND is_deleted=0 ORDER BY code", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"], row["account_type"]))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة حساب جديد"""
        AccountDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل حساب موجود"""
        iid = self._sel()
        if iid: AccountDialog(self.app, self.company_id, self._refresh, iid)

    def _delete(self):
        """حذف حساب (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف الحساب؟", parent=self.app): return
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE chart_of_accounts SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        self._refresh()

class AccountDialog(tk.Toplevel):
    """نافذة إضافة/تعديل حساب"""
    def __init__(self, app, company_id, on_save, aid=None):
        super().__init__(app); self.app=app; self.company_id=company_id; self.on_save=on_save; self.aid=aid
        c=get_colors(); setup_dynamic_window(self, "حساب", 500, 450); self.configure(bg=c["bg"]); self.grab_set()
        f=tk.Frame(self,bg=c["bg"]); f.pack(fill="both",expand=True,padx=20,pady=20)
        tk.Label(f,text="الكود:",bg=c["bg"]).grid(row=0,column=0,sticky="e",pady=5)
        self.code=tk.StringVar()
        tk.Entry(f,textvariable=self.code, state="readonly").grid(row=0,column=1,pady=5)

        if not aid:
            self.code.set(generate_code_safe("chart_of_accounts", "ACC-", self.company_id, 3))

        tk.Label(f,text="الاسم:",bg=c["bg"]).grid(row=1,column=0,sticky="e",pady=5)
        self.name=tk.StringVar(); tk.Entry(f,textvariable=self.name).grid(row=1,column=1,pady=5)
        tk.Label(f,text="النوع:",bg=c["bg"]).grid(row=2,column=0,sticky="e",pady=5)
        self.type=tk.StringVar(value="asset"); ttk.Combobox(f,textvariable=self.type,values=["asset","liability","equity","revenue","expense"]).grid(row=2,column=1,pady=5)
        make_button(f,"حفظ",self._save,"success").grid(row=3,column=0,columnspan=2,pady=15)
        if aid: self._load()

    def _load(self):
        """تحميل بيانات الحساب"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM chart_of_accounts WHERE id=?",(self.aid,))
            r = cur.fetchone()
        if r: self.code.set(r["code"]); self.name.set(r["name"]); self.type.set(r["account_type"])

    def _save(self):
        """حفظ بيانات الحساب"""
        if not validate_required(self.name.get(), "الاسم"): return
        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.aid:
                    cur.execute("SELECT id FROM chart_of_accounts WHERE code=? AND id!=?", (self.code.get(), self.aid))
                else:
                    cur.execute("SELECT id FROM chart_of_accounts WHERE code=?", (self.code.get(),))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                if self.aid:
                    cur.execute("UPDATE chart_of_accounts SET code=?,name=?,account_type=? WHERE id=?",(self.code.get(),self.name.get(),self.type.get(),self.aid))
                else:
                    cur.execute("INSERT INTO chart_of_accounts (company_id,code,name,account_type) VALUES (?,?,?,?)",(self.company_id,self.code.get(),self.name.get(),self.type.get()))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ الحساب بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# ============================================================
# 6. UOMs (Auto Code: UOM-)
# ============================================================
class UomsTab:
    """شاشة إدارة الوحدات"""
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة الوحدات"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)

        cols = ("م", "الكود", "الاسم", "المعامل")
        self.tree = make_tree(self.parent, cols, [50, 100, 200, 100], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة الوحدات"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, code, name, factor FROM uoms WHERE company_id=? AND is_deleted=0", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["name"], row["factor"]))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة وحدة جديدة"""
        UomDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل وحدة موجودة"""
        iid = self._sel()
        if iid: UomDialog(self.app, self.company_id, self._refresh, iid)

    def _delete(self):
        """حذف وحدة (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف الوحدة؟", parent=self.app): return
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE uoms SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        self._refresh()

class UomDialog(tk.Toplevel):
    """نافذة إضافة/تعديل وحدة"""
    def __init__(self, app, company_id, on_save, uid=None):
        super().__init__(app); self.app=app; self.company_id=company_id; self.on_save=on_save; self.uid=uid
        c=get_colors(); setup_dynamic_window(self, "وحدة", 500, 450); self.configure(bg=c["bg"]); self.grab_set()
        f=tk.Frame(self,bg=c["bg"]); f.pack(fill="both",expand=True,padx=20,pady=20)
        tk.Label(f,text="الكود:",bg=c["bg"]).grid(row=0,column=0,sticky="e",pady=5)
        self.code=tk.StringVar()
        tk.Entry(f,textvariable=self.code, state="readonly").grid(row=0,column=1,pady=5)

        if not uid:
            self.code.set(generate_code_safe("uoms", "UOM-", self.company_id, 3))

        tk.Label(f,text="الاسم:",bg=c["bg"]).grid(row=1,column=0,sticky="e",pady=5)
        self.name=tk.StringVar(); tk.Entry(f,textvariable=self.name).grid(row=1,column=1,pady=5)
        tk.Label(f,text="المعامل:",bg=c["bg"]).grid(row=2,column=0,sticky="e",pady=5)
        self.factor=tk.StringVar(value="1"); tk.Entry(f,textvariable=self.factor).grid(row=2,column=1,pady=5)
        make_button(f,"حفظ",self._save,"success").grid(row=3,column=0,columnspan=2,pady=15)
        if uid: self._load()

    def _load(self):
        """تحميل بيانات الوحدة"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM uoms WHERE id=?",(self.uid,))
            r = cur.fetchone()
        if r: self.code.set(r["code"]); self.name.set(r["name"]); self.factor.set(str(r["factor"]))

    def _save(self):
        """حفظ بيانات الوحدة"""
        if not validate_required(self.name.get(), "الاسم"): return
        if not validate_positive_number(self.factor.get(), "المعامل"): return
        f=float(self.factor.get() or 1)
        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.uid:
                    cur.execute("SELECT id FROM uoms WHERE code=? AND id!=?", (self.code.get(), self.uid))
                else:
                    cur.execute("SELECT id FROM uoms WHERE code=?", (self.code.get(),))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                                # جلب أو إنشاء فئة الوحدات الافتراضية (uom_categories)
                cur.execute("SELECT id FROM uom_categories WHERE company_id=? AND is_deleted=0 ORDER BY id LIMIT 1", (self.company_id,))
                cat_row = cur.fetchone()
                
                if cat_row:
                    category_id = cat_row["id"]
                else:
                    # إنشاء فئة افتراضية "عام" إذا لم توجد
                    cur.execute("""
                        INSERT INTO uom_categories (company_id, code, name, is_active) 
                        VALUES (?, 'UOMCAT-GEN', 'عام', 1)
                    """, (self.company_id,))
                    category_id = cur.lastrowid
                    print(f"[✓] تم إنشاء فئة وحدات افتراضية 'عام' (ID: {category_id})")
                
                if self.uid:
                    cur.execute("""
                        UPDATE uoms SET code=?, name=?, factor=?, category_id=? 
                        WHERE id=?
                    """, (self.code.get(), self.name.get(), f, category_id, self.uid))
                else:
                    cur.execute("""
                        INSERT INTO uoms (company_id, code, name, factor, category_id) 
                        VALUES (?, ?, ?, ?, ?)
                    """, (self.company_id, self.code.get(), self.name.get(), f, category_id))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ الوحدة بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# ============================================================
# 7. TAXES (Auto Code: TAX-)
# ============================================================
TAX_TYPE_LABELS = {"vat": "VAT", "table": "ضريبة جدول", "withholding": "خصم وإضافة"}

class TaxesTab:
    """شاشة إدارة الضرائب"""
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة الضرائب"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)

        cols = ("م", "الكود", "الاسم", "النوع", "النسبة", "نشط")
        self.tree = make_tree(self.parent, cols, [50, 100, 200, 100, 80, 60], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة الضرائب"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM taxes WHERE company_id=? AND is_deleted=0 ORDER BY id", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(
                    row["id"], row["code"], row["name"], TAX_TYPE_LABELS.get(row["tax_type"], row["tax_type"]),
                    f"{row['rate']}%", "✓" if row["is_active"] else "✗"
                ))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة ضريبة جديدة"""
        TaxDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل ضريبة موجودة"""
        iid = self._sel()
        if iid: TaxDialog(self.app, self.company_id, self._refresh, iid)

    def _delete(self):
        """حذف ضريبة (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if not messagebox.askyesno("تأكيد", "حذف الضريبة؟", parent=self.app): return
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE taxes SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        self._refresh()

class TaxDialog(tk.Toplevel):
    """نافذة إضافة/تعديل ضريبة"""
    def __init__(self, app, company_id, on_save, tax_id=None):
        super().__init__(app)
        self.app, self.company_id, self.on_save, self.tax_id = app, company_id, on_save, tax_id
        c = get_colors()
        setup_dynamic_window(self, "تعديل ضريبة" if tax_id else "ضريبة جديدة", 500, 450)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        tk.Label(f, text="الكود:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25, state="readonly").grid(row=0, column=1, sticky="w", padx=5, pady=5)

        if not tax_id:
            self.code_var.set(generate_code_safe("taxes", "TAX-", self.company_id, 3))

        tk.Label(f, text="الاسم *:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_var, width=25).grid(row=1, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="النوع:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=5)
        self.type_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.type_var, values=list(TAX_TYPE_LABELS.values()), state="readonly", width=22).grid(row=2, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="النسبة (%):", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=5)
        self.rate_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.rate_var, width=25).grid(row=3, column=1, sticky="w", padx=5, pady=5)

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=4, column=1, sticky="w", padx=5, pady=10)

        bf = tk.Frame(self, bg=c["bg"]); bf.pack(side="bottom", pady=15)
        make_button(bf, "💾 حفظ", self._save, "success").pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger").pack(side="right", padx=10)

        if tax_id: self._load()

    def _load(self):
        """تحميل بيانات الضريبة"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM taxes WHERE id=?", (self.tax_id,))
            t = cur.fetchone()
        if t:
            self.code_var.set(t["code"]); self.name_var.set(t["name"])
            self.type_var.set(TAX_TYPE_LABELS.get(t["tax_type"], ""))
            self.rate_var.set(str(t["rate"])); self.active_var.set(t["is_active"])

    def _save(self):
        """حفظ بيانات الضريبة"""
        code = self.code_var.get().strip(); name = self.name_var.get().strip()
        if not code or not name: return messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
        type_key = next((k for k, v in TAX_TYPE_LABELS.items() if v == self.type_var.get()), "vat")
        try: rate = float(self.rate_var.get())
        except: rate = 0.0

        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.tax_id:
                    cur.execute("SELECT id FROM taxes WHERE code=? AND id!=?", (code, self.tax_id))
                else:
                    cur.execute("SELECT id FROM taxes WHERE code=?", (code,))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                if self.tax_id:
                    cur.execute("UPDATE taxes SET code=?, name=?, tax_type=?, rate=?, is_active=? WHERE id=?",
                        (code, name, type_key, rate, self.active_var.get(), self.tax_id))
                else:
                    cur.execute("INSERT INTO taxes (company_id, code, name, tax_type, rate, is_active) VALUES (?,?,?,?,?,?)",
                        (self.company_id, code, name, type_key, rate, self.active_var.get()))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ الضريبة بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# ============================================================
# 8. Workcenters (Auto Code: WC-)
# ============================================================
class WorkcentersTab:
    """شاشة إدارة خطوط الإنتاج"""
    def __init__(self, app, parent):
        self.app = app
        self.parent = parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        """بناء واجهة شاشة خطوط الإنتاج"""
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "➕ إضافة خط", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)

        cols = ("م", "الكود", "الاسم", "تكلفة الساعة", "الطاقة الإنتاجية/ساعة", "نشط")
        self.tree = make_tree(self.parent, cols, [50, 100, 200, 120, 150, 60], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        """تحديث قائمة خطوط الإنتاج"""
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM workcenters WHERE company_id=? AND is_deleted=0 ORDER BY code", (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(
                    row["id"], row["code"], row["name"],
                    f"{row['cost_per_hour'] or 0:,.2f}",
                    f"{row['capacity_per_hour'] or 0:,.2f}",
                    "✓" if row["is_active"] else "✗"
                ))

    def _sel(self):
        """الحصول على العنصر المحدد"""
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        """إضافة خط إنتاج جديد"""
        WorkcenterDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        """تعديل خط إنتاج موجود"""
        iid = self._sel()
        if iid: WorkcenterDialog(self.app, self.company_id, self._refresh, wc_id=iid)

    def _delete(self):
        """حذف خط إنتاج (حذف ناعم)"""
        iid = self._sel()
        if not iid: return
        if messagebox.askyesno("تأكيد", "حذف خط الإنتاج؟", parent=self.app):
            with db_connection() as conn:
                cur = conn.cursor()
                cur.execute("UPDATE workcenters SET is_deleted=1 WHERE id=?", (iid,))
                conn.commit()
            self._refresh()

class WorkcenterDialog(tk.Toplevel):
    """نافذة إضافة/تعديل خط إنتاج"""
    def __init__(self, app, company_id, on_save, wc_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.wc_id = wc_id
        c = get_colors()
        setup_dynamic_window(self, "تعديل خط إنتاج" if wc_id else "خط إنتاج جديد", 500, 450)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=20)
        tk.Label(f, text="الكود:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25, state="readonly").grid(row=0, column=1, sticky="w", padx=5, pady=5)

        if not wc_id:
            self.code_var.set(generate_code_safe("workcenters", "WC-", self.company_id, 3))

        tk.Label(f, text="الاسم *:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_var, width=25).grid(row=1, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="تكلفة الساعة:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=5, pady=5)
        self.cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.cost_var, width=25).grid(row=2, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="الطاقة الإنتاجية/ساعة:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=5)
        self.cap_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.cap_var, width=25).grid(row=3, column=1, sticky="w", padx=5, pady=5)

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=4, column=1, sticky="w", padx=5, pady=10)

        bf = tk.Frame(self, bg=c["bg"]); bf.pack(side="bottom", pady=15)
        make_button(bf, "💾 حفظ", self._save, "success").pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger").pack(side="right", padx=10)

        if wc_id: self._load()

    def _load(self):
        """تحميل بيانات خط الإنتاج"""
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM workcenters WHERE id=?", (self.wc_id,))
            w = cur.fetchone()
        if w:
            self.code_var.set(w["code"]); self.name_var.set(w["name"])
            self.cost_var.set(str(w["cost_per_hour"])); self.cap_var.set(str(w["capacity_per_hour"]))
            self.active_var.set(w["is_active"])

    def _save(self):
        """حفظ بيانات خط الإنتاج"""
        code = self.code_var.get().strip(); name = self.name_var.get().strip()
        if not code or not name: return messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
        if not validate_positive_number(self.cost_var.get(), "تكلفة الساعة"): return
        if not validate_positive_number(self.cap_var.get(), "الطاقة الإنتاجية"): return
        try: cost = float(self.cost_var.get()); cap = float(self.cap_var.get())
        except: cost = 0.0; cap = 1.0

        with db_connection() as conn:
            cur = conn.cursor()
            try:
                # التحقق من تكرار الكود
                if self.wc_id:
                    cur.execute("SELECT id FROM workcenters WHERE code=? AND id!=?", (code, self.wc_id))
                else:
                    cur.execute("SELECT id FROM workcenters WHERE code=?", (code,))

                if cur.fetchone():
                    messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)
                    return

                if self.wc_id:
                    cur.execute("UPDATE workcenters SET code=?, name=?, cost_per_hour=?, capacity_per_hour=?, is_active=? WHERE id=?", (code, name, cost, cap, self.active_var.get(), self.wc_id))
                else:
                    cur.execute("INSERT INTO workcenters (company_id, code, name, cost_per_hour, capacity_per_hour, is_active) VALUES (?,?,?,?,?,?)", (self.company_id, code, name, cost, cap, self.active_var.get()))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ خط الإنتاج بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)


# [LOCALIZE_v2]


class CurrencyRatesTab:
    def __init__(self, app, parent):
        self.app = app
        self.parent = parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "➕ إضافة سعر", self._add, "success").pack(side="right", padx=4)

        cols = ("ID", "العملة", "التاريخ", "السعر (1 جنيه = ؟)")
        self.tree = make_tree(self.parent, cols, [50, 100, 120, 150], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT cr.id, c.code, cr.rate_date, cr.rate 
                FROM currencies_rate cr
                JOIN currencies c ON cr.currency_id = c.id
                WHERE cr.company_id=?
                ORDER BY cr.rate_date DESC
            """, (self.company_id,))
            for row in cur.fetchall():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["code"], row["rate_date"], row["rate"]))

    def _add(self):
        dlg = tk.Toplevel(self.parent)
        dlg.title("إضافة سعر صرف")
        dlg.geometry("400x300")
        dlg.configure(bg=get_colors()["bg"])
        dlg.grab_set()
        
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, code FROM currencies WHERE is_active=1 AND code != 'EGP'")
            curr_map = {r["code"]: r["id"] for r in cur.fetchall()}
            
        tk.Label(dlg, text="العملة:", bg=get_colors()["bg"]).pack(pady=5)
        curr_var = tk.StringVar()
        ttk.Combobox(dlg, textvariable=curr_var, values=list(curr_map.keys()), state="readonly").pack(pady=5)
        
        tk.Label(dlg, text="التاريخ:", bg=get_colors()["bg"]).pack(pady=5)
        date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(dlg, textvariable=date_var).pack(pady=5)
        
        tk.Label(dlg, text="السعر (1 جنيه = ؟):", bg=get_colors()["bg"]).pack(pady=5)
        rate_var = tk.StringVar(value="1.0")
        tk.Entry(dlg, textvariable=rate_var).pack(pady=5)
        
        def _save():
            code = curr_var.get()
            if not code or code not in curr_map: return
            try: rate = float(rate_var.get())
            except: return
            with db_connection() as conn:
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO currencies_rate (currency_id, company_id, rate_date, rate)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(currency_id, company_id, rate_date) DO UPDATE SET rate=excluded.rate
                """, (curr_map[code], self.company_id, date_var.get(), rate))
                conn.commit()
            dlg.destroy()
            self._refresh()
            
        make_button(dlg, "💾 حفظ", _save, "success").pack(pady=15)



# ============================================================
# 9. ACCOUNT MAPPING (Odoo 17 Style)
# ============================================================
class AccountMappingTab:
    def __init__(self, app, parent):
        self.app = app
        self.parent = parent
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None

    def build(self):
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=8)
        
        tk.Label(tb, text="💡 هذه الشاشة تتحكم في الحسابات الافتراضية التي يستخدمها النظام في القيود التلقائية.", bg=c["bg"], fg=c["text_muted"]).pack(side="right", padx=5)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "✏️ تعديل الحساب", self._edit, "warning").pack(side="right", padx=4)

        cols = ("مفتاح الربط", "الوصف", "كود الحساب", "اسم الحساب")
        self.tree = make_tree(self.parent, cols, [200, 250, 100, 200], 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit())
        
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
            
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT am.id, am.mapping_key, am.description, 
                   coa.code AS account_code, coa.name AS account_name
            FROM account_mapping am
            LEFT JOIN chart_of_accounts coa ON am.account_id = coa.id
            WHERE am.company_id = ?
            ORDER BY am.mapping_key
        """, (self.company_id,))
        
        descriptions = {
            "inventory_account": "حساب المخزون (أصول)",
            "cogs_account": "حساب تكلفة المبيعات (مصروف)",
            "sales_revenue_account": "حساب إيرادات المبيعات",
            "ar_account": "حساب العملاء (الذمم المدينة)",
            "ap_account": "حساب الموردين (الذمم الدائنة)",
            "cash_account": "حساب الصندوق",
            "bank_account": "حساب البنك",
            "grni_account": "الاستلام المؤقت (GRNI)",
            "wip_account": "إنتاج تحت التشغيل (WIP)",
            "vat_input_account": "ضريبة المدخلات",
            "vat_output_account": "ضريبة المخرجات",
            "withholding_account": "ضريبة الاستقطاع",
            "exchange_difference_account": "فروق العملة",
            "salaries_account": "حساب الرواتب",
            "salary_payable_account": "الرواتب المستحقة"
        }

        for row in cur.fetchall():
            desc = row["description"] or descriptions.get(row["mapping_key"], "-")
            self.tree.insert("", "end", iid=row["id"], values=(
                row["mapping_key"],
                desc,
                row["account_code"] or "⚠️ غير مربوط",
                row["account_name"] or "-"
            ))
        conn.close()

    def _edit(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showinfo("تنبيه", "اختر سطراً أولاً", parent=self.app)
            
        mapping_id = int(sel[0])
        mapping_key = self.tree.item(sel[0], "values")[0]
        
        dlg = tk.Toplevel(self.app)
        dlg.title(f"تعديل ربط: {mapping_key}")
        dlg.geometry("500x300")
        dlg.transient(self.app)
        dlg.grab_set()
        c = get_colors()
        dlg.configure(bg=c["bg"])
        
        tk.Label(dlg, text="اختر الحساب المحاسبي:", bg=c["bg"], font=("Arial", 11, "bold")).pack(pady=15)
        
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id, code, name FROM chart_of_accounts WHERE company_id=? AND is_group=0 AND is_deleted=0 ORDER BY code", (self.company_id,))
        acc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        
        cur.execute("SELECT account_id FROM account_mapping WHERE id=?", (mapping_id,))
        curr_acc = cur.fetchone()["account_id"]
        conn.close()
        
        acc_var = tk.StringVar()
        cb = ttk.Combobox(dlg, textvariable=acc_var, values=list(acc_map.keys()), width=50, state="readonly")
        cb.pack(pady=10)
        
        for k, v in acc_map.items():
            if v == curr_acc:
                acc_var.set(k)
                break
                
        def _save():
            new_acc_id = acc_map.get(acc_var.get())
            if not new_acc_id:
                return messagebox.showwarning("تنبيه", "اختر حساباً صحيحاً", parent=dlg)
                
            conn = get_conn()
            cur = conn.cursor()
            try:
                cur.execute("UPDATE account_mapping SET account_id=? WHERE id=?", (new_acc_id, mapping_id))
                conn.commit()
                dlg.destroy()
                self._refresh()
                messagebox.showinfo("تم", "تم تحديث الربط بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", str(e), parent=dlg)
            finally:
                conn.close()
                
        make_button(dlg, "💾 حفظ", _save, "success", 15).pack(pady=20)

# ============================================================
# END OF Account Mapping Tab
# ============================================================
