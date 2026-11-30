# -*- coding: utf-8 -*-
"""
Factory v3 — Customers Module (Rebuild v3.0)
==============================================
- List + Form + Banks tab + Categories tab + Sales Rep tab
- كامل 100% (كل الـ 47 حقل من partners)
- يستخدم partners type IN ('customer', 'both')
- Author: Factory v3 Team
- Date: 2026-10-23
- Version: 3.0
"""
import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, make_label,
    setup_dynamic_window, bind_windows_shortcuts,
    make_searchable_combobox, attach_standard_events,
    generate_code_safe, build_standard_screen,
)


# ============================================================
# CONSTANTS
# ============================================================
COMMISSION_LABELS = {
    "none": "بدون عمولة",
    "percentage": "نسبة %",
    "per_item": "ثابت للصنف",
}


# ============================================================
# MAIN MODULE (List)
# ============================================================
class CustomersModule:
    """شاشة العملاء الرئيسية"""

    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)
        self.tree = None
        self.search_var = None
        self.status_label = None
        self._all_rows = []

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        screen = build_standard_screen(
            parent,
            title="👥 العملاء",
            refresh_cb=self._refresh,
            add_cb=self._add,
            edit_cb=self._edit,
            delete_cb=self._delete,
            print_cb=self._export_csv,
            search_cb=self._on_search,
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الكود", "الاسم", "الهاتف", "الإيميل",
            "المندوب", "حد الائتمان", "الرصيد", "نشط"
        )
        widths = [50, 100, 220, 110, 180, 130, 100, 100, 60]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(screen["tree_frame"], orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit,
            delete_cb=self._delete,
            refresh_cb=self._refresh,
            add_cb=self._add,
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
            SELECT p.id, p.code, p.name, p.phone, p.email,
                   p.credit_limit, p.balance, p.is_active,
                   sr.name AS sales_rep_name
            FROM partners p
            LEFT JOIN partners sr ON p.sales_rep_id = sr.id
            WHERE p.company_id=? AND p.is_deleted=0 AND p.type IN ('customer', 'both')
            ORDER BY p.code
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        self._render(self._all_rows)

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"] or "",
                row["phone"] or "", row["email"] or "",
                row["sales_rep_name"] or "-",
                f"{row['credit_limit'] or 0:,.2f}",
                f"{row['balance'] or 0:,.2f}",
                "✓" if row["is_active"] else "✗",
            ))
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(rows)} عميل")

    def _on_search(self, value):
        if not value:
            self._render(self._all_rows)
            return
        v = value.strip().lower()
        filtered = [
            r for r in self._all_rows
            if v in str(r["code"]).lower()
            or v in str(r["name"]).lower()
            or v in str(r["phone"] or "").lower()
            or v in str(r["email"] or "").lower()
            or v in str(r["sales_rep_name"] or "").lower()
        ]
        self._render(filtered)

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        CustomerDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر عميلاً أولاً", parent=self.app)
            return
        CustomerDialog(self.app, self.company_id, self._refresh, partner_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر عميلاً أولاً", parent=self.app)
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT name, balance FROM partners WHERE id=?", (iid,))
        row = cur.fetchone()
        if not row:
            conn.close()
            messagebox.showerror("خطأ", "العميل غير موجود", parent=self.app)
            return
        if abs(float(row["balance"] or 0)) > 0.01:
            conn.close()
            messagebox.showwarning(
                "تنبيه",
                f"لا يمكن حذف عميل عليه رصيد ({row['balance']:,.2f})\n"
                "سوّي التحصيل أولاً",
                parent=self.app,
            )
            return
        if not messagebox.askyesno(
            "تأكيد", f"حذف العميل {row['name']}؟\n(حذف منطقي)", parent=self.app
        ):
            conn.close()
            return
        try:
            cur.execute(
                "UPDATE partners SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE id=?",
                (iid,),
            )
            conn.commit()
            conn.close()
            self._refresh()
            messagebox.showinfo("تم", "تم حذف العميل", parent=self.app)
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self.app)

    def _export_csv(self):
        if not self._all_rows:
            messagebox.showinfo("تنبيه", "لا توجد بيانات للتصدير", parent=self.app)
            return
        path = filedialog.asksaveasfilename(
            title="حفظ CSV",
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv"), ("All", "*.*")],
            initialfile=f"customers_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "ID", "الكود", "الاسم", "الهاتف", "الإيميل",
                    "المندوب", "حد الائتمان", "الرصيد", "نشط",
                ])
                for r in self._all_rows:
                    writer.writerow([
                        r["id"], r["code"], r["name"], r["phone"] or "",
                        r["email"] or "", r["sales_rep_name"] or "",
                        r["credit_limit"] or 0, r["balance"] or 0,
                        "نعم" if r["is_active"] else "لا",
                    ])
            messagebox.showinfo("تم", f"تم التصدير إلى:\n{path}", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# CUSTOMER DIALOG (Tabbed: Basic + Sales Rep + Banks + Categories)
# ============================================================
class CustomerDialog(tk.Toplevel):
    """نافذة إضافة/تعديل عميل — 4 تابات"""

    def __init__(self, app, company_id, on_save, partner_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.partner_id = partner_id

        c = get_colors()
        setup_dynamic_window(
            self,
            "تعديل عميل" if partner_id else "عميل جديد",
            min_width=1000, min_height=750,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._account_map = {}
        self._term_map = {}
        self._city_map = {}
        self._country_map = {}
        self._rep_map = {}
        self._bank_data = []
        self._category_ids = set()

        self._build(c)
        self._load_lookups()

        if partner_id:
            self._load_partner(partner_id)
        else:
            self._init_new()

    # ========================================================
    # BUILD
    # ========================================================
    def _build(self, c):
        # Bottom buttons
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10)
        btn_frame.pack_propagate(False)
        make_button(btn_frame, "💾 حفظ", self._save, "success", 18).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        # Notebook
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        self.tab_basic = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_basic, text="📋 البيانات الأساسية")
        self._build_basic_tab(c)

        self.tab_rep = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_rep, text="🧑‍💼 المندوب والعمولة")
        self._build_rep_tab(c)

        self.tab_banks = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_banks, text="🏦 البنوك")
        self._build_banks_tab(c)

        self.tab_categories = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_categories, text="🏷️ الفئات")
        self._build_categories_tab(c)

    # ========================================================
    # BASIC TAB
    # ========================================================
    def _build_basic_tab(self, c):
        canvas_frame = tk.Frame(self.tab_basic, bg=c["bg"])
        canvas_frame.pack(fill="both", expand=True)

        canvas = tk.Canvas(canvas_frame, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=c["bg"])
        inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        f = inner
        r = 0

        # Section 1: بيانات أساسية
        tk.Label(f, text="📋 البيانات الأساسية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8)
        r += 1

        # Code + Type
        tk.Label(f, text="الكود:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25, state="readonly").grid(
            row=r, column=1, sticky="w", padx=8, pady=4)

        tk.Label(f, text="النوع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.type_var = tk.StringVar(value="customer")
        type_frame = tk.Frame(f, bg=c["bg"])
        type_frame.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        tk.Radiobutton(type_frame, text="عميل فقط", variable=self.type_var, value="customer", bg=c["bg"]).pack(side="right", padx=5)
        tk.Radiobutton(type_frame, text="عميل ومورد", variable=self.type_var, value="both", bg=c["bg"]).pack(side="right", padx=5)
        r += 1

        # Name
        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_var, width=60)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Name EN
        tk.Label(f, text="الاسم (EN):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.name_en_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_en_var, width=60)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Section 2: الاتصال
        tk.Label(f, text="📞 الاتصال", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8)
        r += 1

        # Phone 1 + 2
        tk.Label(f, text="الهاتف 1:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.phone_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.phone_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="الهاتف 2:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.phone2_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.phone2_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Email + Fax
        tk.Label(f, text="الإيميل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.email_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.email_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="الفاكس:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.fax_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.fax_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Contact + Website
        tk.Label(f, text="المسئول:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.contact_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.contact_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="الموقع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.website_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.website_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Section 3: العنوان
        tk.Label(f, text="📍 العنوان", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8)
        r += 1

        tk.Label(f, text="العنوان:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.address_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.address_var, width=60)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Street + City
        tk.Label(f, text="الشارع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.street_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.street_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="المدينة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.city_var = tk.StringVar()
        self.city_combo = ttk.Combobox(f, textvariable=self.city_var, width=20)
        self.city_combo.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        r += 1

        # State + Country
        tk.Label(f, text="المحافظة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.state_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.state_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="الدولة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.country_var = tk.StringVar()
        self.country_combo = ttk.Combobox(f, textvariable=self.country_var, width=20, state="readonly")
        self.country_combo.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        r += 1

        # ZIP
        tk.Label(f, text="الرمز البريدي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.zip_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.zip_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Section 4: البيانات القانونية
        tk.Label(f, text="📋 البيانات القانونية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8)
        r += 1

        tk.Label(f, text="الرقم الضريبي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.tax_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.tax_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="السجل التجاري:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.cr_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.cr_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="الرقم القومي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.national_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.national_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Section 5: المحاسبة
        tk.Label(f, text="💰 المحاسبة والمالية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8)
        r += 1

        tk.Label(f, text="الحساب المحاسبي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.account_var = tk.StringVar()
        self.account_combo = ttk.Combobox(f, textvariable=self.account_var, width=28, state="readonly")
        self.account_combo.grid(row=r, column=1, sticky="w", padx=8, pady=4)

        tk.Label(f, text="شرط الدفع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.term_var = tk.StringVar()
        self.term_combo = ttk.Combobox(f, textvariable=self.term_var, width=22, state="readonly")
        self.term_combo.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        r += 1

        tk.Label(f, text="العملة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.currency_var = tk.StringVar(value="EGP")
        ttk.Combobox(f, textvariable=self.currency_var, values=["EGP", "USD", "EUR"],
                     width=10, state="readonly").grid(row=r, column=1, sticky="w", padx=8, pady=4)

        tk.Label(f, text="حد الائتمان:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.credit_limit_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.credit_limit_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="مدة الائتمان (يوم):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.credit_days_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.credit_days_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="تاريخ بداية التعامل:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.start_date_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.start_date_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        # Notes + Active
        tk.Label(f, text="📝 ملاحظات", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8)
        r += 1

        self.notes_text = tk.Text(f, width=80, height=4)
        self.notes_text.grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=4)
        bind_windows_shortcuts(self.notes_text)
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(
            row=r, column=1, sticky="w", padx=8, pady=6)
        r += 1

    # ========================================================
    # SALES REP TAB
    # ========================================================
    def _build_rep_tab(self, c):
        f = tk.Frame(self.tab_rep, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=30, pady=20)

        tk.Label(f, text="🧑‍💼 المندوب والعمولة", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 14, "bold")).pack(pady=10)

        # Sales Rep
        row1 = tk.Frame(f, bg=c["bg"])
        row1.pack(fill="x", pady=10)
        tk.Label(row1, text="مندوب الشركة:", bg=c["bg"], width=20, anchor="e").pack(side="right", padx=5)
        self.rep_var = tk.StringVar()
        self.rep_combo = ttk.Combobox(row1, textvariable=self.rep_var, width=40, state="readonly")
        self.rep_combo.pack(side="right", padx=5)

        # Commission type
        row2 = tk.Frame(f, bg=c["bg"])
        row2.pack(fill="x", pady=10)
        tk.Label(row2, text="نوع العمولة:", bg=c["bg"], width=20, anchor="e").pack(side="right", padx=5)
        self.commission_type_var = tk.StringVar(value="none")
        self.commission_type_combo = ttk.Combobox(
            row2, textvariable=self.commission_type_var,
            values=list(COMMISSION_LABELS.values()),
            width=30, state="readonly",
        )
        self.commission_type_combo.pack(side="right", padx=5)
        self.commission_type_combo.bind("<<ComboboxSelected>>", lambda e: self._on_commission_change())

        # Commission rate
        row3 = tk.Frame(f, bg=c["bg"])
        row3.pack(fill="x", pady=10)
        tk.Label(row3, text="قيمة العمولة:", bg=c["bg"], width=20, anchor="e").pack(side="right", padx=5)
        self.commission_rate_var = tk.StringVar(value="0")
        self.commission_rate_entry = tk.Entry(row3, textvariable=self.commission_rate_var, width=20)
        self.commission_rate_entry.pack(side="right", padx=5)
        bind_windows_shortcuts(self.commission_rate_entry)

        tk.Label(f, text="\nملاحظة: العمولة تُحسب فقط لو النوع مش 'بدون عمولة'.\n"
                         "نسبة % = نسبة من إجمالي الفاتورة.\n"
                         "ثابت للصنف = مبلغ ثابت لكل صنف مباع.",
                 bg=c["bg"], fg=c["text_muted"], justify="right").pack(pady=20)

    def _on_commission_change(self):
        """يفعّل/يعطّل حقل القيمة حسب النوع"""
        label = self.commission_type_var.get()
        if label == COMMISSION_LABELS["none"]:
            self.commission_rate_entry.config(state="disabled")
            self.commission_rate_var.set("0")
        else:
            self.commission_rate_entry.config(state="normal")

    # ========================================================
    # BANKS TAB
    # ========================================================
    def _build_banks_tab(self, c):
        tb = tk.Frame(self.tab_banks, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "➕ إضافة بنك", self._add_bank, "success", 15).pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit_bank, "warning", 15).pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete_bank, "danger", 15).pack(side="right", padx=4)

        cols = ("#", "البنك", "رقم الحساب", "IBAN", "SWIFT", "العملة", "افتراضي")
        widths = [40, 180, 130, 130, 100, 70, 80]
        self.banks_tree = make_tree(self.tab_banks, cols, widths, 12)
        self.banks_tree.pack(fill="both", expand=True, padx=10, pady=8, side="right")
        self.banks_tree.bind("<Double-1>", lambda e: self._edit_bank())

    def _render_banks(self):
        for r in self.banks_tree.get_children():
            self.banks_tree.delete(r)
        for idx, b in enumerate(self._bank_data, 1):
            self.banks_tree.insert("", "end", iid=str(idx), values=(
                idx, b.get("bank_name", ""), b.get("account_number", ""),
                b.get("iban", ""), b.get("swift", ""), b.get("currency", "EGP"),
                "✓" if b.get("is_default") else "",
            ))

    def _add_bank(self):
        BankDialog(self, self._bank_data, on_save=self._bank_saved)

    def _edit_bank(self):
        sel = self.banks_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self._bank_data):
            BankDialog(self, self._bank_data, on_save=self._bank_saved, edit_index=idx, initial=self._bank_data[idx])

    def _delete_bank(self):
        sel = self.banks_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if not messagebox.askyesno("تأكيد", "حذف البنك؟", parent=self):
            return
        del self._bank_data[idx]
        self._render_banks()

    def _bank_saved(self, data, edit_index=None):
        if edit_index is not None:
            self._bank_data[edit_index] = data
        else:
            self._bank_data.append(data)
        self._render_banks()

    # ========================================================
    # CATEGORIES TAB
    # ========================================================
    def _build_categories_tab(self, c):
        tk.Label(
            self.tab_categories,
            text="اختر الفئات المرتبطة بالعميل:",
            bg=c["bg"], font=("Arial", 11, "bold"),
        ).pack(pady=10)

        self.cat_frame = tk.Frame(self.tab_categories, bg=c["bg"])
        self.cat_frame.pack(fill="both", expand=True, padx=20, pady=10)

        btn = tk.Frame(self.tab_categories, bg=c["bg"])
        btn.pack(pady=10)
        make_button(btn, "➕ إنشاء فئة جديدة", self._create_category, "info", 18).pack(side="right", padx=5)

        self._cat_vars = {}
        self._render_categories()

    def _render_categories(self):
        for w in self.cat_frame.winfo_children():
            w.destroy()
        self._cat_vars = {}

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT id, code, name FROM partner_categories WHERE company_id=? AND is_deleted=0 ORDER BY code",
            (self.company_id,),
        )
        cats = cur.fetchall()
        conn.close()

        if not cats:
            tk.Label(self.cat_frame, text="لا توجد فئات بعد. أضف واحدة.",
                     bg=get_colors()["bg"], fg=get_colors()["text_muted"]).pack(pady=20)
            return

        for cat in cats:
            var = tk.IntVar(value=1 if cat["id"] in self._category_ids else 0)
            cb = tk.Checkbutton(
                self.cat_frame, text=f"{cat['code']} - {cat['name']}",
                variable=var, bg=get_colors()["bg"],
                command=lambda cid=cat["id"], v=var: self._on_cat_toggle(cid, v),
            )
            cb.pack(anchor="e", pady=2)
            self._cat_vars[cat["id"]] = var

    def _on_cat_toggle(self, cat_id, var):
        if var.get():
            self._category_ids.add(cat_id)
        else:
            self._category_ids.discard(cat_id)

    def _create_category(self):
        dlg = tk.Toplevel(self)
        dlg.title("فئة جديدة")
        dlg.geometry("400x250")
        dlg.transient(self)
        dlg.grab_set()
        dlg.configure(bg=get_colors()["bg"])

        tk.Label(dlg, text="الكود:", bg=get_colors()["bg"]).pack(pady=5)
        code_var = tk.StringVar(value=generate_code_safe("partner_categories", "CAT-", self.company_id, pad=3))
        tk.Entry(dlg, textvariable=code_var, width=30, state="readonly").pack(pady=5)

        tk.Label(dlg, text="الاسم:", bg=get_colors()["bg"]).pack(pady=5)
        name_var = tk.StringVar()
        e = tk.Entry(dlg, textvariable=name_var, width=40)
        e.pack(pady=5)
        bind_windows_shortcuts(e)

        def save():
            name = name_var.get().strip()
            if not name:
                messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=dlg)
                return
            conn = get_conn()
            cur = conn.cursor()
            try:
                cur.execute("""
                    INSERT INTO partner_categories (company_id, code, name, is_active)
                    VALUES (?, ?, ?, 1)
                """, (self.company_id, code_var.get(), name))
                conn.commit()
                conn.close()
                dlg.destroy()
                self._render_categories()
            except Exception as e:
                conn.rollback()
                conn.close()
                messagebox.showerror("خطأ", str(e), parent=dlg)

        make_button(dlg, "💾 حفظ", save, "success", 15).pack(pady=15)

    # ========================================================
    # LOAD LOOKUPS
    # ========================================================
    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()

        # Accounts
        cur.execute("""
            SELECT id, code, name FROM chart_of_accounts
            WHERE company_id=? AND is_active=1 AND is_deleted=0 AND is_group=0
              AND account_type IN ('asset', 'liability')
            ORDER BY code
        """, (self.company_id,))
        self._account_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.account_combo["values"] = list(self._account_map.keys())

        # Payment terms
        cur.execute("""
            SELECT id, code, name FROM payment_terms
            WHERE company_id=? AND is_active=1 AND is_deleted=0 ORDER BY days
        """, (self.company_id,))
        self._term_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        self.term_combo["values"] = list(self._term_map.keys())

        # Countries
        cur.execute("SELECT code, name FROM countries WHERE is_active=1 ORDER BY name")
        self._country_map = {r["name"]: r["code"] for r in cur.fetchall()}
        self.country_combo["values"] = list(self._country_map.keys())

        # Cities
        cur.execute("SELECT name FROM cities WHERE is_active=1 ORDER BY name")
        self.city_combo["values"] = [r["name"] for r in cur.fetchall()]

        # Sales reps (partners type='sales_rep')
        cur.execute("""
            SELECT id, name FROM partners
            WHERE company_id=? AND type='sales_rep' AND is_active=1 AND is_deleted=0
            ORDER BY name
        """, (self.company_id,))
        self._rep_map = {r["name"]: r["id"] for r in cur.fetchall()}
        self.rep_combo["values"] = [""] + list(self._rep_map.keys())

        conn.close()

    # ========================================================
    # INIT NEW
    # ========================================================
    def _init_new(self):
        try:
            self.code_var.set(generate_code_safe("partners", "CUST-", self.company_id, pad=4))
        except Exception:
            self.code_var.set(f"CUST-{datetime.now().strftime('%Y%m%d%H%M%S')}")

        try:
            from core.accounting_engine import get_mapping
            ar_acc = get_mapping("ar_account", self.company_id)
            if ar_acc:
                for label, aid in self._account_map.items():
                    if aid == ar_acc:
                        self.account_var.set(label)
                        break
        except Exception:
            pass

        self.currency_var.set("EGP")
        self.country_var.set("مصر" if "مصر" in self._country_map else (list(self._country_map.keys())[0] if self._country_map else ""))
        self.active_var.set(1)
        self._on_commission_change()

    # ========================================================
    # LOAD PARTNER
    # ========================================================
    def _load_partner(self, partner_id):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM partners WHERE id=?", (partner_id,))
        p = cur.fetchone()
        if not p:
            conn.close()
            messagebox.showerror("خطأ", "العميل غير موجود", parent=self)
            self.destroy()
            return

        self.code_var.set(p["code"] or "")
        self.type_var.set("both" if p["type"] == "both" else "customer")
        self.name_var.set(p["name"] or "")
        self.name_en_var.set(p["name_en"] or "")
        self.phone_var.set(p["phone"] or "")
        self.phone2_var.set(p["phone2"] or "")
        self.email_var.set(p["email"] or "")
        self.fax_var.set(p["fax"] or "")
        self.contact_var.set(p["contact_person"] or "")
        self.website_var.set(p["website"] or "")
        self.address_var.set(p["address"] or "")
        self.street_var.set(p["street"] or "")
        self.city_var.set(p["city"] or "")
        self.state_var.set(p["state"] or "")
        self.zip_var.set(p["zip"] or "")
        self.tax_var.set(p["tax_number"] or "")
        self.cr_var.set(p["commercial_register"] or "")
        self.national_var.set(p["national_id"] or "")
        self.credit_limit_var.set(str(p["credit_limit"] or 0))
        self.credit_days_var.set(str(p["credit_days"] or 0))
        self.start_date_var.set(p["start_date"] or "")
        self.currency_var.set(p["currency"] or "EGP")
        self.active_var.set(int(p["is_active"] or 1))

        # Sales rep
        if p["sales_rep_id"]:
            for name, rid in self._rep_map.items():
                if rid == p["sales_rep_id"]:
                    self.rep_var.set(name)
                    break

        # Commission
        comm_type = p["commission_type"] or "none"
        comm_rate = p["commission_rate"] or 0
        # اقلب من مفتاح DB للـ label
        for key, label in COMMISSION_LABELS.items():
            if key == comm_type:
                self.commission_type_var.set(label)
                break
        self.commission_rate_var.set(str(comm_rate))
        self._on_commission_change()

        # Notes
        self.notes_text.delete("1.0", "end")
        self.notes_text.insert("1.0", p["notes"] or "")

        # Country
        if p["country_code"]:
            for name, code in self._country_map.items():
                if code == p["country_code"]:
                    self.country_var.set(name)
                    break

        # Account
        if p["account_id"]:
            for label, aid in self._account_map.items():
                if aid == p["account_id"]:
                    self.account_var.set(label)
                    break

        # Term
        if p["payment_term_id"]:
            for label, tid in self._term_map.items():
                if tid == p["payment_term_id"]:
                    self.term_var.set(label)
                    break

        # Banks
        cur.execute("""
            SELECT * FROM partner_bank_accounts
            WHERE partner_id=? AND is_deleted=0
            ORDER BY is_default DESC, id
        """, (partner_id,))
        self._bank_data = [dict(r) for r in cur.fetchall()]
        self._render_banks()

        # Categories
        cur.execute(
            "SELECT category_id FROM partner_category_assignments WHERE partner_id=?",
            (partner_id,),
        )
        self._category_ids = {r["category_id"] for r in cur.fetchall()}
        self._render_categories()

        conn.close()

    # ========================================================
    # SAVE
    # ========================================================
    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "اسم العميل مطلوب", parent=self)
            return

        try:
            credit_limit = float(self.credit_limit_var.get() or 0)
        except ValueError:
            credit_limit = 0.0
        try:
            credit_days = int(self.credit_days_var.get() or 0)
        except ValueError:
            credit_days = 0
        try:
            commission_rate = float(self.commission_rate_var.get() or 0)
        except ValueError:
            commission_rate = 0.0

        account_id = self._account_map.get(self.account_var.get())
        payment_term_id = self._term_map.get(self.term_var.get())
        country_code = self._country_map.get(self.country_var.get())
        sales_rep_id = self._rep_map.get(self.rep_var.get())

        # اقلب من label لمفتاح DB
        comm_label = self.commission_type_var.get()
        commission_type = "none"
        for key, label in COMMISSION_LABELS.items():
            if label == comm_label:
                commission_type = key
                break

        partner_type = self.type_var.get()
        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.partner_id:
                cur.execute("""
                    UPDATE partners SET
                        name=?, name_en=?, type=?,
                        phone=?, phone2=?, fax=?, email=?, website=?, contact_person=?,
                        address=?, street=?, city=?, state=?, country_code=?, zip=?,
                        tax_number=?, commercial_register=?, national_id=?,
                        account_id=?, payment_term_id=?, currency=?,
                        credit_limit=?, credit_days=?, start_date=?,
                        sales_rep_id=?, commission_type=?, commission_rate=?,
                        notes=?, is_active=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    name, self.name_en_var.get() or None, partner_type,
                    self.phone_var.get() or None, self.phone2_var.get() or None,
                    self.fax_var.get() or None, self.email_var.get() or None,
                    self.website_var.get() or None, self.contact_var.get() or None,
                    self.address_var.get() or None, self.street_var.get() or None,
                    self.city_var.get() or None, self.state_var.get() or None,
                    country_code, self.zip_var.get() or None,
                    self.tax_var.get() or None, self.cr_var.get() or None,
                    self.national_var.get() or None,
                    account_id, payment_term_id, self.currency_var.get() or "EGP",
                    credit_limit, credit_days, self.start_date_var.get() or None,
                    sales_rep_id, commission_type, commission_rate,
                    notes or None, self.active_var.get(),
                    self.partner_id,
                ))
                pid = self.partner_id
                cur.execute("DELETE FROM partner_bank_accounts WHERE partner_id=?", (pid,))
                cur.execute("DELETE FROM partner_category_assignments WHERE partner_id=?", (pid,))
            else:
                cur.execute("""
                    INSERT INTO partners
                    (company_id, code, type, name, name_en,
                     phone, phone2, fax, email, website, contact_person,
                     address, street, city, state, country_code, zip,
                     tax_number, commercial_register, national_id,
                     account_id, payment_term_id, currency,
                     credit_limit, credit_days, start_date,
                     sales_rep_id, commission_type, commission_rate,
                     notes, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.company_id, self.code_var.get(), partner_type,
                    name, self.name_en_var.get() or None,
                    self.phone_var.get() or None, self.phone2_var.get() or None,
                    self.fax_var.get() or None, self.email_var.get() or None,
                    self.website_var.get() or None, self.contact_var.get() or None,
                    self.address_var.get() or None, self.street_var.get() or None,
                    self.city_var.get() or None, self.state_var.get() or None,
                    country_code, self.zip_var.get() or None,
                    self.tax_var.get() or None, self.cr_var.get() or None,
                    self.national_var.get() or None,
                    account_id, payment_term_id, self.currency_var.get() or "EGP",
                    credit_limit, credit_days, self.start_date_var.get() or None,
                    sales_rep_id, commission_type, commission_rate,
                    notes or None, self.active_var.get(),
                ))
                pid = cur.lastrowid

            # Banks
            for b in self._bank_data:
                cur.execute("""
                    INSERT INTO partner_bank_accounts
                    (partner_id, bank_name, account_number, iban, swift,
                     branch_name, currency, is_default, is_active, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """, (
                    pid,
                    b.get("bank_name") or None, b.get("account_number") or None,
                    b.get("iban") or None, b.get("swift") or None,
                    b.get("branch_name") or None, b.get("currency") or "EGP",
                    1 if b.get("is_default") else 0,
                    b.get("notes") or None,
                ))

            # Categories
            for cat_id in self._category_ids:
                cur.execute("""
                    INSERT INTO partner_category_assignments (partner_id, category_id)
                    VALUES (?, ?)
                """, (pid, cat_id))

            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم حفظ العميل بنجاح", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", f"تعذر الحفظ:\n{e}", parent=self)


# ============================================================
# BANK DIALOG (small)
# ============================================================
class BankDialog(tk.Toplevel):
    """نافذة إضافة/تعديل بنك"""

    def __init__(self, parent, data_list, on_save, edit_index=None, initial=None):
        super().__init__(parent)
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        self.title("تعديل بنك" if edit_index is not None else "بنك جديد")
        self.geometry("500x500")
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        fields = [
            ("bank_name", "اسم البنك"),
            ("account_number", "رقم الحساب"),
            ("iban", "IBAN"),
            ("swift", "SWIFT"),
            ("branch_name", "الفرع"),
        ]

        self.vars = {}
        for i, (key, label) in enumerate(fields):
            tk.Label(self, text=f"{label}:", bg=c["bg"]).grid(row=i, column=0, sticky="e", padx=10, pady=6)
            v = tk.StringVar(value=str(self.initial.get(key, "") or ""))
            self.vars[key] = v
            e = tk.Entry(self, textvariable=v, width=35)
            e.grid(row=i, column=1, sticky="w", padx=10, pady=6)
            bind_windows_shortcuts(e)

        tk.Label(self, text="العملة:", bg=c["bg"]).grid(row=5, column=0, sticky="e", padx=10, pady=6)
        self.currency_var = tk.StringVar(value=self.initial.get("currency", "EGP"))
        ttk.Combobox(self, textvariable=self.currency_var, values=["EGP", "USD", "EUR"],
                     width=12, state="readonly").grid(row=5, column=1, sticky="w", padx=10, pady=6)

        self.default_var = tk.IntVar(value=int(self.initial.get("is_default", 0)))
        tk.Checkbutton(self, text="افتراضي", variable=self.default_var, bg=c["bg"]).grid(
            row=6, column=1, sticky="w", padx=10, pady=6)

        tk.Label(self, text="ملاحظات:", bg=c["bg"]).grid(row=7, column=0, sticky="ne", padx=10, pady=6)
        self.notes_text = tk.Text(self, width=35, height=3)
        self.notes_text.grid(row=7, column=1, sticky="w", padx=10, pady=6)
        self.notes_text.insert("1.0", self.initial.get("notes", "") or "")

        bf = tk.Frame(self, bg=c["bg"])
        bf.pack(side="bottom", pady=15, fill="x")
        make_button(bf, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(bf, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _save(self):
        data = {k: v.get() for k, v in self.vars.items()}
        data["currency"] = self.currency_var.get()
        data["is_default"] = self.default_var.get()
        data["notes"] = self.notes_text.get("1.0", "end").strip()
        self.on_save(data, self.edit_index)
        self.destroy()