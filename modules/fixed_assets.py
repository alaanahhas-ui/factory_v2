# -*- coding: utf-8 -*-
"""
Factory v3 — Fixed Assets Module (Part A)
==========================================
يحتوي على:
- FixedAssetsModule (الواجهة الرئيسية + 6 تابات)
- AssetsTab (تاب الأصول)
- AssetDialog (نافذة إضافة/تعديل أصل)
"""

import tkinter as tk
import sqlite3
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, make_label,
    setup_dynamic_window, bind_windows_shortcuts,
    attach_standard_events, build_standard_screen,
    generate_code_safe
)

# استيراد التابات من الأجزاء الأخرى (سيتم دمجها في سكريبت التطبيق)
try:
    from modules.fixed_assets_partB import CategoriesTab, DepreciationTab
except ImportError:
    CategoriesTab = None
    DepreciationTab = None

try:
    from modules.fixed_assets_partC import TransfersTab, DisposalTab
except ImportError:
    TransfersTab = None
    DisposalTab = None

try:
    from modules.fixed_assets_partD import ReportsTab
except ImportError:
    ReportsTab = None


# ============================================================
# الوحدة الرئيسية
# ============================================================
class FixedAssetsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame

        # [AUTO_DEPRECIATION_V1] تشغيل الإهلاك التلقائي
        try:
            from core.accounting_engine import auto_post_depreciation
            posted = auto_post_depreciation(self.company_id)
            if posted > 0:
                from tkinter import messagebox
                messagebox.showinfo("إهلاك تلقائي", f"تم إنشاء قيود إهلاك تلقائية لـ {posted} أصل.", parent=self.app)
        except Exception as e:
            print(f"[AUTO DEPRECIATION ERROR]: {e}")


        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="🏗️ الأصول الثابتة",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_assets = tk.Frame(notebook, bg=c["bg"])
        tab_categories = tk.Frame(notebook, bg=c["bg"])
        tab_depreciation = tk.Frame(notebook, bg=c["bg"])
        tab_transfers = tk.Frame(notebook, bg=c["bg"])
        tab_disposal = tk.Frame(notebook, bg=c["bg"])
        tab_reports = tk.Frame(notebook, bg=c["bg"])

        notebook.add(tab_assets, text="📦 الأصول")
        notebook.add(tab_categories, text="📁 الفئات")
        notebook.add(tab_depreciation, text="📉 الإهلاك")
        notebook.add(tab_transfers, text="🔄 التحويلات")
        notebook.add(tab_disposal, text="🗑️ التخلص")
        notebook.add(tab_reports, text="📊 التقارير")

        # بناء تاب الأصول (الجزء A)
        try:
            AssetsTab(self.app, self.company_id, tab_assets).build()
        except Exception as _e:
            import traceback; traceback.print_exc()
            print(f"[FA/AssetsTab] {_e}")
            try:
                self._placeholder(tab_assets, f"Assets: {_e}")
            except Exception: pass

        # بناء باقي التابات (الأجزاء B, C, D)
        if CategoriesTab:
            try:
                CategoriesTab(self.app, self.company_id, tab_categories).build()
            except Exception as _e:
                import traceback; traceback.print_exc()
                print(f"[FA/CategoriesTab] {_e}")
                try:
                    self._placeholder(tab_categories, f"Categories: {_e}")
                except Exception: pass
        else:
            self._placeholder(tab_categories, "تاب الفئات (الجزء B)")

        if DepreciationTab:
            try:
                DepreciationTab(self.app, self.company_id, tab_depreciation).build()
            except Exception as _e:
                import traceback; traceback.print_exc()
                print(f"[FA/DepreciationTab] {_e}")
                try:
                    self._placeholder(tab_depreciation, f"Depreciation: {_e}")
                except Exception: pass
        else:
            self._placeholder(tab_depreciation, "تاب الإهلاك (الجزء B)")

        if TransfersTab:
            try:
                TransfersTab(self.app, self.company_id, tab_transfers).build()
            except Exception as _e:
                import traceback; traceback.print_exc()
                print(f"[FA/TransfersTab] {_e}")
                try:
                    self._placeholder(tab_transfers, f"Transfers: {_e}")
                except Exception: pass
        else:
            self._placeholder(tab_transfers, "تاب التحويلات (الجزء C)")

        if DisposalTab:
            try:
                DisposalTab(self.app, self.company_id, tab_disposal).build()
            except Exception as _e:
                import traceback; traceback.print_exc()
                print(f"[FA/DisposalTab] {_e}")
                try:
                    self._placeholder(tab_disposal, f"Disposal: {_e}")
                except Exception: pass
        else:
            self._placeholder(tab_disposal, "تاب التخلص (الجزء C)")

        if ReportsTab:
            try:
                ReportsTab(self.app, self.company_id, tab_reports).build()
            except Exception as _e:
                import traceback; traceback.print_exc()
                print(f"[FA/ReportsTab] {_e}")
                try:
                    self._placeholder(tab_reports, f"Reports: {_e}")
                except Exception: pass
        else:
            self._placeholder(tab_reports, "تاب التقارير (الجزء D)")

    def _placeholder(self, parent, text):
        c = get_colors()
        tk.Label(
            parent, text=f"⚠️ {text} - غير مثبت",
            bg=c["bg"], fg="red", font=("Arial", 12, "bold")
        ).pack(expand=True)


# ============================================================
# تاب الأصول
# ============================================================
class AssetsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📦 إدارة الأصول الثابتة",
            self._refresh, self._add, self._edit, self._delete,
            None, None, self._on_search,
            extra_buttons=[("🔄 إعادة تقييم", self._revalue, "info")]
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = ("ID", "الكود", "الاسم", "الفئة", "تاريخ الشراء",
                "قيمة الشراء", "مجمع الإهلاك", "القيمة الدفترية", "الحالة")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 80, 200, 120, 100, 100, 100, 100, 80], 20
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
            SELECT fa.id, fa.code, fa.name,
                   COALESCE(fc.name, '-') AS category_name,
                   fa.purchase_date, fa.purchase_value,
                   COALESCE(fa.total_depreciated, 0) AS total_dep,
                   COALESCE(fa.current_book_value, fa.purchase_value) AS book_value,
                   fa.state
            FROM fixed_assets fa
            LEFT JOIN fixed_asset_categories fc ON fa.category_id = fc.id
            WHERE fa.company_id=? AND fa.is_deleted=0
            ORDER BY fa.id DESC
        """, (self.company_id,))

        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} أصل")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        state_map = {
            "draft": "📝 مسودة", "open": "✅ مفتوح",
            "paused": "⏸️ موقوف", "closed": "🔒 مغلق",
            "disposed": "🗑️ متخلص منه"
        }
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"], row["name"],
                row["category_name"], row["purchase_date"] or "-",
                f"{row['purchase_value']:,.2f}",
                f"{row['total_dep']:,.2f}",
                f"{row['book_value']:,.2f}",
                state_map.get(row["state"], row["state"] or "-")
            ))

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["code"]).lower()
            or v in str(r["name"]).lower()
            or v in str(r["category_name"]).lower()
        ]
        self._render(filtered)

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        AssetDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if iid:
            AssetDialog(self.app, self.company_id, self._refresh, asset_id=iid)

    def _revalue(self):
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر أصلاً أولاً", parent=self.app)
        
        try:
            from modules.fixed_assets_revaluation import AssetRevaluationDialog
            AssetRevaluationDialog(self.app, self.company_id, iid, self._refresh)
        except ImportError:
            messagebox.showerror("خطأ", "وحدة إعادة التقييم غير موجودة.\nيرجى التأكد من وجود ملف fixed_assets_revaluation.py", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ", f"حدث خطأ أثناء فتح نافذة إعادة التقييم:\n{str(e)}", parent=self.app)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno("تأكيد", "حذف الأصل؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            UPDATE fixed_assets
            SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (iid,))
        conn.commit()
        conn.close()
        self._refresh()


# ============================================================
# نافذة إضافة/تعديل أصل
# ============================================================
class AssetDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, asset_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.asset_id = asset_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل أصل" if asset_id else "أصل جديد", 900, 800
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._category_map = {}
        self._account_map = {}
        self._load_lookups()
        self._build(c)

        if asset_id:
            self._load_data(asset_id)
        else:
            self._init_new()

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT id, code, name, depreciation_method,
                   useful_life, depreciation_rate
            FROM fixed_asset_categories
            WHERE company_id=? AND is_deleted=0
        """, (self.company_id,))
        cats = cur.fetchall()

        if not cats:
            conn.close()
            messagebox.showwarning(
                "تنبيه",
                "لا توجد فئات أصول معرفة — أضف فئة أولاً من تاب الفئات.",
                parent=self,
            )
            self.destroy()
            return

        for r in cats:
            self._category_map[r["name"]] = {
                "id": r["id"], "code": r["code"],
                "method": r["depreciation_method"],
                "useful_life": r["useful_life"],
                "rate": r["depreciation_rate"],
            }

        cur.execute("""
            SELECT id, code, name, account_type
            FROM chart_of_accounts
            WHERE company_id=? AND is_active=1 AND is_group=0
            ORDER BY code
        """, (self.company_id,))
        self._account_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        canvas = tk.Canvas(self, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=c["bg"])
        inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        f = inner
        r = 0

        # === القسم 1: البيانات الأساسية ===
        tk.Label(f, text="📦 البيانات الأساسية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10
        )
        r += 1

        def add_field(label, var_name, r_idx, col_idx, width=30, is_req=False):
            txt = f"{label} *:" if is_req else f"{label}:"
            tk.Label(f, text=txt, bg=c["bg"]).grid(
                row=r_idx, column=col_idx, sticky="e", padx=5, pady=5
            )
            var = tk.StringVar()
            setattr(self, var_name, var)
            entry = tk.Entry(f, textvariable=var, width=width)
            entry.grid(row=r_idx, column=col_idx+1, sticky="w", padx=5, pady=5)
            bind_windows_shortcuts(entry)
            return var

        add_field("الكود", "code_var", r, 0, is_req=True)
        add_field("الاسم", "name_var", r, 2, width=40, is_req=True)
        r += 1

        add_field("الاسم بالإنجليزية", "name_en_var", r, 0, width=40)
        add_field("الرقم التسلسلي", "serial_var", r, 2)
        r += 1

        # الفئة
        tk.Label(f, text="الفئة *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.category_var = tk.StringVar()
        self.category_cb = ttk.Combobox(
            f, textvariable=self.category_var,
            values=list(self._category_map.keys()),
            state="readonly", width=27
        )
        self.category_cb.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.category_cb.bind("<<ComboboxSelected>>", self._on_category_selected)

        tk.Label(f, text="الموقع:", bg=c["bg"]).grid(
            row=r, column=2, sticky="e", padx=5, pady=5
        )
        self.location_var = tk.StringVar()
        tk.Entry(f, textvariable=self.location_var, width=27).grid(
            row=r, column=3, sticky="w", padx=5, pady=5
        )
        r += 1

        # === القسم 2: القيم المالية ===
        tk.Label(f, text="💰 القيم المالية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10
        )
        r += 1

        add_field("تاريخ الشراء", "purchase_date_var", r, 0)
        self.purchase_date_var.set(datetime.now().strftime("%Y-%m-%d"))
        add_field("قيمة الشراء", "purchase_value_var", r, 2)
        r += 1

        add_field("قيمة الإنقاذ", "salvage_value_var", r, 0)
        self.salvage_value_var.set("0")
        add_field("العمر (شهور)", "useful_life_var", r, 2)
        r += 1

        # === القسم 3: الإهلاك ===
        tk.Label(f, text="📉 إعدادات الإهلاك", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10
        )
        r += 1

        tk.Label(f, text="طريقة الإهلاك:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.method_var = tk.StringVar(value="linear")
        ttk.Combobox(
            f, textvariable=self.method_var,
            values=["linear", "declining"],
            state="readonly", width=27
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="معامل التناقص:", bg=c["bg"]).grid(
            row=r, column=2, sticky="e", padx=5, pady=5
        )
        self.declining_var = tk.StringVar(value="2.0")
        tk.Entry(f, textvariable=self.declining_var, width=27).grid(
            row=r, column=3, sticky="w", padx=5, pady=5
        )
        r += 1

        add_field("تاريخ بدء الإهلاك", "dep_start_var", r, 0)
        self.dep_start_var.set(datetime.now().strftime("%Y-%m-%d"))
        add_field("أشهر إهلاك سابقة", "already_dep_var", r, 2)
        self.already_dep_var.set("0")
        r += 1

        # === القسم 4: الحسابات ===
        tk.Label(f, text="💼 الحسابات المحاسبية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10
        )
        r += 1

        tk.Label(f, text="حساب الأصل *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.asset_acc_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.asset_acc_var,
            values=list(self._account_map.keys()),
            state="readonly", width=27
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="حساب مجمع الإهلاك *:", bg=c["bg"]).grid(
            row=r, column=2, sticky="e", padx=5, pady=5
        )
        self.dep_acc_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.dep_acc_var,
            values=list(self._account_map.keys()),
            state="readonly", width=27
        ).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="حساب المصروف *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.exp_acc_var = tk.StringVar()
        ttk.Combobox(
            f, textvariable=self.exp_acc_var,
            values=list(self._account_map.keys()),
            state="readonly", width=27
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        # === القسم 5: الحالة والملاحظات ===
        tk.Label(f, text="📋 الحالة والملاحظات", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10
        )
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.state_var = tk.StringVar(value="open")
        ttk.Combobox(
            f, textvariable=self.state_var,
            values=["draft", "open", "paused", "closed"],
            state="readonly", width=27
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(
            row=r, column=0, sticky="ne", padx=5, pady=5
        )
        self.notes_text = tk.Text(f, width=60, height=4)
        self.notes_text.grid(
            row=r, column=1, columnspan=3, sticky="w", padx=5, pady=5
        )
        r += 1

        # أزرار الحفظ
        btn_frame = tk.Frame(f, bg=c["bg"])
        btn_frame.grid(row=r, column=0, columnspan=4, pady=20)
        make_button(btn_frame, "💾 حفظ", self._save, "success", 18).pack(
            side="right", padx=10
        )
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 15).pack(
            side="right", padx=10
        )

    def _on_category_selected(self, event=None):
        cat_name = self.category_var.get()
        if cat_name in self._category_map:
            cat = self._category_map[cat_name]
            if cat["method"]:
                self.method_var.set(cat["method"])
            if cat["useful_life"]:
                self.useful_life_var.set(str(cat["useful_life"]))

    def _init_new(self):
        try:
            code = generate_code_safe(
                "fixed_assets", "FA-", self.company_id, pad=4
            )
            self.code_var.set(code)
        except Exception:
            self.code_var.set("FA-0001")

    def _load_data(self, aid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM fixed_assets WHERE id=?", (aid,))
        a = cur.fetchone()
        conn.close()
        if not a:
            self.destroy()
            return

        self.code_var.set(a["code"] or "")
        self.name_var.set(a["name"] or "")
        self.name_en_var.set(a["name_en"] or "")
        self.serial_var.set(a["serial_no"] or "")
        self.purchase_date_var.set(a["purchase_date"] or "")
        self.purchase_value_var.set(str(a["purchase_value"] or 0))
        self.salvage_value_var.set(str(a["salvage_value"] or 0))
        self.useful_life_var.set(str(a["useful_life_months"] or 60))
        self.method_var.set(a["depreciation_method"] or "linear")
        self.declining_var.set(str(a["declining_factor"] or 2.0))
        self.dep_start_var.set(a["depreciation_start_date"] or "")
        self.already_dep_var.set(str(a["already_depreciated_months"] or 0))
        self.location_var.set(a["location"] or "")
        self.state_var.set(a["state"] or "open")

        if a["category_id"]:
            for name, info in self._category_map.items():
                if info["id"] == a["category_id"]:
                    self.category_var.set(name)
                    break

        for acc_field, acc_id in [
            ("asset_acc_var", a["account_asset_id"]),
            ("dep_acc_var", a["account_depreciation_id"]),
            ("exp_acc_var", a["account_expense_id"]),
        ]:
            if acc_id:
                for name, aid_val in self._account_map.items():
                    if aid_val == acc_id:
                        getattr(self, acc_field).set(name)
                        break

        if a["notes"]:
            self.notes_text.insert("1.0", a["notes"])

    def _save(self):
        code = self.code_var.get().strip()
        name = self.name_var.get().strip()
        if not code or not name:
            messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
            return

        cat_name = self.category_var.get()
        cat_id = self._category_map.get(cat_name, {}).get("id")

        if not cat_id:
            messagebox.showwarning("تنبيه", "يجب اختيار الفئة", parent=self)
            return

        try:
            purchase_value = float(self.purchase_value_var.get() or 0)
            salvage_value = float(self.salvage_value_var.get() or 0)
            useful_life = int(self.useful_life_var.get() or 60)
        except ValueError:
            messagebox.showerror("خطأ", "القيم الرقمية غير صحيحة", parent=self)
            return

        asset_acc_id = self._account_map.get(self.asset_acc_var.get())
        dep_acc_id = self._account_map.get(self.dep_acc_var.get())
        exp_acc_id = self._account_map.get(self.exp_acc_var.get())

        if not asset_acc_id:
            return messagebox.showwarning("تنبيه", "يجب اختيار حساب الأصل", parent=self)
        if not dep_acc_id:
            return messagebox.showwarning("تنبيه", "يجب اختيار حساب مجمع الإهلاك", parent=self)
        if not exp_acc_id:
            return messagebox.showwarning("تنبيه", "يجب اختيار حساب المصروف", parent=self)

        # [PRE-CHECK] التحقق من وجود الفئة والحسابات قبل الحفظ لمنع FOREIGN KEY
        try:
            _c = get_conn()
            _cur = _c.cursor()
            
            if not cat_id:
                raise Exception("لم يتم اختيار فئة الأصل.")
            _cur.execute("SELECT id FROM fixed_asset_categories WHERE id=?", (cat_id,))
            if not _cur.fetchone():
                raise Exception(f"فئة الأصل (ID={cat_id}) غير موجودة في قاعدة البيانات. ربما تم حذفها.")
                
            for acc_name, acc_id in [("حساب الأصل", asset_acc_id), ("مجمع الإهلاك", dep_acc_id), ("حساب المصروف", exp_acc_id)]:
                if not acc_id:
                    raise Exception(f"لم يتم اختيار {acc_name}.")
                _cur.execute("SELECT id FROM chart_of_accounts WHERE id=? AND is_active=1", (acc_id,))
                if not _cur.fetchone():
                    raise Exception(f"{acc_name} (ID={acc_id}) غير موجود أو غير نشط في دليل الحسابات.")
            _c.close()
        except Exception as check_err:
            if 'conn' in locals() and conn: conn.close()
            return messagebox.showerror("خطأ في البيانات", str(check_err), parent=self)

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.asset_id:
                cur.execute("""
                    UPDATE fixed_assets SET
                        code=?, name=?, name_en=?, category_id=?,
                        purchase_date=?, purchase_value=?, salvage_value=?,
                        useful_life_months=?, depreciation_method=?,
                        declining_factor=?, depreciation_start_date=?,
                        already_depreciated_months=?,
                        account_asset_id=?, account_depreciation_id=?,
                        account_expense_id=?, location=?, serial_no=?,
                        state=?, notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    code, name, self.name_en_var.get(), cat_id,
                    self.purchase_date_var.get(), purchase_value, salvage_value,
                    useful_life, self.method_var.get(),
                    float(self.declining_var.get() or 2.0),
                    self.dep_start_var.get(),
                    int(self.already_dep_var.get() or 0),
                    asset_acc_id, dep_acc_id, exp_acc_id,
                    self.location_var.get(), self.serial_var.get(),
                    self.state_var.get(),
                    self.notes_text.get("1.0", "end").strip(),
                    self.asset_id
                ))
            else:
                # [DIAGNOSTIC] طباعة الأرقام قبل الإدخال
                print(f"DEBUG INSERT: company={self.company_id}, cat_id={cat_id}, asset_acc={asset_acc_id}, dep_acc={dep_acc_id}, exp_acc={exp_acc_id}")
                
                cur.execute("""
                    INSERT INTO fixed_assets (
                        company_id, code, name, name_en, category_id,
                        purchase_date, purchase_value, salvage_value,
                        useful_life_months, depreciation_method,
                        declining_factor, depreciation_start_date,
                        already_depreciated_months,
                        account_asset_id, account_depreciation_id,
                        account_expense_id, location, serial_no,
                        state, current_book_value, notes
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, code, name, self.name_en_var.get(), cat_id,
                    self.purchase_date_var.get(), purchase_value, salvage_value,
                    useful_life, self.method_var.get(),
                    float(self.declining_var.get() or 2.0),
                    self.dep_start_var.get(),
                    int(self.already_dep_var.get() or 0),
                    asset_acc_id, dep_acc_id, exp_acc_id,
                    self.location_var.get(), self.serial_var.get(),
                    self.state_var.get(), purchase_value,
                    self.notes_text.get("1.0", "end").strip()
                ))
            conn.commit()
            self.destroy()
            self.on_save()
            messagebox.showinfo("نجاح", "تم حفظ الأصل بنجاح", parent=self.app)
        except sqlite3.IntegrityError as e:
            conn.rollback()
            msg = f"خطأ في قاعدة البيانات (FOREIGN KEY):\n{e}\n\n"
            msg += f"الفئة: {cat_id}\nحساب الأصل: {asset_acc_id}\nمجمع الإهلاك: {dep_acc_id}\nالمصروف: {exp_acc_id}"
            messagebox.showerror("خطأ في الربط", msg, parent=self)
        except Exception as e:
            conn.rollback()
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطأ", f"فشل الحفظ: {e}", parent=self)
        finally:
            conn.close()


# نهاية الجزء A
# سيتم إضافة Parts B, C, D في الرسائل التالية

# -*- coding: utf-8 -*-
"""
Factory v3 — Fixed Assets Module (Part B)
==========================================
يحتوي على:
- CategoriesTab (تاب الفئات)
- CategoryDialog (نافذة إضافة/تعديل فئة)
- DepreciationTab (تاب الإهلاك)
"""

import tkinter as tk
import sqlite3
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree,
    setup_dynamic_window,
    attach_standard_events, build_standard_screen,
    generate_code_safe
)
from core.accounting_engine import (
    post_asset_depreciation,
    run_monthly_depreciation
)


# ============================================================
# تاب الفئات
# ============================================================
class CategoriesTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(
            self.parent, "📁 فئات الأصول",
            self._refresh, self._add, self._edit, self._delete
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "الكود", "الاسم", "طريقة الإهلاك",
                "العمر (شهور)", "نسبة الإهلاك")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 100, 250, 150, 120, 120], 20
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
            SELECT id, code, name, depreciation_method,
                   useful_life, depreciation_rate
            FROM fixed_asset_categories
            WHERE company_id=? AND is_deleted=0
            ORDER BY code
        """, (self.company_id,))

        method_map = {
            "linear": "القسط الثابت",
            "declining": "القسط المتناقص"
        }
        for row in cur.fetchall():
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"], row["name"],
                method_map.get(row["depreciation_method"],
                               row["depreciation_method"]),
                row["useful_life"] or 60,
                f"{row['depreciation_rate'] or 0}%"
            ))
        conn.close()
        if self.status_label:
            self.status_label.config(text="جاهز")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        CategoryDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if iid:
            CategoryDialog(self.app, self.company_id, self._refresh, category_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno("تأكيد", "حذف الفئة؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            UPDATE fixed_asset_categories
            SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (iid,))
        conn.commit()
        conn.close()
        self._refresh()


# ============================================================
# نافذة إضافة/تعديل فئة
# ============================================================
class CategoryDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, category_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.category_id = category_id

        c = get_colors()
        setup_dynamic_window(
            self, "تعديل فئة" if category_id else "فئة جديدة",
            600, 500
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()
        self._build(c)
        if category_id:
            self._load_data(category_id)
        else:
            self._init_new()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        def add_field(label, var_name, r_idx, width=30, is_req=False):
            txt = f"{label} *:" if is_req else f"{label}:"
            tk.Label(f, text=txt, bg=c["bg"]).grid(
                row=r_idx, column=0, sticky="e", padx=5, pady=5
            )
            var = tk.StringVar()
            setattr(self, var_name, var)
            tk.Entry(f, textvariable=var, width=width).grid(
                row=r_idx, column=1, sticky="w", padx=5, pady=5
            )

        add_field("الكود", "code_var", r, is_req=True)
        r += 1
        add_field("الاسم", "name_var", r, width=40, is_req=True)
        r += 1

        tk.Label(f, text="طريقة الإهلاك:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.method_var = tk.StringVar(value="linear")
        ttk.Combobox(
            f, textvariable=self.method_var,
            values=["linear", "declining"],
            state="readonly", width=27
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        add_field("العمر الافتراضي (شهور)", "useful_life_var", r)
        self.useful_life_var.set("60")
        r += 1
        add_field("نسبة الإهلاك (%)", "rate_var", r)
        self.rate_var.set("20")
        r += 1
        add_field("ملاحظات", "notes_var", r, width=50)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(
            side="right", padx=10
        )
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(
            side="right", padx=10
        )

    def _init_new(self):
        try:
            code = generate_code_safe(
                "fixed_asset_categories", "FC-", self.company_id, pad=3
            )
            self.code_var.set(code)
        except Exception:
            self.code_var.set("FC-001")

    def _load_data(self, cid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM fixed_asset_categories WHERE id=?", (cid,))
        cat = cur.fetchone()
        conn.close()
        if not cat:
            self.destroy()
            return
        self.code_var.set(cat["code"] or "")
        self.name_var.set(cat["name"] or "")
        self.method_var.set(cat["depreciation_method"] or "linear")
        self.useful_life_var.set(str(cat["useful_life"] or 60))
        self.rate_var.set(str(cat["depreciation_rate"] or 0))
        self.notes_var.set(cat["notes"] or "")

    def _save(self):
        code = self.code_var.get().strip()
        name = self.name_var.get().strip()
        if not code or not name:
            messagebox.showwarning("تنبيه", "الكود والاسم مطلوبان", parent=self)
            return

        try:
            useful_life = int(self.useful_life_var.get() or 60)
            rate = float(self.rate_var.get() or 0)
        except ValueError:
            messagebox.showerror("خطأ", "القيم الرقمية غير صحيحة", parent=self)
            return

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.category_id:
                cur.execute("""
                    UPDATE fixed_asset_categories SET
                        code=?, name=?, depreciation_method=?,
                        useful_life=?, depreciation_rate=?,
                        notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    code, name, self.method_var.get(),
                    useful_life, rate,
                    self.notes_var.get(), self.category_id
                ))
            else:
                cur.execute("""
                    INSERT INTO fixed_asset_categories (
                        company_id, code, name, depreciation_method,
                        useful_life, depreciation_rate, notes
                    ) VALUES (?,?,?,?,?,?,?)
                """, (
                    self.company_id, code, name, self.method_var.get(),
                    useful_life, rate, self.notes_var.get()
                ))
            conn.commit()
            self.destroy()
            self.on_save()
            messagebox.showinfo("نجاح", "تم حفظ الفئة بنجاح", parent=self.app)
        except sqlite3.IntegrityError as e:
            conn.rollback()
            messagebox.showerror("خطأ في قاعدة البيانات", str(e), parent=self)
        except Exception as e:
            conn.rollback()
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطأ", f"فشل الحفظ: {e}", parent=self)
        finally:
            conn.close()


# ============================================================
# تاب الإهلاك
# ============================================================
class DepreciationTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()

        # Header + Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        make_button(
            toolbar, "🔄 تحديث", self._refresh, "primary", 12
        ).pack(side="left", padx=4)

        make_button(
            toolbar, "📊 حساب إهلاك شهري (كل الأصول)",
            self._run_monthly_all, "success", 30
        ).pack(side="right", padx=4)

        make_button(
            toolbar, "✅ ترحيل الإهلاك المحدد",
            self._post_selected, "info", 25
        ).pack(side="right", padx=4)

        # Treeview
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("م", "الأصل", "التاريخ", "المبلغ",
                "مجمع الإهلاك", "القيمة الدفترية", "الحالة")
        self.tree = make_tree(
            tree_frame, cols,
            [50, 200, 100, 120, 120, 120, 100], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")

        # Status bar
        self.status_label = tk.Label(
            self.parent, text="جاهز", bg=c["bg"],
            fg=c["text_muted"], font=("Arial", 9), anchor="w", padx=10
        )
        self.status_label.pack(fill="x", side="bottom", pady=4)

        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT dh.id, fa.code || ' - ' || fa.name AS asset_name,
                   dh.depreciation_date, dh.amount,
                   dh.accumulated_depreciation, dh.net_book_value,
                   dh.journal_entry_id
            FROM depreciation_history dh
            JOIN fixed_assets fa ON dh.asset_id = fa.id
            WHERE dh.company_id=?
            ORDER BY dh.depreciation_date DESC, dh.id DESC
            LIMIT 200
        """, (self.company_id,))

        for row in cur.fetchall():
            status = "✅ مرحّل" if row["journal_entry_id"] else "⏳ غير مرحّل"
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["asset_name"],
                row["depreciation_date"] or "-",
                f"{row['amount']:,.2f}",
                f"{row['accumulated_depreciation'] or 0:,.2f}",
                f"{row['net_book_value'] or 0:,.2f}",
                status
            ))
        conn.close()
        if self.status_label:
            self.status_label.config(text="جاهز")

    def _run_monthly_all(self):
        if not messagebox.askyesno(
            "تأكيد",
            "هل تريد حساب وترحيل إهلاك شهر واحد لكل الأصول المفتوحة؟",
            parent=self.app
        ):
            return

        try:
            result = run_monthly_depreciation(self.company_id)
            posted = result.get("posted", 0)
            errors = result.get("errors", [])

            msg = f"✅ تم ترحيل إهلاك {posted} أصل بنجاح."
            if errors:
                msg += f"\n\n⚠️ أخطاء ({len(errors)}):\n"
                for e in errors[:5]:
                    msg += f"• {e}\n"
                if len(errors) > 5:
                    msg += f"... و {len(errors) - 5} أخطاء أخرى."

            messagebox.showinfo("نتيجة الترحيل", msg, parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل الترحيل: {e}", parent=self.app)

    def _post_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning(
                "تنبيه", "اختر سطراً واحداً على الأقل", parent=self.app
            )
            return

        success = 0
        errors = []

        # الحصول على asset_id لكل سطر
        conn = get_conn()
        cur = conn.cursor()
        for iid in selected:
            cur.execute("""
                SELECT asset_id FROM depreciation_history WHERE id=?
            """, (int(iid),))
            row = cur.fetchone()
            if not row:
                continue
            asset_id = row["asset_id"]

            try:
                n = post_asset_depreciation(
                    asset_id, self.company_id, months_to_post=1
                )
                success += n
            except Exception as e:
                errors.append(f"asset {asset_id}: {e}")
        conn.close()

        msg = f"✅ تم ترحيل {success} سطر إهلاك."
        if errors:
            msg += f"\n\n⚠️ أخطاء ({len(errors)}):\n"
            for e in errors[:5]:
                msg += f"• {e}\n"

        messagebox.showinfo("نتيجة الترحيل", msg, parent=self.app)
        self._refresh()


# نهاية الجزء B

# -*- coding: utf-8 -*-
"""
Factory v3 — Fixed Assets Module (Part C)
==========================================
يحتوي على:
- TransfersTab (تاب التحويلات)
- TransferDialog (نافذة إضافة تحويل)
- DisposalTab (تاب التخلص)
- DisposalDialog (نافذة إضافة تخلص)
"""

import tkinter as tk
import sqlite3
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree,
    setup_dynamic_window,
    attach_standard_events, build_standard_screen,
    generate_code_safe
)
from core.accounting_engine import post_asset_disposal


# ============================================================
# تاب التحويلات
# ============================================================
class TransfersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(
            self.parent, "🔄 تحويلات الأصول",
            self._refresh, self._add, None, self._delete
        )
        self.status_label = screen["status_label"]

        cols = ("م", "الأصل", "من موقع", "إلى موقع",
                "التاريخ", "النوع", "السبب")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 200, 120, 120, 100, 100, 200], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(
            self.tree,
            delete_cb=self._delete, refresh_cb=self._refresh,
            add_cb=self._add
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
            SELECT at.id, fa.code || ' - ' || fa.name AS asset_name,
                   at.from_location, at.to_location,
                   at.transfer_date, at.transfer_type, at.reason
            FROM asset_transfers at
            JOIN fixed_assets fa ON at.asset_id = fa.id
            WHERE at.company_id=?
            ORDER BY at.transfer_date DESC, at.id DESC
            LIMIT 200
        """, (self.company_id,))

        for row in cur.fetchall():
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["asset_name"],
                row["from_location"] or "-",
                row["to_location"] or "-",
                row["transfer_date"] or "-",
                row["transfer_type"] or "-",
                row["reason"] or "-"
            ))
        conn.close()
        if self.status_label:
            self.status_label.config(text="جاهز")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        TransferDialog(self.app, self.company_id, self._refresh)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno("تأكيد", "حذف التحويل؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM asset_transfers WHERE id=?", (iid,))
        conn.commit()
        conn.close()
        self._refresh()


class TransferDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "تحويل أصل", 600, 500)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._assets_map = {}
        self._load_assets()
        self._build(c)

    def _load_assets(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name, location
            FROM fixed_assets
            WHERE company_id=? AND is_deleted=0
              AND state NOT IN ('disposed', 'closed')
            ORDER BY code
        """, (self.company_id,))
        for r in cur.fetchall():
            display = f"{r['code']} - {r['name']}"
            self._assets_map[display] = {
                "id": r["id"], "location": r["location"] or ""
            }
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="الأصل *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.asset_var = tk.StringVar()
        self.asset_cb = ttk.Combobox(
            f, textvariable=self.asset_var,
            values=list(self._assets_map.keys()),
            state="readonly", width=40
        )
        self.asset_cb.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.asset_cb.bind("<<ComboboxSelected>>", self._on_asset_selected)
        r += 1

        tk.Label(f, text="من موقع:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.from_var = tk.StringVar()
        tk.Entry(f, textvariable=self.from_var, width=40,
                 state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=5
        )
        r += 1

        tk.Label(f, text="إلى موقع *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.to_var = tk.StringVar()
        tk.Entry(f, textvariable=self.to_var, width=40).grid(
            row=r, column=1, sticky="w", padx=5, pady=5
        )
        r += 1

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.date_var = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d")
        )
        tk.Entry(f, textvariable=self.date_var, width=40).grid(
            row=r, column=1, sticky="w", padx=5, pady=5
        )
        r += 1

        tk.Label(f, text="نوع التحويل:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.type_var = tk.StringVar(value="location")
        ttk.Combobox(
            f, textvariable=self.type_var,
            values=["location", "department", "branch", "warehouse"],
            state="readonly", width=37
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="السبب:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.reason_var = tk.StringVar()
        tk.Entry(f, textvariable=self.reason_var, width=40).grid(
            row=r, column=1, sticky="w", padx=5, pady=5
        )
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(
            row=r, column=0, sticky="ne", padx=5, pady=5
        )
        self.notes_text = tk.Text(f, width=40, height=4)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(
            side="right", padx=10
        )
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(
            side="right", padx=10
        )

    def _on_asset_selected(self, event=None):
        asset_display = self.asset_var.get()
        if asset_display in self._assets_map:
            self.from_var.set(self._assets_map[asset_display]["location"])

    def _save(self):
        asset_display = self.asset_var.get()
        to_location = self.to_var.get().strip()
        transfer_date = self.date_var.get().strip()

        if not asset_display or not to_location or not transfer_date:
            messagebox.showwarning(
                "تنبيه",
                "الأصل والموقع الجديد والتاريخ مطلوبة",
                parent=self
            )
            return

        asset_id = self._assets_map[asset_display]["id"]

        conn = get_conn()
        cur = conn.cursor()
        try:
            # 1. تسجيل التحويل
            cur.execute("""
                INSERT INTO asset_transfers (
                    company_id, asset_id, from_location, to_location,
                    transfer_date, transfer_type, reason, notes
                ) VALUES (?,?,?,?,?,?,?,?)
            """, (
                self.company_id, asset_id,
                self.from_var.get(), to_location,
                transfer_date, self.type_var.get(),
                self.reason_var.get(),
                self.notes_text.get("1.0", "end").strip()
            ))

            # 2. تحديث موقع الأصل
            cur.execute("""
                UPDATE fixed_assets
                SET location=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (to_location, asset_id))

            conn.commit()
            self.destroy()
            self.on_save()
            messagebox.showinfo(
                "نجاح", "تم تحويل الأصل بنجاح", parent=self.app
            )
        except Exception as e:
            conn.rollback()
            messagebox.showerror(
                "خطأ", f"فشل التحويل: {e}", parent=self
            )
        finally:
            conn.close()


# ============================================================
# تاب التخلص
# ============================================================
class DisposalTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(
            self.parent, "🗑️ التخلص من الأصول",
            self._refresh, self._add, None, None,
            None, self._post_selected
        )
        self.status_label = screen["status_label"]

        cols = ("م", "الأصل", "التاريخ", "النوع",
                "مبلغ البيع", "الربح/الخسارة", "الحالة")
        self.tree = make_tree(
            screen["tree_frame"], cols,
            [50, 200, 100, 120, 120, 120, 100], 20
        )
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(
            self.tree,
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
            SELECT ad.id, fa.code || ' - ' || fa.name AS asset_name,
                   ad.disposal_date, ad.disposal_type,
                   ad.sale_amount, ad.gain_loss, ad.journal_entry_id
            FROM asset_disposal ad
            JOIN fixed_assets fa ON ad.asset_id = fa.id
            WHERE ad.company_id=?
            ORDER BY ad.disposal_date DESC, ad.id DESC
            LIMIT 200
        """, (self.company_id,))

        type_map = {
            "sale": "بيع",
            "scrap": "إهلاك (تخريد)",
            "donation": "تبرع",
            "trade_in": "استبدال"
        }
        for row in cur.fetchall():
            status = "✅ مرحّل" if row["journal_entry_id"] else "⏳ غير مرحّل"
            gain_loss = row["gain_loss"] or 0
            gl_text = (
                f"🟢 +{gain_loss:,.2f}" if gain_loss > 0
                else f"🔴 {gain_loss:,.2f}" if gain_loss < 0
                else "0.00"
            )
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["asset_name"],
                row["disposal_date"] or "-",
                type_map.get(row["disposal_type"],
                             row["disposal_type"] or "-"),
                f"{row['sale_amount'] or 0:,.2f}",
                gl_text,
                status
            ))
        conn.close()
        if self.status_label:
            self.status_label.config(text="جاهز")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        DisposalDialog(self.app, self.company_id, self._refresh)

    def _post_selected(self):
        iid = self._sel()
        if not iid:
            messagebox.showwarning(
                "تنبيه", "اختر سطراً واحداً", parent=self.app
            )
            return

        try:
            post_asset_disposal(iid, self.company_id)
            messagebox.showinfo(
                "نجاح", "تم ترحيل التخلص بنجاح", parent=self.app
            )
            self._refresh()
        except Exception as e:
            messagebox.showerror(
                "خطأ", f"فشل الترحيل: {e}", parent=self.app
            )


class DisposalDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "تخلص من أصل", 650, 600)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._assets_map = {}
        self._load_assets()
        self._build(c)

    def _load_assets(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name, purchase_value,
                   total_depreciated, current_book_value
            FROM fixed_assets
            WHERE company_id=? AND is_deleted=0
              AND state IN ('open', 'paused')
            ORDER BY code
        """, (self.company_id,))
        for r in cur.fetchall():
            display = f"{r['code']} - {r['name']}"
            self._assets_map[display] = {
                "id": r["id"],
                "purchase": float(r["purchase_value"] or 0),
                "accum_dep": float(r["total_depreciated"] or 0),
                "book_value": float(r["current_book_value"]
                                    or r["purchase_value"] or 0)
            }
        conn.close()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="الأصل *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.asset_var = tk.StringVar()
        self.asset_cb = ttk.Combobox(
            f, textvariable=self.asset_var,
            values=list(self._assets_map.keys()),
            state="readonly", width=40
        )
        self.asset_cb.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        self.asset_cb.bind("<<ComboboxSelected>>", self._on_asset_selected)
        r += 1

        tk.Label(f, text="القيمة الدفترية:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.book_value_var = tk.StringVar(value="0.00")
        tk.Entry(f, textvariable=self.book_value_var, width=40,
                 state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=5
        )
        r += 1

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.date_var = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d")
        )
        tk.Entry(f, textvariable=self.date_var, width=40).grid(
            row=r, column=1, sticky="w", padx=5, pady=5
        )
        r += 1

        tk.Label(f, text="نوع التخلص:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.type_var = tk.StringVar(value="sale")
        ttk.Combobox(
            f, textvariable=self.type_var,
            values=["sale", "scrap", "donation", "trade_in"],
            state="readonly", width=37
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        tk.Label(f, text="مبلغ البيع:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.sale_var = tk.StringVar(value="0")
        entry_sale = tk.Entry(f, textvariable=self.sale_var, width=40)
        entry_sale.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        entry_sale.bind("<KeyRelease>", self._calc_gain_loss)
        r += 1

        tk.Label(f, text="الربح/الخسارة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=5
        )
        self.gain_loss_var = tk.StringVar(value="0.00")
        tk.Entry(f, textvariable=self.gain_loss_var, width=40,
                 state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=5
        )
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(
            row=r, column=0, sticky="ne", padx=5, pady=5
        )
        self.notes_text = tk.Text(f, width=40, height=4)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(
            side="right", padx=10
        )
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(
            side="right", padx=10
        )

    def _on_asset_selected(self, event=None):
        asset_display = self.asset_var.get()
        if asset_display in self._assets_map:
            info = self._assets_map[asset_display]
            self.book_value_var.set(f"{info['book_value']:,.2f}")
            self._calc_gain_loss()

    def _calc_gain_loss(self, event=None):
        try:
            sale = float(self.sale_var.get() or 0)
        except ValueError:
            sale = 0

        asset_display = self.asset_var.get()
        if asset_display in self._assets_map:
            book = self._assets_map[asset_display]["book_value"]
            gain_loss = sale - book
            self.gain_loss_var.set(f"{gain_loss:,.2f}")

    def _save(self):
        asset_display = self.asset_var.get()
        disposal_date = self.date_var.get().strip()

        if not asset_display or not disposal_date:
            messagebox.showwarning(
                "تنبيه", "الأصل والتاريخ مطلوبان", parent=self
            )
            return

        info = self._assets_map[asset_display]

        try:
            sale_amount = float(self.sale_var.get() or 0)
        except ValueError:
            sale_amount = 0

        gain_loss = sale_amount - info["book_value"]

        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO asset_disposal (
                    company_id, asset_id, disposal_date, disposal_type,
                    sale_amount, accumulated_depreciation, net_book_value,
                    gain_loss, notes
                ) VALUES (?,?,?,?,?,?,?,?,?)
            """, (
                self.company_id, info["id"],
                disposal_date, self.type_var.get(),
                sale_amount, info["accum_dep"], info["book_value"],
                gain_loss,
                self.notes_text.get("1.0", "end").strip()
            ))
            conn.commit()
            self.destroy()
            self.on_save()
            messagebox.showinfo(
                "نجاح",
                "تم تسجيل التخلص. اضغط 'ترحيل' لإنشاء القيد المحاسبي.",
                parent=self.app
            )
        except Exception as e:
            conn.rollback()
            messagebox.showerror(
                "خطأ", f"فشل الحفظ: {e}", parent=self
            )
        finally:
            conn.close()


# نهاية الجزء C

# -*- coding: utf-8 -*-
"""
Factory v3 — Fixed Assets Module (Part D)
==========================================
يحتوي على:
- ReportsTab (تاب التقارير)
- توليد 3 تقارير PDF: الأصول، الإهلاك، القيمة الدفترية
"""

import tkinter as tk
import sqlite3
from tkinter import ttk, messagebox, filedialog
import os
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree,
    build_standard_screen
)
from printing.pdf_base import (
    build_document,
    generate_pdf_to_temp,
    get_company_info
)


class ReportsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent

    def build(self):
        c = get_colors()

        # Toolbar
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(
            toolbar, text="📊 تقارير الأصول الثابتة",
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 14, "bold")
        ).pack(side="right", padx=10)

        # أزرار التقارير
        btn_frame = tk.Frame(self.parent, bg=c["bg"])
        btn_frame.pack(fill="x", padx=20, pady=20)

        make_button(
            btn_frame, "📋 تقرير الأصول (كامل)",
            self._report_assets, "primary", 30
        ).pack(side="right", padx=10, pady=5)

        make_button(
            btn_frame, "📉 تقرير الإهلاك (السجل)",
            self._report_depreciation, "info", 30
        ).pack(side="right", padx=10, pady=5)

        make_button(
            btn_frame, "💰 تقرير القيمة الدفترية",
            self._report_book_value, "success", 30
        ).pack(side="right", padx=10, pady=5)

        # معلومات إضافية
        info_frame = tk.Frame(self.parent, bg=c["bg"])
        info_frame.pack(fill="x", padx=20, pady=20)

        tk.Label(
            info_frame,
            text=(
                "💡 التقارير تُنشئ ملف PDF مؤقت وتفتحه تلقائياً.\n"
                "يمكنك حفظه أو طباعته من نافذة المعاينة."
            ),
            bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 10), justify="right"
        ).pack(anchor="e")

    # ============================================================
    # تقرير الأصول الكامل
    # ============================================================
    def _report_assets(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT fa.code, fa.name, fa.name_en,
                       COALESCE(fc.name, '-') AS category_name,
                       fa.purchase_date, fa.purchase_value,
                       COALESCE(fa.total_depreciated, 0) AS total_dep,
                       COALESCE(fa.current_book_value,
                                fa.purchase_value) AS book_value,
                       fa.state, fa.location
                FROM fixed_assets fa
                LEFT JOIN fixed_asset_categories fc
                    ON fa.category_id = fc.id
                WHERE fa.company_id=? AND fa.is_deleted=0
                ORDER BY fa.code
            """, (self.company_id,))
            rows = cur.fetchall()
            conn.close()

            if not rows:
                messagebox.showinfo(
                    "معلومة", "لا توجد أصول مسجلة.", parent=self.app
                )
                return

            # حساب الإجماليات
            total_purchase = sum(float(r["purchase_value"] or 0) for r in rows)
            total_dep = sum(float(r["total_dep"] or 0) for r in rows)
            total_book = sum(float(r["book_value"] or 0) for r in rows)

            # بناء سطور التقرير
            lines = []
            state_map = {
                "draft": "مسودة", "open": "مفتوح",
                "paused": "موقوف", "closed": "مغلق",
                "disposed": "متخلص منه"
            }

            for idx, r in enumerate(rows, 1):
                lines.append({
                    "seq": idx,
                    "code": r["code"],
                    "name": r["name"],
                    "category": r["category_name"],
                    "date": r["purchase_date"] or "-",
                    "purchase": float(r["purchase_value"] or 0),
                    "dep": float(r["total_dep"] or 0),
                    "book": float(r["book_value"] or 0),
                    "state": state_map.get(r["state"], r["state"] or "-"),
                    "location": r["location"] or "-"
                })

            self._generate_pdf(
                title="تقرير الأصول الثابتة",
                fields=[
                    ("إجمالي عدد الأصول", str(len(rows))),
                    ("تاريخ التقرير",
                     datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines=lines,
                columns=[
                    ("seq", "#", 8),
                    ("code", "الكود", 20),
                    ("name", "الاسم", 40),
                    ("category", "الفئة", 25),
                    ("date", "تاريخ الشراء", 20),
                    ("purchase", "قيمة الشراء", 20),
                    ("dep", "مجمع الإهلاك", 20),
                    ("book", "القيمة الدفترية", 20),
                    ("state", "الحالة", 15),
                    ("location", "الموقع", 20),
                ],
                totals=[
                    ("إجمالي قيمة الشراء", total_purchase),
                    ("إجمالي مجمع الإهلاك", total_dep),
                    ("إجمالي القيمة الدفترية", total_book),
                ],
                prefix="fixed_assets_report"
            )
        except Exception as e:
            messagebox.showerror(
                "خطأ", f"تعذر إنشاء التقرير:\n{e}", parent=self.app
            )

    # ============================================================
    # تقرير الإهلاك
    # ============================================================
    def _report_depreciation(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT dh.depreciation_date, fa.code, fa.name,
                       dh.amount, dh.accumulated_depreciation,
                       dh.net_book_value,
                       dh.journal_entry_id
                FROM depreciation_history dh
                JOIN fixed_assets fa ON dh.asset_id = fa.id
                WHERE dh.company_id=?
                ORDER BY dh.depreciation_date, fa.code
            """, (self.company_id,))
            rows = cur.fetchall()
            conn.close()

            if not rows:
                messagebox.showinfo(
                    "معلومة",
                    "لا يوجد سجل إهلاك. قم بتشغيل حساب الإهلاك أولاً.",
                    parent=self.app
                )
                return

            total_amount = sum(float(r["amount"] or 0) for r in rows)

            lines = []
            for idx, r in enumerate(rows, 1):
                lines.append({
                    "seq": idx,
                    "date": r["depreciation_date"] or "-",
                    "code": r["code"],
                    "name": r["name"],
                    "amount": float(r["amount"] or 0),
                    "accum": float(r["accumulated_depreciation"] or 0),
                    "book": float(r["net_book_value"] or 0),
                    "status": "✅ مرحّل" if r["journal_entry_id"]
                              else "⏳ غير مرحّل"
                })

            self._generate_pdf(
                title="تقرير سجل الإهلاك",
                fields=[
                    ("عدد سطور الإهلاك", str(len(rows))),
                    ("تاريخ التقرير",
                     datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines=lines,
                columns=[
                    ("seq", "#", 8),
                    ("date", "التاريخ", 20),
                    ("code", "كود الأصل", 20),
                    ("name", "اسم الأصل", 40),
                    ("amount", "مبلغ الإهلاك", 20),
                    ("accum", "مجمع الإهلاك", 20),
                    ("book", "القيمة الدفترية", 20),
                    ("status", "الحالة", 20),
                ],
                totals=[
                    ("إجمالي الإهلاك", total_amount),
                ],
                prefix="depreciation_report"
            )
        except Exception as e:
            messagebox.showerror(
                "خطأ", f"تعذر إنشاء التقرير:\n{e}", parent=self.app
            )

    # ============================================================
    # تقرير القيمة الدفترية (حسب الفئة)
    # ============================================================
    def _report_book_value(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT COALESCE(fc.name, 'بدون فئة') AS category_name,
                       COUNT(*) AS count,
                       COALESCE(SUM(fa.purchase_value), 0) AS total_purchase,
                       COALESCE(SUM(fa.total_depreciated), 0) AS total_dep,
                       COALESCE(SUM(fa.current_book_value),
                                SUM(fa.purchase_value)) AS total_book
                FROM fixed_assets fa
                LEFT JOIN fixed_asset_categories fc
                    ON fa.category_id = fc.id
                WHERE fa.company_id=? AND fa.is_deleted=0
                GROUP BY fc.id
                ORDER BY total_purchase DESC
            """, (self.company_id,))
            rows = cur.fetchall()
            conn.close()

            if not rows:
                messagebox.showinfo(
                    "معلومة", "لا توجد أصول.", parent=self.app
                )
                return

            total_purchase = sum(float(r["total_purchase"] or 0) for r in rows)
            total_dep = sum(float(r["total_dep"] or 0) for r in rows)
            total_book = sum(float(r["total_book"] or 0) for r in rows)

            lines = []
            for idx, r in enumerate(rows, 1):
                lines.append({
                    "seq": idx,
                    "category": r["category_name"],
                    "count": r["count"],
                    "purchase": float(r["total_purchase"] or 0),
                    "dep": float(r["total_dep"] or 0),
                    "book": float(r["total_book"] or 0),
                    "dep_pct": (
                        (float(r["total_dep"] or 0)
                         / float(r["total_purchase"] or 1)) * 100
                    )
                })

            self._generate_pdf(
                title="تقرير القيمة الدفترية (حسب الفئة)",
                fields=[
                    ("عدد الفئات", str(len(rows))),
                    ("تاريخ التقرير",
                     datetime.now().strftime("%Y-%m-%d %H:%M")),
                ],
                lines=lines,
                columns=[
                    ("seq", "#", 8),
                    ("category", "الفئة", 50),
                    ("count", "عدد الأصول", 15),
                    ("purchase", "قيمة الشراء", 25),
                    ("dep", "مجمع الإهلاك", 25),
                    ("book", "القيمة الدفترية", 25),
                    ("dep_pct", "نسبة الإهلاك %", 20),
                ],
                totals=[
                    ("إجمالي قيمة الشراء", total_purchase),
                    ("إجمالي مجمع الإهلاك", total_dep),
                    ("إجمالي القيمة الدفترية", total_book),
                ],
                prefix="book_value_report"
            )
        except Exception as e:
            messagebox.showerror(
                "خطأ", f"تعذر إنشاء التقرير:\n{e}", parent=self.app
            )

    # ============================================================
    # دالة إنشاء PDF مشتركة
    # ============================================================
    def _generate_pdf(self, title, fields, lines, columns, totals, prefix):
        try:
            from core.db import get_conn
            from printing.pdf_base import build_document, get_company_info, get_letterhead
            
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            letterhead = get_letterhead(self.company_id, "fixed_asset_report", conn)
            conn.close()

            pdf_path = build_document(
                company_info=company_info,
                doc_title=title,
                doc_header_fields=fields,
                lines_data=lines,
                lines_columns=columns,
                totals_data=totals,
                signatures=["مدير الحسابات", "المدير المالي"],
                qr_data="FIXED_ASSETS",
                orientation="landscape",
                letterhead=letterhead
            )
            
            if pdf_path and os.path.exists(pdf_path):
                os.startfile(pdf_path)
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطأ", f"فشل إنشاء التقرير:\n{e}", parent=self.app)


# نهاية الجزء D

# [LOCALIZE_v2]