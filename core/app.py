# -*- coding: utf-8 -*-
"""
Factory v3 — core/app.py v8.1 (Odoo 17 + Sidebar Links)
=======================================================
- الشاشة الرئيسية (لوحة التحكم)
- القائمة الجانبية مربوطة بجميع الموديولات
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from core.db import get_conn

COLORS = {
    "topbar": "#714B67", "sidebar": "#FFFFFF", "sidebar_active": "#F1EFF3",
    "sidebar_hover": "#F5F5F5", "bg": "#F9FAFB", "card": "#FFFFFF",
    "primary": "#714B67", "text": "#2C3E50", "text_muted": "#8B8B8B",
    "border": "#E0E0E0", "success": "#00A09D", "warning": "#F0AD4E",
    "danger": "#D9534F", "info": "#17A2B8",
}

FONT_UI = ("Segoe UI", 10)
FONT_UI_BOLD = ("Segoe UI", 10, "bold")
FONT_H1 = ("Segoe UI", 20, "bold")
FONT_H2 = ("Segoe UI", 13, "bold")
FONT_SMALL = ("Segoe UI", 9)
FONT_TINY = ("Segoe UI", 8)
FONT_KPI_LABEL = ("Segoe UI", 9)
FONT_KPI_VAL = ("Segoe UI", 17, "bold")
FONT_KPI_UNIT = ("Segoe UI", 8)
FONT_EMOJI_LG = ("Segoe UI Emoji", 20)
FONT_EMOJI_MD = ("Segoe UI Emoji", 14)
FONT_EMOJI_SM = ("Segoe UI Emoji", 11)











# ── SuperCombo: supermarket-style dropdown (replaces ttk.Combobox) ──
# Import SearchableCombobox FIRST so its class hierarchy binds to the
# ORIGINAL ttk.Combobox — then we safely swap ttk.Combobox globally.
try:
    from core.widgets.searchable_combo import SearchableCombobox as _SearchableCombobox
except Exception:
    _SearchableCombobox = None

from core.widgets.super_combo import SuperCombo as _SuperCombo
import tkinter.ttk as _ttk_module

# ────────────────────────────────────────────────────────────────────


# ── FORCE SUPER COMBO (replaces ttk.Combobox globally) ──
import tkinter.ttk as _ttk_mod
from core.widgets.super_combo import SuperCombo as _SuperCombo
_ttk_mod.Combobox = _SuperCombo
# ──────────────────────────────────────────────────────

class MainApp(tk.Tk):
    def __init__(self, user_data=None):
        super().__init__()
        self.title("Factory v3 - Alaa El Nahhas")
        self.state("zoomed")
        self.configure(bg=COLORS["bg"])

        self.current_company_id = 1
        # بيانات المستخدم: تأتي من login.py أو من قيمة افتراضية آمنة
        if user_data:
            self.current_user = user_data
        else:
            self.current_user = {
                "id": 1,
                "username": "admin",
                "full_name": "مدير النظام",
                "role": "مدير النظام",
            }
        
        # متغير لتتبع التاب المفتوح حالياً (للإغلاق والرجوع)
        self.current_module_frame = None

        self._enable_global_smart_combos()
        self._build_topbar()
        self._build_body()
        
        # فتح الشاشة الرئيسية افتراضياً
        self.show_home()


    def _enable_global_smart_combos(self):
        """Enables type-to-filter on all ttk.Combobox widgets."""
        def _on_keyrelease(event):
            widget = event.widget
            if widget.winfo_class() != 'TCombobox':
                return
            # Don't interfere if it's readonly and user clicked arrow
            if not widget.get():
                if hasattr(widget, '_all_values'):
                    widget['values'] = widget._all_values
                return
            
            val = widget.get().lower()
            
            # Store original values on first interaction
            if not hasattr(widget, '_all_values'):
                widget._all_values = widget['values']
                
            if not widget._all_values:
                return

            filtered = [v for v in widget._all_values if val in str(v).lower()]
            
            if filtered:
                widget['values'] = filtered
                # Keep dropdown open
                try:
                    widget.event_generate('<Down>')
                except:
                    pass
            else:
                widget['values'] = widget._all_values

        self.bind_class("TCombobox", "<KeyRelease>", _on_keyrelease)

    def _build_topbar(self):
        c = COLORS
        # جلب بيانات الشركة والمستخدم
        company_name = "Factory v3"
        company_logo = ""
        user_name = "مستخدم"
        try:
            from core.db import get_conn
            import os
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT name, logo_path FROM companies WHERE id=?", (self.current_company_id,))
            row = cur.fetchone()
            if row:
                company_name = row["name"]
                if row["logo_path"] and os.path.exists(row["logo_path"]):
                    company_logo = row["logo_path"]
            conn.close()
        except: pass
        
        if hasattr(self, 'current_user') and isinstance(self.current_user, dict):
            user_name = self.current_user.get("full_name", "مستخدم")

        bar = tk.Frame(self, bg=c["topbar"], height=60)
        bar.pack(fill="x", side="top"); bar.pack_propagate(False)

        # Logo & Company Name
        left = tk.Frame(bar, bg=c["topbar"])
        left.pack(side="left", padx=15)
        
        if company_logo:
            try:
                from PIL import Image, ImageTk
                img = Image.open(company_logo)
                img.thumbnail((40, 40))
                self._topbar_logo = ImageTk.PhotoImage(img)
                tk.Label(left, image=self._topbar_logo, bg=c["topbar"]).pack(side="left", padx=(0, 10))
            except:
                tk.Label(left, text="🏭", bg=c["topbar"], fg="white", font=FONT_EMOJI_LG).pack(side="left", padx=(0, 8))
        else:
            tk.Label(left, text="🏭", bg=c["topbar"], fg="white", font=FONT_EMOJI_LG).pack(side="left", padx=(0, 8))
            
        tk.Label(left, text=company_name, bg=c["topbar"], fg="white", font=("Segoe UI", 14, "bold")).pack(side="left")

        # User Info & Icons
        right = tk.Frame(bar, bg=c["topbar"])
        right.pack(side="right", padx=15)
        
        # اسم المستخدم
        user_box = tk.Frame(right, bg=c["topbar"])
        user_box.pack(side="right", padx=10)
        tk.Label(user_box, text="👤", bg=c["topbar"], fg="white", font=FONT_EMOJI_MD).pack(side="left", padx=5)
        tk.Label(user_box, text=user_name, bg=c["topbar"], fg="white", font=FONT_UI_BOLD).pack(side="left")

        # الأيقونات (تعمل الآن)
        def _open_settings(): self._load_settings()
        def _open_notifications(): messagebox.showinfo("الإشعارات", "لا توجد إشعارات جديدة حالياً.", parent=self)
        def _open_help(): messagebox.showinfo("المساعدة", "مرحباً بك في نظام Factory v3.", parent=self)

        lbl_set = tk.Label(right, text="⚙️", bg=c["topbar"], fg="white", font=FONT_EMOJI_MD, cursor="hand2")
        lbl_set.pack(side="right", padx=8); lbl_set.bind("<Button-1>", lambda e: _open_settings())

        # زر تنظيف قاعدة البيانات
        def _open_cleaner():
            try:
                from modules.db_cleaner import DBCleanerModule
                self._clear_main()
                DBCleanerModule(self).show(parent=self.main_frame)
            except Exception as e:
                messagebox.showerror("خطأ", f"تعذر فتح تنظيف البيانات:\n{e}", parent=self)

        lbl_clean = tk.Label(right, text="🧹", bg=c["topbar"], fg="white", font=FONT_EMOJI_MD, cursor="hand2")
        lbl_clean.pack(side="right", padx=8); lbl_clean.bind("<Button-1>", lambda e: _open_cleaner())

        lbl_not = tk.Label(right, text="🔔", bg=c["topbar"], fg="white", font=FONT_EMOJI_MD, cursor="hand2")
        lbl_not.pack(side="right", padx=8); lbl_not.bind("<Button-1>", lambda e: _open_notifications())

        lbl_designer = tk.Label(right, text="🎨", bg=c["topbar"], fg="white", font=FONT_EMOJI_MD, cursor="hand2")
        lbl_designer.pack(side="right", padx=8); lbl_designer.bind("<Button-1>", lambda e: self._open_print_designer())

        lbl_help = tk.Label(right, text="❓", bg=c["topbar"], fg="white", font=FONT_EMOJI_MD, cursor="hand2")
        lbl_help.pack(side="right", padx=8); lbl_help.bind("<Button-1>", lambda e: _open_help())

        # شريط البحث
        center = tk.Frame(bar, bg=c["topbar"])
        center.pack(side="left", fill="x", expand=True, padx=20)
        search = tk.Frame(center, bg="#FFFFFF", height=36)
        search.pack(fill="x", pady=12); search.pack_propagate(False)
        tk.Label(search, text="🔍", bg="#FFFFFF", fg="#8B8B8B", font=FONT_EMOJI_SM).pack(side="left", padx=(10, 5))
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(search, textvariable=self.search_var, bd=0, bg="#FFFFFF", fg="#4C4C4C", font=FONT_UI)
        self.search_entry.pack(side="left", fill="both", expand=True, padx=5)
        self.search_entry.bind("<Return>", self._perform_global_search)

    def _build_body(self):
        self.body = tk.Frame(self, bg=COLORS["bg"])
        self.body.pack(fill="both", expand=True)
        
        # Sidebar
        self.sidebar = tk.Frame(self.body, bg=COLORS["sidebar"], width=190, highlightbackground=COLORS["border"], highlightthickness=1)
        self.sidebar.pack(side="right", fill="y")
        self.sidebar.pack_propagate(False)

        menu_items = [
            ("🏠", "الرئيسية", self.show_home, True),
            ("💰", "المبيعات", self._load_sales, False),
            ("💲", "قوائم الأسعار", self._load_pricelists, False),
            ("🛒", "المشتريات", self._load_purchases, False),
            ("🏬", "المخازن", self._load_inventory, False),
            ("🔖", "السيريالات", self._load_serials, False),
            ("👥", "الشركاء", self._load_partners, False),
            ("🤝", "المساهمين", self._load_shareholders, False),
            ("🏭", "الإنتاج", self._load_production, False),
            ("📅", "التخطيط الإنتاجي", self._load_mrp_planning, False),
            ("📊", "المحاسبة", self._load_accounting, False),
            ("📈", "مراكز التكلفة", self._load_analytic, False),
            ("🏦", "الخزينة والبنوك", self._load_treasury, False),
            ("🏗️", "الأصول الثابتة", self._load_fixed_assets, False),
            ("👥", "المستخدمين", self._load_users, False),
            ("👥", "الموظفين", self._load_hr, False),
            ("🔧", "الصيانة", self._load_maintenance, False),
            ("📊", "التقارير", self._load_reports, False),
            ("⚙️", "الإعدادات", self._load_settings, False),
        ]

        self.menu_buttons = {}
        for icon, label, cmd, active in menu_items:
            btn = self._sidebar_btn(self.sidebar, icon, label, active, cmd)
            self.menu_buttons[label] = btn

        # Main Content Area (Scrollable)
        self.main_canvas = tk.Canvas(self.body, bg=COLORS["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(self.body, orient="vertical", command=self.main_canvas.yview)
        self.main_canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")
        self.main_canvas.pack(side="left", fill="both", expand=True)

        self.main_frame = tk.Frame(self.main_canvas, bg=COLORS["bg"])
        self.canvas_window = self.main_canvas.create_window((0, 0), window=self.main_frame, anchor="nw")
        self.main_frame.bind("<Configure>", lambda e: self.main_canvas.configure(scrollregion=self.main_canvas.bbox("all")))
        # v9.0 FIX: make main_frame expand to canvas width
        self.main_canvas.bind("<Configure>",
            lambda e: self.main_canvas.itemconfigure(
                self.canvas_window, width=e.width))

    def _sidebar_btn(self, parent, icon, label, active, cmd):
        bg = COLORS["sidebar_active"] if active else COLORS["sidebar"]
        fg = COLORS["primary"] if active else "#4C4C4C"

        item = tk.Frame(parent, bg=bg, height=34, cursor="hand2")
        item.pack(fill="x", padx=5, pady=1)
        item.pack_propagate(False)

        indicator = tk.Frame(item, bg=COLORS["primary"], width=3)
        if active: indicator.pack(side="right", fill="y")

        lbl_icon = tk.Label(item, text=icon, bg=bg, fg=fg, font=("Segoe UI Emoji", 11), width=3)
        lbl_icon.pack(side="right", padx=5)
        lbl_text = tk.Label(item, text=label, bg=bg, fg=fg, font=("Segoe UI", 9, "bold" if active else "normal"), anchor="e")
        lbl_text.pack(side="right", fill="x", expand=True, padx=(0, 8))

        def _click(e):
            # 1. فحص الصلاحيات قبل فتح الشاشة
            from tkinter import messagebox
            import json
            from core.db import get_conn

            user = getattr(self, 'current_user', None)
            module_key = None

            if "المبيعات" in label: module_key = "sales"
            elif "المشتريات" in label: module_key = "purchases"
            elif "المخازن" in label: module_key = "inventory"
            elif "السيريالات" in label: module_key = "serials"
            elif "الشركاء" in label: module_key = "partners"
            elif "المساهمين" in label: module_key = "shareholders"
            elif "مراكز التكلفة" in label: module_key = "analytic"
            elif "التخطيط الإنتاجي" in label: module_key = "mrp_planning"
            elif "الإنتاج" in label: module_key = "production"
            elif "المحاسبة" in label: module_key = "accounting"
            elif "الخزينة" in label: module_key = "treasury"
            elif "الأصول الثابتة" in label: module_key = "fixed_assets"
            elif "الموظفين" in label: module_key = "hr"
            elif "الصيانة" in label: module_key = "maintenance"
            elif "التقارير" in label: module_key = "reports"
            elif "الإعدادات" in label: module_key = "settings"
            elif "المستخدمين" in label: module_key = "users"

            if user and user.get("username") == "admin":
                pass  # admin يرى كل شيء
            elif user and module_key:
                # محاولة قراءة الصلاحيات من current_user أولاً
                perms_json = user.get("permissions_json")
                perms = {}
                if perms_json:
                    try:
                        perms = json.loads(perms_json)
                    except Exception:
                        perms = {}
                
                # إذا لم توجد صلاحيات في current_user، نقرأها من DB
                if not perms:
                    try:
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT permissions_json FROM users WHERE id=?", (user.get("id", 0),))
                        row = cur.fetchone()
                        conn.close()
                        if row and row["permissions_json"]:
                            perms = json.loads(row["permissions_json"])
                    except Exception:
                        pass
                
                # فحص الصلاحيات: يدعم المفاتيح الرئيسية والفرعية
                has_access = perms.get(module_key, 0) == 1
                if not has_access:
                    for key, val in perms.items():
                        if key.startswith(f"{module_key}_") and val == 1:
                            has_access = True
                            break

                if not has_access:
                    messagebox.showwarning("ممنوع", "ليس لديك صلاحية للوصول إلى هذه الشاشة.", parent=self)
                    return  # اخرج من الدالة ولا تفتح الشاشة

            # 2. إزالة التفعيل من كل الأزرار (الكود الأصلي)
            for lbl, b in self.menu_buttons.items():
                b["frame"].configure(bg=COLORS["sidebar"])
                b["icon"].configure(bg=COLORS["sidebar"], fg="#4C4C4C")
                b["text"].configure(bg=COLORS["sidebar"], fg="#4C4C4C", font=("Segoe UI", 10, "normal"))
                b["indicator"].pack_forget()

            # 3. تفعيل الزر الحالي (الكود الأصلي)
            item.configure(bg=COLORS["sidebar_active"])
            lbl_icon.configure(bg=COLORS["sidebar_active"], fg=COLORS["primary"])
            lbl_text.configure(bg=COLORS["sidebar_active"], fg=COLORS["primary"], font=("Segoe UI", 10, "bold"))
            indicator.pack(side="right", fill="y")

            # 4. استدعاء الدالة التي تفتح الشاشة (الكود الأصلي)
            cmd()

        item.bind("<Button-1>", _click)
        lbl_icon.bind("<Button-1>", _click)
        lbl_text.bind("<Button-1>", _click)

        def _h(e):
            if item.cget("bg") != COLORS["sidebar_active"]:
                item.configure(bg=COLORS["sidebar_hover"])
                lbl_icon.configure(bg=COLORS["sidebar_hover"])
                lbl_text.configure(bg=COLORS["sidebar_hover"])
        def _l(e):
            if item.cget("bg") != COLORS["sidebar_active"]:
                item.configure(bg=COLORS["sidebar"])
                lbl_icon.configure(bg=COLORS["sidebar"])
                lbl_text.configure(bg=COLORS["sidebar"])

        item.bind("<Enter>", _h); item.bind("<Leave>", _l)
        lbl_icon.bind("<Enter>", _h); lbl_icon.bind("<Leave>", _l)
        lbl_text.bind("<Enter>", _h); lbl_text.bind("<Leave>", _l)

        return {"frame": item, "icon": lbl_icon, "text": lbl_text, "indicator": indicator}

    # ============================================================
    # ROUTING (فتح الموديولات)
    # ============================================================
    def _clear_main(self):
        for w in self.main_frame.winfo_children():
            w.destroy()
        self.main_canvas.yview_moveto(0)

    def clear_content(self):
        """v9.1: Alias for _clear_main (used by Reports module)"""
        self._clear_main()

    def _perform_global_search(self, event=None):
        query = self.search_var.get().strip()
        if not query: return
            
        self._clear_main()
        c = COLORS
        
        hdr = tk.Frame(self.main_frame, bg=c["bg"])
        hdr.pack(fill="x", padx=25, pady=(20, 10))
        tk.Label(hdr, text=f"🔍 نتائج البحث عن: {query}", bg=c["bg"], fg=c["primary"], font=FONT_H1).pack(side="right")
        
        cols = ("النوع", "الكود", "الاسم / البيان", "تفاصيل إضافية")
        tree_frame = tk.Frame(self.main_frame, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=25, pady=10)
        
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="white", rowheight=26)
        style.configure("Treeview.Heading", background=c["primary"], foreground="white", font=("Arial", 10, "bold"))
        
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings")
        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=200, anchor="center")
        
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True, side="right")
        
        conn = get_conn()
        cur = conn.cursor()
        like_q = f"%{query}%"
        
        cur.execute("SELECT code, name, type, phone FROM partners WHERE company_id=? AND is_deleted=0 AND (name LIKE ? OR code LIKE ? OR phone LIKE ?)", (self.current_company_id, like_q, like_q, like_q))
        for r in cur.fetchall():
            type_ar = {"customer": "عميل", "supplier": "مورد", "both": "عميل/مورد", "sales_rep": "مندوب"}.get(r["type"], r["type"])
            tree.insert("", "end", values=(type_ar, r["code"], r["name"], f"هاتف: {r['phone'] or '-'}"))
            
        cur.execute("SELECT code, name, barcode, price FROM items WHERE company_id=? AND is_deleted=0 AND (name LIKE ? OR code LIKE ? OR barcode LIKE ?)", (self.current_company_id, like_q, like_q, like_q))
        for r in cur.fetchall():
            tree.insert("", "end", values=("صنف", r["code"], r["name"], f"باركود: {r['barcode'] or '-'} | سعر: {r['price']}"))
            
        cur.execute("SELECT invoice_no, invoice_date, total_after_tax FROM sales_invoices WHERE company_id=? AND is_deleted=0 AND invoice_no LIKE ?", (self.current_company_id, like_q))
        for r in cur.fetchall():
            tree.insert("", "end", values=("فاتورة بيع", r["invoice_no"], f"بتاريخ {r['invoice_date']}", f"الإجمالي: {r['total_after_tax']}"))
            
        cur.execute("SELECT invoice_no, invoice_date, total_amount FROM purchase_invoices WHERE company_id=? AND is_deleted=0 AND invoice_no LIKE ?", (self.current_company_id, like_q))
        for r in cur.fetchall():
            tree.insert("", "end", values=("فاتورة شراء", r["invoice_no"], f"بتاريخ {r['invoice_date']}", f"الإجمالي: {r['total_amount']}"))
        conn.close()

    def show_home(self):
        self._clear_main()
        self._build_dashboard()
        self._load_data()

    def _load_sales(self):
        self._clear_main()
        try:
            from modules.sales import SalesModule
            SalesModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المبيعات:\n{e}")

    def _load_pricelists(self):
        self._clear_main()
        try:
            from modules.pricelists import PricelistsModule
            PricelistsModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح قوائم الأسعار:\n{e}")

    def _load_purchases(self):
        self._clear_main()
        try:
            from modules.purchases import PurchaseInvoicesModule
            PurchaseInvoicesModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المشتريات:\n{e}")

    def _load_inventory(self):
        self._clear_main()
        try:
            from modules.inventory import InventoryModule
            InventoryModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المخازن:\n{e}")

    def _load_serials(self):
        self._clear_main()
        try:
            from modules.item_serials import ItemSerialsModule
            ItemSerialsModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح السيريالات:\n{e}")

    def _load_stock_report(self):
        self._clear_main()
        try:
            from modules.stock_by_warehouse import StockByWarehouseModule
            StockByWarehouseModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح تقرير الأرصدة:\n{e}")

    def _load_advanced_inventory(self):
        self._clear_main()
        try:
            from modules.inventory_advanced import AdvancedInventoryModule
            AdvancedInventoryModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المخازن المتقدمة:\n{e}")

    def _load_transfers(self):
        self._clear_main()
        try:
            from modules.inventory_advanced import AdvancedInventoryModule
            # نفتح التاب المخصص للتحويلات
            mod = AdvancedInventoryModule(self)
            mod.show(parent=self.main_frame)
            # اختيار التاب الأول (تحويلات)
            if hasattr(mod, "notebook"):
                mod.notebook.select(0)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح تحويلات المخازن:\n{e}")

    def _load_adjustments(self):
        self._clear_main()
        try:
            from modules.inventory_advanced import AdvancedInventoryModule
            mod = AdvancedInventoryModule(self)
            mod.show(parent=self.main_frame)
            # اختيار التاب الثاني (تسويات)
            if hasattr(mod, "notebook"):
                mod.notebook.select(1)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح تسويات المخزون:\n{e}")

    def _load_items(self):
        self._clear_main()
        try:
            from modules.items import ItemsModule
            ItemsModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الأصناف:\n{e}")

    def _load_production_odoo(self):
        self._clear_main()
        try:
            from modules.production_odoo import ProductionOdooModule
            ProductionOdooModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الإنتاج (Odoo):\n{e}")

    
    def _load_partners(self):
        self._clear_main()
        try:
            from modules.partners import PartnersModule
            PartnersModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الشركاء:\n{e}", parent=self)

    def _load_shareholders(self):
        self._clear_main()
        try:
            from modules.shareholders import ShareholdersModule
            ShareholdersModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المساهمين:\n{e}")

    def _load_production(self):
        self._clear_main()
        try:
            from modules.production import ProductionModule
            ProductionModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الإنتاج:\n{e}")

    def _load_mrp_planning(self):
        self._clear_main()
        try:
            from modules.mrp_planning import MRPPlanningModule
            MRPPlanningModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح التخطيط الإنتاجي:\n{e}")

    def _load_accounting(self):
        self._clear_main()
        try:
            from modules.accounting import AccountingModule
            AccountingModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المحاسبة:\n{e}")

    def _load_analytic(self):
        self._clear_main()
        try:
            from modules.analytic_accounting import AnalyticAccountingModule
            AnalyticAccountingModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح مراكز التكلفة:\n{e}")

    def _load_treasury(self):
        self._clear_main()
        try:
            from modules.treasury import TreasuryModule
            TreasuryModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الخزينة:\n{e}")

    def _load_fixed_assets(self):
        self._clear_main()
        try:
            from modules.fixed_assets import FixedAssetsModule
            FixedAssetsModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الأصول الثابتة:\n{e}")

    def _load_users(self):
        self._clear_main()
        try:
            from modules.users import UsersModule
            UsersModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المستخدمين:\n{e}", parent=self)

    def _load_hr(self):
        self._clear_main()
        try:
            from modules.employees import HRModule
            HRModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الموظفين:\n{e}")

    def _load_maintenance(self):
        self._clear_main()
        try:
            from modules.maintenance import MaintenanceModule
            MaintenanceModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الصيانة:\n{e}", parent=self)

    def _load_reports(self):
        self._clear_main()
        try:
            from modules.reports import ReportsModule
            ReportsModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح التقارير:\n{e}")
            # داخل كلاس MainApp في app.py، أضف هذه الدالة:
    def _open_print_designer(self):
        try:
            from modules.print_designer import ReportDesignerModule
            ReportDesignerModule(self)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المصمم:\n{e}", parent=self)
    def _load_settings(self):
        self._clear_main()
        try:
            from modules.settings import SettingsModule
            SettingsModule(self).show(parent=self.main_frame)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الإعدادات:\n{e}")

    # ============================================================
    # DASHBOARD BUILD (كما هو)
    # ============================================================
    def _build_dashboard(self):
        hdr = tk.Frame(self.main_frame, bg=COLORS["bg"])
        hdr.pack(fill="x", padx=25, pady=(20, 10))
        tk.Label(hdr, text="لوحة التحكم", bg=COLORS["bg"], fg=COLORS["text"], font=FONT_H1).pack(side="right")
        tk.Label(hdr, text=f"اليوم: {datetime.now().strftime('%Y-%m-%d')}", bg=COLORS["bg"], fg=COLORS["text_muted"], font=FONT_UI).pack(side="left")

        grid = tk.Frame(self.main_frame, bg=COLORS["bg"])
        grid.pack(fill="x", padx=25, pady=10)
        for i in range(4): grid.columnconfigure(i, weight=1, uniform="kpi")

        kpis = [
            ("المبيعات", "0.00", "EGP", COLORS["success"], "+12%"),
            ("المشتريات", "0.00", "EGP", COLORS["info"], "-3%"),
            ("النقدية", "0.00", "EGP", COLORS["warning"], "+8%"),
            ("العملاء", "0", "", "#875A7B", "+5"),
            ("الموردين", "0", "", "#5B8FF9", "+2"),
            ("الأصناف", "0", "", "#5AD8A6", "+15"),
            ("أوامر إنتاج", "0", "", "#F6BD16", "قيد التنفيذ"),
            ("تنبيهات", "0", "", COLORS["danger"], "تحتاج مراجعة"),
        ]

        self.kpi_widgets = []
        for idx, (label, val, unit, color, delta) in enumerate(kpis):
            card = self._make_kpi_card(grid, label, val, unit, color, delta)
            card.grid(row=idx//4, column=idx%4, padx=6, pady=6, sticky="nsew")
            self.kpi_widgets.append(card)

        row2 = tk.Frame(self.main_frame, bg=COLORS["bg"])
        row2.pack(fill="x", padx=25, pady=15)
        row2.columnconfigure(0, weight=3); row2.columnconfigure(1, weight=2)

        chart_card = tk.Frame(row2, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1, height=300)
        chart_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        chart_card.pack_propagate(False)
        tk.Label(chart_card, text="📈 حركة المبيعات", bg=COLORS["card"], fg=COLORS["text"], font=FONT_H2, anchor="e").pack(fill="x", padx=15, pady=(12, 4))
        
        self.chart_canvas = tk.Canvas(chart_card, bg=COLORS["card"], highlightthickness=0)
        self.chart_canvas.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.chart_canvas.bind("<Configure>", self._draw_chart)

        alerts_card = tk.Frame(row2, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1, height=300)
        alerts_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        alerts_card.pack_propagate(False)
        tk.Label(alerts_card, text="⚠️ تنبيهات هامة", bg=COLORS["card"], fg=COLORS["text"], font=FONT_H2, anchor="e").pack(fill="x", padx=15, pady=(12, 8))
        
        alerts = [("🔴", "فاتورة متأخرة"), ("🟠", "مخزون منخفض"), ("🟠", "شيك مستحق"), ("🟡", "أوامر إنتاج معلقة")]
        for icon, text in alerts:
            f = tk.Frame(alerts_card, bg=COLORS["card"], height=42)
            f.pack(fill="x", padx=12, pady=2); f.pack_propagate(False)
            tk.Label(f, text=icon, bg=COLORS["card"], font=FONT_EMOJI_SM).pack(side="right", padx=5)
            tk.Label(f, text=text, bg=COLORS["card"], fg=COLORS["text"], font=FONT_SMALL, anchor="e").pack(side="right", fill="x", expand=True)

    def _make_kpi_card(self, parent, label, value, unit, color, delta):
        card = tk.Frame(parent, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1, height=125)
        card.pack_propagate(False)

        top = tk.Frame(card, bg=COLORS["card"], height=22)
        top.pack(fill="x", padx=12, pady=(10, 0)); top.pack_propagate(False)
        tk.Label(top, text=label, bg=COLORS["card"], fg=COLORS["text_muted"], font=FONT_KPI_LABEL, anchor="e").pack(side="right", fill="x", expand=True)
        
        delta_color = COLORS["success"] if delta.startswith("+") else (COLORS["danger"] if delta.startswith("-") else COLORS["info"])
        tk.Label(top, text=delta, bg=delta_color, fg="white", font=("Segoe UI", 7, "bold"), padx=5, pady=1).pack(side="left")

        val_box = tk.Frame(card, bg=COLORS["card"], height=42)
        val_box.pack(fill="x", padx=12, pady=(4, 0)); val_box.pack_propagate(False)
        
        lbl_val = tk.Label(val_box, text=value, bg=COLORS["card"], fg=color, font=FONT_KPI_VAL, anchor="e")
        lbl_val.pack(side="right")
        if unit: tk.Label(val_box, text=unit, bg=COLORS["card"], fg=COLORS["text_muted"], font=FONT_KPI_UNIT).pack(side="right", padx=(0, 4), pady=(6, 0))

        tk.Frame(card, bg=color, height=3).pack(fill="x", side="bottom")
        card.val_label = lbl_val
        return card

    def _draw_chart(self, event=None):
        cv = self.chart_canvas
        cv.delete("all"); cv.update_idletasks()
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 50 or h < 50: return
        
        vals = [80, 120, 95, 150, 130, 175]
        max_v = 200.0
        pad_x, pad_y = 40, 20
        cw, ch = w - pad_x*2, h - pad_y*2
        
        for i in range(5):
            y = pad_y + i * (ch/4)
            cv.create_line(pad_x, y, w-pad_x, y, fill="#EEEEEE", dash=(2, 4))
            
        pts = []
        for i, v in enumerate(vals):
            x = pad_x + (i / (len(vals)-1)) * cw
            y = pad_y + ch - (v / max_v) * ch
            pts.extend([x, y])
            
        cv.create_line(*pts, fill=COLORS["primary"], width=3, smooth=True)

    def _load_data(self):
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("SELECT COALESCE(SUM(total_after_tax),0) FROM sales_invoices WHERE company_id=? AND status='posted' AND is_deleted=0", (self.current_company_id,))
            self.kpi_widgets[0].val_label.config(text=f"{cur.fetchone()[0]:,.2f}")
            
            cur.execute("SELECT COALESCE(SUM(total_amount),0) FROM purchase_invoices WHERE company_id=? AND status='posted' AND is_deleted=0", (self.current_company_id,))
            self.kpi_widgets[1].val_label.config(text=f"{cur.fetchone()[0]:,.2f}")
            
            # النقدية = الرصيد الفعلي من القيود المحاسبية (حسابات الخزينة والبنوك)
            cur.execute("""
                SELECT COALESCE(SUM(jl.debit - jl.credit), 0) AS total
                FROM journal_lines jl
                JOIN journal_entries je ON jl.entry_id = je.id
                JOIN chart_of_accounts coa ON jl.account_id = coa.id
                WHERE je.company_id = ?
                  AND je.status = 'posted'
                  AND (coa.code LIKE '101%' OR coa.code LIKE '102%')
            """, (self.current_company_id,))
            cash_balance = cur.fetchone()["total"] or 0
            self.kpi_widgets[2].val_label.config(text=f"{cash_balance:,.2f}")
            
            cur.execute("SELECT COUNT(*) FROM partners WHERE company_id=? AND type IN ('customer','both') AND is_deleted=0", (self.current_company_id,))
            self.kpi_widgets[3].val_label.config(text=str(cur.fetchone()[0]))
            
            cur.execute("SELECT COUNT(*) FROM partners WHERE company_id=? AND type IN ('supplier','both') AND is_deleted=0", (self.current_company_id,))
            self.kpi_widgets[4].val_label.config(text=str(cur.fetchone()[0]))
            
            cur.execute("SELECT COUNT(*) FROM items WHERE company_id=? AND is_deleted=0", (self.current_company_id,))
            self.kpi_widgets[5].val_label.config(text=str(cur.fetchone()[0]))
        except Exception:
            pass
        finally:
            conn.close()