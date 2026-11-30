# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    bind_windows_shortcuts, attach_standard_events, generate_code_safe,
    build_standard_screen
)

class PartnersModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        PartnersTab(self.app, self.company_id, parent).build()

class PartnersTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "👥 دليل الشركاء الموحد", 
            self._refresh, self._add, self._edit, self._delete, None, None, self._on_search,
            extra_buttons=[("📄 كشف حساب", self._open_ledger, "info")]
        )
        self.search_var = screen["search_var"]
        self.status_label = screen["status_label"]

        filter_frame = tk.Frame(self.parent, bg=get_colors()["bg"])
        filter_frame.pack(fill="x", padx=10, pady=(0, 5))
        
        tk.Label(filter_frame, text="تصفية حسب النوع:", bg=get_colors()["bg"]).pack(side="right", padx=5)
        self.type_filter = ttk.Combobox(filter_frame, values=["الكل", "عملاء", "موردين", "مناديب", "مساهمين"], width=15)
        self.type_filter.set("الكل")
        self.type_filter.pack(side="right", padx=5)
        self.type_filter.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        cols = ("م", "الكود", "الاسم", "النوع", "الهاتف", "الرقم الضريبي", "الرصيد", "حد الائتمان", "نشط")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 100, 200, 100, 120, 120, 100, 100, 60], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        
        conn = get_conn(); cur = conn.cursor()
        filter_val = self.type_filter.get()
        
        sql = "SELECT * FROM partners WHERE company_id=? AND is_deleted=0"
        params = [self.company_id]
        
        if filter_val == "عملاء": sql += " AND type IN ('customer', 'both')"
        elif filter_val == "موردين": sql += " AND type IN ('supplier', 'both')"
        elif filter_val == "مناديب": sql += " AND type = 'sales_rep'"
        elif filter_val == "مساهمين": sql += " AND type = 'shareholder'"
            
        sql += " ORDER BY code"
        cur.execute(sql, params)
        
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} شريك")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        type_ar = {"customer": "عميل", "supplier": "مورد", "both": "عميل ومورد", "sales_rep": "مندوب", "shareholder": "مساهم"}
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"], row["name"], type_ar.get(row["type"], row["type"]),
                row["phone"] or "-", row["tax_number"] or "-", 
                f"{row['balance'] or 0:,.2f}", f"{row['credit_limit'] or 0:,.2f}", 
                "✓" if row["is_active"] else "✗"
            ))

    def _on_search(self, value):
        if not value: self._refresh(); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["name"]).lower() or v in str(r["code"]).lower() or v in str(r["phone"] or "").lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): PartnerDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر شريكاً أولاً لتعديله", parent=self.app)
        PartnerDialog(self.app, self.company_id, self._refresh, partner_id=iid)
    def _delete(self):
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر شريكاً أولاً لحذفه", parent=self.app)
        if messagebox.askyesno("تأكيد", "حذف الشريك؟ (حذف منطقي)", parent=self.app):
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE partners SET is_deleted=1 WHERE id=?", (iid,)); conn.commit(); conn.close()
            self._refresh()
    def _open_ledger(self):
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر شريكاً أولاً لعرض كشف حسابه", parent=self.app)
        PartnerLedgerDialog(self.app, self.company_id, iid)

class PartnerLedgerDialog(tk.Toplevel):
    def __init__(self, app, company_id, partner_id):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.partner_id = partner_id

        c = get_colors()
        setup_dynamic_window(self, "كشف حساب شريك", 1100, 800)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        # جلب اسم الشريك
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT name FROM partners WHERE id=?", (partner_id,))
        row = cur.fetchone()
        self.partner_name = row["name"] if row else "شريك"
        conn.close()

        self._build(c)
        self._refresh()

    def _build(self, c):
        # Header
        header = tk.Frame(self, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text=f"📄 كشف حساب: {self.partner_name}", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        # Toolbar
        toolbar = tk.Frame(self, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="من تاريخ:", bg=c["bg"]).pack(side="right", padx=5)
        self.from_var = tk.StringVar(value="2020-01-01")
        tk.Entry(toolbar, textvariable=self.from_var, width=12).pack(side="right", padx=5)

        tk.Label(toolbar, text="إلى تاريخ:", bg=c["bg"]).pack(side="right", padx=5)
        self.to_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(toolbar, textvariable=self.to_var, width=12).pack(side="right", padx=5)

        make_button(toolbar, "🔄 عرض", self._refresh, "primary", 12).pack(side="right", padx=5)
        
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=5)

        # Tree
        tree_frame = tk.Frame(self, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("التاريخ", "رقم القيد", "النوع", "البيان", "مدين", "دائن", "الرصيد")
        widths = [100, 120, 120, 350, 110, 110, 130]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.tree.tag_configure("debit", foreground="green")
        self.tree.tag_configure("credit", foreground="red")

        # Status
        status_frame = tk.Frame(self, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom", pady=5)
        self.status_label = tk.Label(status_frame, text="", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold"), anchor="e", padx=10)
        self.status_label.pack(fill="x", pady=4)

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        from_date = self.from_var.get()
        to_date = self.to_var.get()

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT je.entry_date, je.entry_no, je.source_type, jl.debit, jl.credit, 
                   COALESCE(jl.description, je.description, '') AS desc
            FROM journal_lines jl
            JOIN journal_entries je ON jl.entry_id = je.id
            WHERE jl.partner_id = ? AND je.company_id = ? AND je.status = 'posted' AND je.is_deleted = 0
              AND je.entry_date BETWEEN ? AND ?
            ORDER BY je.entry_date, je.id
        """, (self.partner_id, self.company_id, from_date, to_date))
        rows = cur.fetchall()
        conn.close()

        total_debit = 0.0
        total_credit = 0.0
        running_balance = 0.0

        type_map = {
            "sales_invoice": "فاتورة بيع",
            "purchase_invoice": "فاتورة شراء",
            "collection": "تحصيل",
            "supplier_payment": "سداد مورد",
            "sales_return": "مرتجع بيع",
            "purchase_return": "مرتجع شراء",
            "manual": "قيد يومية",
            "opening_balance": "رصيد افتتاحي"
        }

        for row in rows:
            debit = row["debit"] or 0
            credit = row["credit"] or 0
            running_balance += (debit - credit)
            total_debit += debit
            total_credit += credit

            tag = "debit" if debit > 0 else ("credit" if credit > 0 else "")
            doc_type = type_map.get(row["source_type"], row["source_type"] or "قيد")

            self.tree.insert("", "end", values=(
                row["entry_date"],
                row["entry_no"],
                doc_type,
                row["desc"],
                f"{debit:,.2f}" if debit > 0 else "",
                f"{credit:,.2f}" if credit > 0 else "",
                f"{running_balance:,.2f}"
            ), tags=(tag,) if tag else ())

        self.status_label.config(
            text=f"إجمالي مدين: {total_debit:,.2f} | إجمالي دائن: {total_credit:,.2f} | الرصيد النهائي: {running_balance:,.2f}"
        )

    def _print(self):
        # [P02] Fixed to use show_preview and show_preview=False flag
        if not self.tree.get_children():
            return messagebox.showinfo("تنبيه", "لا توجد بيانات للطباعة", parent=self)
        try:
            from printing.report_base import export_tree_to_pdf
            from core.ui_helpers import show_preview
            pdf_path = export_tree_to_pdf(
                self.tree, f"كشف حساب - {self.partner_name}",
                "partner_ledger", self.company_id, show_preview=False
            )
            if pdf_path:
                show_preview(None, pdf_path, f"كشف حساب {self.partner_name}")
        except Exception as e:
            messagebox.showerror("خطأ", f"فشل الطباعة: {e}", parent=self)

class PartnerDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, partner_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.partner_id = partner_id
        c = get_colors()
        
        setup_dynamic_window(self, "تعديل شريك" if partner_id else "شريك جديد", 1100, 850)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._acc_map, self._term_map, self._rep_map, self._country_map = {}, {}, {}, {}
        self._bank_data = []
        self._category_ids = set()
        
        self._load_lookups()
        self._build(c)
        
        if partner_id: self._load_data(partner_id)
        else: self._init_new()

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, code, name FROM chart_of_accounts WHERE company_id=? AND is_group=0", (self.company_id,))
        self._acc_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        
        try:
            cur.execute("SELECT id, name FROM payment_terms WHERE company_id=? AND (is_deleted=0 OR is_deleted IS NULL)", (self.company_id,))
        except sqlite3.OperationalError:
            cur.execute("SELECT id, name FROM payment_terms WHERE company_id=?", (self.company_id,))
        self._term_map = {"": None}
        for r in cur.fetchall(): self._term_map[r["name"]] = r["id"]
        
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND type='sales_rep' AND is_deleted=0", (self.company_id,))
        self._rep_map = {"": None}
        for r in cur.fetchall(): self._rep_map[r["name"]] = r["id"]
        
        cur.execute("SELECT id, name FROM pricelists WHERE company_id=? AND is_active=1", (self.company_id,))
        self._pricelist_map = {"": None}
        for r in cur.fetchall(): self._pricelist_map[r["name"]] = r["id"]

        cur.execute("SELECT name FROM countries WHERE is_active=1", ())
        self._country_map = {r["name"]: r["name"] for r in cur.fetchall()}
        if not self._country_map: self._country_map = {"Egypt": "EG"}
        conn.close()

    def _build(self, c):
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=10); btn_frame.pack_propagate(False)
        make_button(btn_frame, "💾 حفظ", self._save, "success", 18).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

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

        self.tab_cats = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(self.tab_cats, text="🏷️ الفئات")
        self._build_categories_tab(c)

    def _build_basic_tab(self, c):
        canvas = tk.Canvas(self.tab_basic, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(self.tab_basic, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y"); canvas.pack(side="left", fill="both", expand=True)
        
        inner = tk.Frame(canvas, bg=c["bg"])
        inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        def _on_mousewheel(event):
            if canvas.winfo_exists():
                canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        f = inner; r = 0
        tk.Label(f, text="📋 البيانات الأساسية", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8); r += 1

        tk.Label(f, text="الكود:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=25).grid(row=r, column=1, sticky="w", padx=8, pady=4)
        tk.Label(f, text="النوع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.type_var = tk.StringVar(value="customer")
        type_frame = tk.Frame(f, bg=c["bg"]); type_frame.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        for txt, val in [("عميل", "customer"), ("مورد", "supplier"), ("عميل ومورد", "both"), ("مندوب", "sales_rep"), ("مساهم", "shareholder")]:
            tk.Radiobutton(type_frame, text=txt, variable=self.type_var, value=val, bg=c["bg"]).pack(side="right", padx=5)
        r += 1

        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.name_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.name_var, width=60); e.grid(row=r, column=1, columnspan=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1
        tk.Label(f, text="الاسم (EN):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.name_en_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.name_en_var, width=60); e.grid(row=r, column=1, columnspan=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1

        tk.Label(f, text="📞 الاتصال", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8); r += 1
        tk.Label(f, text="الهاتف 1:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.phone_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.phone_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e)
        tk.Label(f, text="الهاتف 2:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.phone2_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.phone2_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1
        tk.Label(f, text="الإيميل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.email_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.email_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e)
        tk.Label(f, text="الفاكس:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.fax_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.fax_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1
        tk.Label(f, text="المسئول:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.contact_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.contact_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e)
        tk.Label(f, text="الموقع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.web_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.web_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1

        tk.Label(f, text="📍 العنوان", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8); r += 1
        tk.Label(f, text="العنوان:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.address_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.address_var, width=60); e.grid(row=r, column=1, columnspan=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1
        tk.Label(f, text="الشارع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.street_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.street_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e)
        tk.Label(f, text="المدينة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.city_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.city_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1
        tk.Label(f, text="المحافظة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.state_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.state_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e)
        tk.Label(f, text="الدولة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.country_var = tk.StringVar(value="Egypt"); ttk.Combobox(f, textvariable=self.country_var, values=list(self._country_map.keys()), width=19).grid(row=r, column=3, sticky="w", padx=8, pady=4); r += 1
        tk.Label(f, text="الرمز البريدي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.zip_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.zip_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1

        tk.Label(f, text="📋 البيانات القانونية", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8); r += 1
        tk.Label(f, text="الرقم الضريبي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.tax_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.tax_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e)
        tk.Label(f, text="السجل التجاري:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.cr_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.cr_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1
        tk.Label(f, text="الرقم القومي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.national_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.national_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1

        tk.Label(f, text="💰 المحاسبة والمالية", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8); r += 1
        tk.Label(f, text="الحساب المحاسبي:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.acc_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.acc_var, values=list(self._acc_map.keys()), width=25).grid(row=r, column=1, sticky="w", padx=8, pady=4)
        tk.Label(f, text="شرط الدفع:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.term_var = tk.StringVar(); ttk.Combobox(f, textvariable=self.term_var, values=list(self._term_map.keys()), width=22).grid(row=r, column=3, sticky="w", padx=8, pady=4); r += 1
        tk.Label(f, text="العملة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.currency_var = tk.StringVar(value="EGP"); ttk.Combobox(f, textvariable=self.currency_var, values=["EGP", "USD", "EUR"], width=10).grid(row=r, column=1, sticky="w", padx=8, pady=4)
        tk.Label(f, text="حد الائتمان:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.credit_var = tk.StringVar(value="0"); e = tk.Entry(f, textvariable=self.credit_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1
        tk.Label(f, text="قائمة الأسعار:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.pricelist_var = tk.StringVar()
        self.pricelist_combo = ttk.Combobox(f, textvariable=self.pricelist_var, width=22, state="readonly")
        self.pricelist_combo.grid(row=r, column=3, sticky="w", padx=8, pady=4)
        
        tk.Label(f, text="مدة الائتمان (يوم):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.credit_days_var = tk.StringVar(value="0"); e = tk.Entry(f, textvariable=self.credit_days_var, width=22); e.grid(row=r, column=1, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e)
        tk.Label(f, text="تاريخ بداية التعامل:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=8, pady=4)
        self.start_date_var = tk.StringVar(); e = tk.Entry(f, textvariable=self.start_date_var, width=22); e.grid(row=r, column=3, sticky="w", padx=8, pady=4); bind_windows_shortcuts(e); r += 1

        tk.Label(f, text="📝 ملاحظات", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=8); r += 1
        self.notes_text = tk.Text(f, width=80, height=3); self.notes_text.grid(row=r, column=0, columnspan=4, sticky="w", padx=8, pady=4); bind_windows_shortcuts(self.notes_text); r += 1
        self.active_var = tk.IntVar(value=1); tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=8, pady=10)
    def _build_rep_tab(self, c):
        f = tk.Frame(self.tab_rep, bg=c["bg"]); f.pack(fill="both", expand=True, padx=30, pady=20)
        tk.Label(f, text="🧑‍💼 المندوب والعمولة", bg=c["bg"], fg=c["primary"], font=("Arial", 14, "bold")).pack(pady=10)
        
        row1 = tk.Frame(f, bg=c["bg"]); row1.pack(fill="x", pady=10)
        tk.Label(row1, text="مندوب الشركة:", bg=c["bg"], width=20, anchor="e").pack(side="right", padx=5)
        self.rep_var = tk.StringVar(); ttk.Combobox(row1, textvariable=self.rep_var, values=list(self._rep_map.keys()), width=40).pack(side="right", padx=5)
        
        row2 = tk.Frame(f, bg=c["bg"]); row2.pack(fill="x", pady=10)
        tk.Label(row2, text="نوع العمولة:", bg=c["bg"], width=20, anchor="e").pack(side="right", padx=5)
        self.commission_type_var = tk.StringVar(value="none")
        ttk.Combobox(row2, textvariable=self.commission_type_var, values=["none", "percentage", "per_item"], width=30).pack(side="right", padx=5)
        
        row3 = tk.Frame(f, bg=c["bg"]); row3.pack(fill="x", pady=10)
        tk.Label(row3, text="قيمة العمولة:", bg=c["bg"], width=20, anchor="e").pack(side="right", padx=5)
        self.commission_rate_var = tk.StringVar(value="0"); tk.Entry(row3, textvariable=self.commission_rate_var, width=20).pack(side="right", padx=5)

    def _build_banks_tab(self, c):
        tb = tk.Frame(self.tab_banks, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "➕ إضافة بنك", self._add_bank, "success", 15).pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete_bank, "danger", 15).pack(side="right", padx=4)
        
        cols = ("البنك", "رقم الحساب", "IBAN", "SWIFT", "العملة", "افتراضي")
        self.banks_tree = make_tree(self.tab_banks, cols, [150, 130, 130, 100, 70, 80], 12)
        self.banks_tree.pack(fill="both", expand=True, padx=10, pady=8, side="right")

    def _add_bank(self):
        BankDialog(self, self._on_bank_saved)

    def _on_bank_saved(self, data):
        self._bank_data.append(data)
        self._render_banks()

    def _delete_bank(self):
        sel = self.banks_tree.selection()
        if not sel: return
        del self._bank_data[int(sel[0])-1]
        self._render_banks()

    def _render_banks(self):
        for r in self.banks_tree.get_children(): self.banks_tree.delete(r)
        for idx, b in enumerate(self._bank_data, 1):
            self.banks_tree.insert("", "end", iid=str(idx), values=(b.get("bank_name", ""), b.get("account_number", ""), b.get("iban", ""), b.get("swift", ""), b.get("currency", "EGP"), "✓" if b.get("is_default") else ""))

    def _build_categories_tab(self, c):
        tk.Label(self.tab_cats, text="الفئات (انقر على عمود 'مرتبط' للتبديل):", bg=c["bg"], font=("Arial", 11, "bold")).pack(pady=5)
        
        # Toolbar
        tb = tk.Frame(self.tab_cats, bg=c["bg"])
        tb.pack(fill="x", padx=20, pady=5)
        make_button(tb, "➕ إنشاء فئة", self._create_category, "info", 15).pack(side="right", padx=5)
        make_button(tb, "✏️ تعديل فئة", self._edit_category, "warning", 15).pack(side="right", padx=5)
        make_button(tb, "🗑️ حذف فئة", self._delete_category, "danger", 15).pack(side="right", padx=5)

        # Tree
        tree_frame = tk.Frame(self.tab_cats, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=20, pady=10)
        cols = ("الكود", "الاسم", "مرتبط")
        self.cat_tree = make_tree(tree_frame, cols, [100, 300, 100], 15)
        self.cat_tree.pack(fill="both", expand=True, side="right")
        self.cat_tree.bind("<Double-1>", self._toggle_cat_assign)
        self.cat_tree.bind("<Button-1>", self._on_cat_click)
        
        self._render_categories()

    def _render_categories(self):
        for r in self.cat_tree.get_children(): self.cat_tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, code, name FROM partner_categories WHERE company_id=? AND is_deleted=0 ORDER BY code", (self.company_id,))
        cats = cur.fetchall(); conn.close()
        
        for cat in cats:
            is_linked = "✓" if cat["id"] in self._category_ids else ""
            self.cat_tree.insert("", "end", iid=cat["id"], values=(cat["code"], cat["name"], is_linked))

    def _on_cat_click(self, event):
        region = self.cat_tree.identify_region(event.x, event.y)
        if region == "cell":
            col = self.cat_tree.identify_column(event.x)
            if col == "#3": # Clicked on the 'مرتبط' column
                item = self.cat_tree.identify_row(event.y)
                if item: self._toggle_cat_assign(iid=item)

    def _toggle_cat_assign(self, event=None, iid=None):
        if not iid:
            sel = self.cat_tree.selection()
            if not sel: return
            iid = sel[0]
            
        cat_id = int(iid)
        if cat_id in self._category_ids:
            self._category_ids.remove(cat_id)
            self.cat_tree.set(iid, "مرتبط", "")
        else:
            self._category_ids.add(cat_id)
            self.cat_tree.set(iid, "مرتبط", "✓")

    def _create_category(self):
        dlg = tk.Toplevel(self); dlg.title("فئة جديدة"); dlg.geometry("400x250"); dlg.grab_set(); dlg.configure(bg=get_colors()["bg"])
        tk.Label(dlg, text="الاسم:", bg=get_colors()["bg"]).pack(pady=5)
        name_var = tk.StringVar(); tk.Entry(dlg, textvariable=name_var, width=40).pack(pady=5)
        def save():
            name = name_var.get().strip()
            if not name: return
            conn = get_conn(); cur = conn.cursor()
            cur.execute("INSERT INTO partner_categories (company_id, code, name, is_active) VALUES (?, ?, ?, 1)", (self.company_id, generate_code_safe("partner_categories", "CAT-", self.company_id, 3), name))
            conn.commit(); conn.close(); dlg.destroy(); self._render_categories()
        make_button(dlg, "💾 حفظ", save, "success", 15).pack(pady=15)

    def _edit_category(self):
        sel = self.cat_tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر فئة أولاً", parent=self)
        cat_id = int(sel[0])
        cat_code = self.cat_tree.item(sel[0], "values")[0]
        cat_name = self.cat_tree.item(sel[0], "values")[1]
        
        dlg = tk.Toplevel(self); dlg.title("تعديل فئة"); dlg.geometry("400x250"); dlg.grab_set(); dlg.configure(bg=get_colors()["bg"])
        tk.Label(dlg, text="الكود:", bg=get_colors()["bg"]).pack(pady=5)
        code_var = tk.StringVar(value=cat_code); tk.Entry(dlg, textvariable=code_var, state="readonly").pack(pady=5)
        tk.Label(dlg, text="الاسم:", bg=get_colors()["bg"]).pack(pady=5)
        name_var = tk.StringVar(value=cat_name); tk.Entry(dlg, textvariable=name_var, width=40).pack(pady=5)
        
        def save():
            name = name_var.get().strip()
            if not name: return
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE partner_categories SET name=? WHERE id=?", (name, cat_id))
            conn.commit(); conn.close(); dlg.destroy(); self._render_categories()
        make_button(dlg, "💾 حفظ", save, "success", 15).pack(pady=15)

    def _delete_category(self):
        sel = self.cat_tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر فئة أولاً", parent=self)
        cat_id = int(sel[0])
        cat_name = self.cat_tree.item(sel[0], "values")[1]
        
        msg = f"هل أنت متأكد من حذف الفئة '{cat_name}'؟ سيتم إزالتها من جميع الشركاء."
        if not messagebox.askyesno("تأكيد", msg, parent=self): return
        
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE partner_categories SET is_deleted=1 WHERE id=?", (cat_id,))
            cur.execute("DELETE FROM partner_category_assignments WHERE category_id=?", (cat_id,))
            conn.commit()
            self._category_ids.discard(cat_id)
            self._render_categories()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)
        finally: conn.close()


    def _init_new(self):
        self.code_var.set(generate_code_safe("partners", "P-", self.company_id, 4))
        try:
            from core.accounting_engine import get_mapping
            ar_acc = get_mapping("ar_account", self.company_id)
            if ar_acc:
                for k, v in self._acc_map.items():
                    if v == ar_acc: self.acc_var.set(k); break
        except: pass

    def _load_data(self, pid):
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT * FROM partners WHERE id=?", (pid,)); p = cur.fetchone()
        if not p: conn.close(); self.destroy(); return
        
        self.code_var.set(p["code"]); self.type_var.set(p["type"]); self.name_var.set(p["name"]); self.name_en_var.set(p["name_en"] or "")
        self.phone_var.set(p["phone"] or ""); self.phone2_var.set(p["phone2"] or ""); self.email_var.set(p["email"] or ""); self.fax_var.set(p["fax"] or "")
        self.contact_var.set(p["contact_person"] or ""); self.web_var.set(p["website"] or ""); self.address_var.set(p["address"] or "")
        self.street_var.set(p["street"] or ""); self.city_var.set(p["city"] or ""); self.state_var.set(p["state"] or "")
        self.zip_var.set(p["zip"] or ""); self.tax_var.set(p["tax_number"] or ""); self.cr_var.set(p["commercial_register"] or "")
        self.national_var.set(p["national_id"] or ""); self.credit_var.set(str(p["credit_limit"] or 0))
        self.credit_days_var.set(str(p["credit_days"] or 0)); self.start_date_var.set(p["start_date"] or "")
        self.currency_var.set(p["currency"] or "EGP")
        if "pricelist_id" in p.keys() and p["pricelist_id"]:
            for k, v in getattr(self, "_pricelist_map", {}).items():
                if v == p["pricelist_id"]: self.pricelist_var.set(k); break; self.active_var.set(int(p["is_active"] or 1))
        self.notes_text.insert("1.0", p["notes"] or "")
        
        if p["country_code"]:
            for k in self._country_map.keys():
                if self._country_map[k] == p["country_code"]: self.country_var.set(k); break
                
        if p["account_id"]:
            for k, v in self._acc_map.items():
                if v == p["account_id"]: self.acc_var.set(k); break
        if p["payment_term_id"]:
            for k, v in self._term_map.items():
                if v == p["payment_term_id"]: self.term_var.set(k); break
        if p["sales_rep_id"]:
            for k, v in self._rep_map.items():
                if v == p["sales_rep_id"]: self.rep_var.set(k); break
                
        self.commission_type_var.set(p["commission_type"] or "none")
        self.commission_rate_var.set(str(p["commission_rate"] or 0))
        
        cur.execute("SELECT * FROM partner_bank_accounts WHERE partner_id=? AND is_deleted=0", (pid,))
        self._bank_data = [dict(r) for r in cur.fetchall()]
        self._render_banks()
        
        cur.execute("SELECT category_id FROM partner_category_assignments WHERE partner_id=?", (pid,))
        self._category_ids = {r["category_id"] for r in cur.fetchall()}
        self._render_categories()
        conn.close()

    def _save(self):
        if not self.name_var.get().strip(): return messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
        try: credit = float(self.credit_var.get() or 0); credit_days = int(self.credit_days_var.get() or 0); comm_rate = float(self.commission_rate_var.get() or 0)
        except: return messagebox.showwarning("تنبيه", "قيم مالية غير صحيحة", parent=self)
        
        acc_id = self._acc_map.get(self.acc_var.get()); term_id = self._term_map.get(self.term_var.get())
        rep_id = self._rep_map.get(self.rep_var.get()); country_code = self._country_map.get(self.country_var.get(), "EG")
        notes = self.notes_text.get("1.0", "end").strip()
        
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.partner_id:
                cur.execute("""
                    UPDATE partners SET type=?, name=?, name_en=?, phone=?, phone2=?, email=?, fax=?, contact_person=?, website=?,
                    address=?, street=?, city=?, state=?, country_code=?, zip=?, tax_number=?, commercial_register=?, national_id=?,
                    account_id=?, payment_term_id=?, pricelist_id=?, currency=?, credit_limit=?, credit_days=?, start_date=?, sales_rep_id=?, 
                    commission_type=?, commission_rate=?, notes=?, is_active=? WHERE id=?
                """, (self.type_var.get(), self.name_var.get(), self.name_en_var.get(), self.phone_var.get(), self.phone2_var.get(), 
                      self.email_var.get(), self.fax_var.get(), self.contact_var.get(), self.web_var.get(), self.address_var.get(), 
                      self.street_var.get(), self.city_var.get(), self.state_var.get(), country_code, self.zip_var.get(), 
                      self.tax_var.get(), self.cr_var.get(), self.national_var.get(), acc_id, term_id, self.currency_var.get(), 
                      credit, credit_days, self.start_date_var.get(), rep_id, self.commission_type_var.get(), comm_rate, notes, 
                      self.active_var.get(), self.partner_id))
                pid = self.partner_id
                cur.execute("DELETE FROM partner_bank_accounts WHERE partner_id=?", (pid,))
                cur.execute("DELETE FROM partner_category_assignments WHERE partner_id=?", (pid,))
            else:
                cur.execute("""
                    INSERT INTO partners (company_id, code, type, name, name_en, phone, phone2, email, fax, contact_person, website,
                    address, street, city, state, country_code, zip, tax_number, commercial_register, national_id,
                    account_id, payment_term_id, currency, credit_limit, credit_days, start_date, sales_rep_id, 
                    commission_type, commission_rate, notes, is_active) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (self.company_id, self.code_var.get(), self.type_var.get(), self.name_var.get(), self.name_en_var.get(), 
                      self.phone_var.get(), self.phone2_var.get(), self.email_var.get(), self.fax_var.get(), self.contact_var.get(), 
                      self.web_var.get(), self.address_var.get(), self.street_var.get(), self.city_var.get(), self.state_var.get(), 
                      country_code, self.zip_var.get(), self.tax_var.get(), self.cr_var.get(), self.national_var.get(), 
                      acc_id, term_id, self.currency_var.get(), credit, credit_days, self.start_date_var.get(), rep_id, 
                      self.commission_type_var.get(), comm_rate, notes, self.active_var.get()))
                pid = cur.lastrowid

            for b in self._bank_data:
                cur.execute("""
                    INSERT INTO partner_bank_accounts (partner_id, bank_name, account_number, iban, swift, branch_name, currency, is_default, is_active)
                    VALUES (?,?,?,?,?,?,?,?,1)
                """, (pid, b.get("bank_name"), b.get("account_number"), b.get("iban"), b.get("swift"), b.get("branch_name"), b.get("currency", "EGP"), 1 if b.get("is_default") else 0))

            for cat_id in self._category_ids:
                cur.execute("INSERT INTO partner_category_assignments (partner_id, category_id) VALUES (?, ?)", (pid, cat_id))

            conn.commit(); conn.close(); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)

class BankDialog(tk.Toplevel):
    def __init__(self, parent, on_save):
        super().__init__(parent); self.on_save = on_save; c = get_colors()
        self.title("بنك جديد"); self.geometry("500x500"); self.configure(bg=c["bg"]); self.grab_set()
        
        fields = [("bank_name", "اسم البنك"), ("account_number", "رقم الحساب"), ("iban", "IBAN"), ("swift", "SWIFT"), ("branch_name", "الفرع")]
        self.vars = {}
        for i, (key, label) in enumerate(fields):
            tk.Label(self, text=f"{label}:", bg=c["bg"]).grid(row=i, column=0, sticky="e", padx=10, pady=6)
            v = tk.StringVar(); self.vars[key] = v; tk.Entry(self, textvariable=v, width=35).grid(row=i, column=1, sticky="w", padx=10, pady=6)
            
        tk.Label(self, text="العملة:", bg=c["bg"]).grid(row=5, column=0, sticky="e", padx=10, pady=6)
        self.currency_var = tk.StringVar(value="EGP"); ttk.Combobox(self, textvariable=self.currency_var, values=["EGP", "USD", "EUR"], width=12).grid(row=5, column=1, sticky="w", padx=10, pady=6)
        self.default_var = tk.IntVar(value=0); tk.Checkbutton(self, text="افتراضي", variable=self.default_var, bg=c["bg"]).grid(row=6, column=1, sticky="w", padx=10, pady=6)
        
        btn_frame = tk.Frame(self, bg=c["bg"])
        btn_frame.grid(row=7, column=0, columnspan=2, pady=15)
        make_button(btn_frame, "💾 حفظ", self._save, "success", 15).pack()

    def _save(self):
        data = {k: v.get() for k, v in self.vars.items()}
        data["currency"] = self.currency_var.get(); data["is_default"] = self.default_var.get()
        self.on_save(data); self.destroy()

# [LOCALIZE_v2]
