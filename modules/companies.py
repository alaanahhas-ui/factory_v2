# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import shutil, os, uuid
from contextlib import contextmanager

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    attach_standard_events, generate_code_safe, build_standard_screen
)

# ============================================================
# 1. أدوات مساعدة (بدون استخدام re كما تنص القواعد)
# ============================================================
@contextmanager
def db_connection():
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()

def validate_email(email):
    """التحقق من البريد الإلكتروني بدون re"""
    if not email or not email.strip():
        return True
    email = email.strip()
    if "@" not in email or "." not in email:
        return False
    parts = email.split("@")
    if len(parts) != 2:
        return False
    local, domain = parts
    if not local or not domain:
        return False
    if "." not in domain:
        return False
    return True

def validate_phone(phone):
    """التحقق من الهاتف"""
    if not phone or not phone.strip():
        return True
    phone_clean = phone.strip().replace("+", "").replace(" ", "").replace("-", "")
    return phone_clean.isdigit() and len(phone_clean) >= 10

def validate_tax_number(tax):
    """التحقق من الرقم الضريبي"""
    if not tax or not tax.strip():
        return True
    tax_clean = tax.strip().replace("-", "").replace(" ", "")
    return tax_clean.isdigit() and len(tax_clean) >= 9

# ============================================================
# 2. الموديول الرئيسي (CompaniesModule)
# ============================================================
class CompaniesModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        CompaniesTab(self.app, self.company_id, parent).build()

# ============================================================
# 3. شاشة عرض الشركات (CompaniesTab)
# ============================================================
class CompaniesTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(
            self.parent, "🏢 إدارة الشركات", self._refresh,
            self._add, self._edit, self._delete, None, None, None
        )
        self.status_label = screen["status_label"]
        cols = ("م", "الكود", "الاسم", "الهاتف", "الرقم الضريبي", "الشعار", "نشط")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 100, 250, 120, 150, 80, 60], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM companies WHERE is_deleted=0 ORDER BY id")
            for row in cur.fetchall():
                logo_status = "✓" if row["logo_path"] and os.path.exists(row["logo_path"]) else "-"
                self.tree.insert("", "end", iid=row["id"], values=(
                    row["id"], row["code"], row["name"],
                    row["phone"] or "-", row["tax_number"] or "-",
                    logo_status, "✓"
                ))
        if self.status_label:
            self.status_label.config(text="جاهز")

    def _sel(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def _add(self):
        CompanyDialog(self.app, self._refresh)

    def _edit(self):
        iid = self._sel()
        if iid:
            CompanyDialog(self.app, self._refresh, company_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if iid == 1:
            return messagebox.showwarning("تنبيه", "لا يمكن حذف الشركة الرئيسية", parent=self.app)
        if messagebox.askyesno("تأكيد", "حذف الشركة؟", parent=self.app):
            with db_connection() as conn:
                cur = conn.cursor()
                cur.execute("UPDATE companies SET is_deleted=1 WHERE id=?", (iid,))
                conn.commit()
            self._refresh()

# ============================================================
# 4. نافذة إضافة/تعديل الشركة (CompanyDialog) - Odoo Style
# ============================================================
class CompanyDialog(tk.Toplevel):
    def __init__(self, app, on_save, company_id=None):
        super().__init__(app)
        self.app = app
        self.on_save = on_save
        self.company_id = company_id
        self.colors = get_colors()

        setup_dynamic_window(self, "تعديل شركة" if company_id else "شركة جديدة", 950, 850)
        self.configure(bg=self.colors["bg"])
        self.transient(app)
        self.grab_set()

        # ---------- Main Layout ----------
        main_frame = tk.Frame(self, bg=self.colors["bg"])
        main_frame.pack(fill="both", expand=True)

        # Canvas للتمرير (Scrollable)
        canvas = tk.Canvas(main_frame, bg=self.colors["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(main_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self.inner = tk.Frame(canvas, bg=self.colors["bg"])
        inner_id = canvas.create_window((0, 0), window=self.inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        # ربط عجلة الماوس (MouseWheel) بشكل آمن
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        self.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>"))

        # ---------- بناء الحقول ----------
        self._build_fields()

        # ---------- أزرار الحفظ/الإلغاء ----------
        btn_final = tk.Frame(self, bg=self.colors["bg"], height=60)
        btn_final.pack(side="bottom", fill="x", pady=10)
        make_button(btn_final, "💾 حفظ", self._save, "success", 18).pack(side="right", padx=20)
        make_button(btn_final, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        # ---------- تحميل البيانات ----------
        if self.company_id:
            self._load_data(self.company_id)
        else:
            self._init_new()

    def _build_fields(self):
        f = self.inner
        c = self.colors
        r = 0

        # === القسم 1: البيانات الأساسية ===
        tk.Label(f, text="🏢 البيانات الأساسية للشركة", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 14, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10)
        r += 1

        def add_field(label, var_name, r_idx, col_idx, width=30, is_req=False):
            txt = f"{label} *:" if is_req else f"{label}:"
            tk.Label(f, text=txt, bg=c["bg"]).grid(row=r_idx, column=col_idx, sticky="e", padx=5, pady=5)
            var = tk.StringVar()
            setattr(self, var_name, var)
            entry = tk.Entry(f, textvariable=var, width=width)
            entry.grid(row=r_idx, column=col_idx+1, sticky="w", padx=5, pady=5)
            return var

        add_field("كود الشركة", "code_var", r, 0, is_req=True)
        add_field("الرقم الضريبي", "tax_var", r, 2)
        r += 1

        add_field("اسم الشركة", "name_var", r, 0, width=70, is_req=True)
        r += 1

        add_field("الاسم القانوني", "legal_name_var", r, 0, width=70)
        r += 1

        add_field("الهاتف", "phone_var", r, 0)
        add_field("هاتف 2", "phone2_var", r, 2)
        r += 1

        add_field("الإيميل", "email_var", r, 0)
        add_field("الموقع الإلكتروني", "website_var", r, 2)
        r += 1

        # === القسم 2: العنوان ===
        tk.Label(f, text="📍 العنوان", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10)
        r += 1

        add_field("العنوان", "address_var", r, 0, width=70)
        r += 1
        add_field("المدينة", "city_var", r, 0)
        add_field("المحافظة", "state_var", r, 2)
        r += 1
        add_field("الرمز البريدي", "zip_var", r, 0)
        add_field("الدولة", "country_var", r, 2)
        self.country_var.set("EG")
        r += 1

        # === القسم 3: الإعدادات المالية ===
        tk.Label(f, text="⚙️ الإعدادات المالية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10)
        r += 1

        add_field("العملة الأساسية", "currency_var", r, 0)
        self.currency_var.set("EGP")
        add_field("السجل التجاري", "cr_var", r, 2)
        r += 1

        # === القسم 4: شعار الشركة ===
        tk.Label(f, text="🖼️ شعار الشركة (Logo)", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=4, sticky="w", padx=15, pady=10)
        r += 1

        self.logo_path_var = tk.StringVar()

        # إطار الشعار (معاينة + أزرار)
        logo_frame = tk.Frame(f, bg=c["bg"], bd=1, relief="groove")
        logo_frame.grid(row=r, column=0, columnspan=4, sticky="ew", padx=15, pady=5)

        # معاينة الصورة
        self.logo_preview_label = tk.Label(logo_frame, text="📷 لا يوجد شعار", bg="white",
                                           width=20, height=6, relief="sunken")
        self.logo_preview_label.pack(side="left", padx=10, pady=10)

        # معلومات الشعار + أزرار
        logo_info = tk.Frame(logo_frame, bg=c["bg"])
        logo_info.pack(side="left", fill="both", expand=True, padx=10)

        self.lbl_logo = tk.Label(logo_info, text="(لا يوجد شعار)", bg=c["bg"], fg="red",
                                 font=("Arial", 10, "bold"))
        self.lbl_logo.pack(anchor="w", pady=5)

        btn_logo_frame = tk.Frame(logo_info, bg=c["bg"])
        btn_logo_frame.pack(anchor="w", pady=5)

        make_button(btn_logo_frame, "📁 تحميل شعار", self._choose_logo, "info", 18).pack(side="left", padx=5)
        make_button(btn_logo_frame, "🗑️ مسح الشعار", self._clear_logo, "danger", 15).pack(side="left", padx=5)

        r += 1

    # ---------- دوال الشعار ----------
    def _choose_logo(self):
        path = filedialog.askopenfilename(
            title="اختر شعار الشركة",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp")]
        )
        if not path:
            return

        # حذف الشعار القديم إن وجد
        old_logo = self.logo_path_var.get()
        if old_logo and os.path.exists(old_logo):
            try:
                os.remove(old_logo)
            except Exception:
                pass

        # نسخ الصورة إلى مجلد assets/logos
        ext = os.path.splitext(path)[1].lower()
        new_name = f"logo_{uuid.uuid4().hex[:8]}{ext}"
        assets_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets", "logos"
        )
        os.makedirs(assets_dir, exist_ok=True)
        dest = os.path.join(assets_dir, new_name)
        shutil.copy2(path, dest)

        self.logo_path_var.set(dest)
        self.lbl_logo.config(text=os.path.basename(dest), fg="green")
        self._update_logo_preview(dest)

    def _clear_logo(self):
        old_logo = self.logo_path_var.get()
        if old_logo and os.path.exists(old_logo):
            try:
                os.remove(old_logo)
            except Exception:
                pass
        self.logo_path_var.set("")
        self.lbl_logo.config(text="(لا يوجد شعار)", fg="red")
        self.logo_preview_label.config(image="", text="📷 لا يوجد شعار")

    def _update_logo_preview(self, path):
        """تحديث معاينة الشعار (بدون Pillow إن لم تكن متوفرة)"""
        if not path or not os.path.exists(path):
            return
        try:
            from PIL import Image, ImageTk
            img = Image.open(path)
            img.thumbnail((120, 120))
            photo = ImageTk.PhotoImage(img)
            self.logo_preview_label.config(image=photo, text="")
            self.logo_preview_label.image = photo  # منع الـ Garbage Collection
        except Exception:
            # إذا لم تكن Pillow متوفرة، نعرض اسم الملف فقط
            self.logo_preview_label.config(
                image="", text=f"✅ {os.path.basename(path)}"
            )

    # ---------- تحميل البيانات ----------
    def _init_new(self):
        try:
            with db_connection() as conn:
                cur = conn.cursor()
                cur.execute("""
                    SELECT MAX(CAST(SUBSTR(code, 6) AS INTEGER))
                    FROM companies
                    WHERE code LIKE 'COMP-%' AND LENGTH(code) >= 8
                """)
                max_n = cur.fetchone()[0] or 0
                self.code_var.set(f"COMP-{str(max_n + 1).zfill(3)}")
        except Exception:
            self.code_var.set("COMP-001")

    def _load_data(self, cid):
        with db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM companies WHERE id=?", (cid,))
            c = cur.fetchone()
        if not c:
            return
        self.code_var.set(c["code"] or "")
        self.name_var.set(c["name"] or "")
        self.legal_name_var.set(c["legal_name"] or "")
        self.tax_var.set(c["tax_number"] or "")
        self.phone_var.set(c["phone"] or "")
        self.phone2_var.set(c["phone2"] or "")
        self.email_var.set(c["email"] or "")
        self.website_var.set(c["website"] or "")
        self.address_var.set(c["address"] or "")
        self.city_var.set(c["city"] or "")
        self.state_var.set(c["state"] or "")
        self.zip_var.set(c["zip"] or "")
        self.country_var.set(c["country_code"] or "EG")
        self.currency_var.set(c["currency"] or "EGP")
        self.cr_var.set(c["commercial_register"] or "")

        logo_path = c["logo_path"] if "logo_path" in c.keys() else ""
        self.logo_path_var.set(logo_path or "")
        if logo_path and os.path.exists(logo_path):
            self.lbl_logo.config(text=os.path.basename(logo_path), fg="green")
            self._update_logo_preview(logo_path)
        else:
            self.lbl_logo.config(text="(لا يوجد شعار)", fg="red")

    # ---------- الحفظ ----------
    def _save(self):
        code = self.code_var.get().strip()
        name = self.name_var.get().strip()
        if not code or not name:
            return messagebox.showwarning("تنبيه", "كود واسم الشركة مطلوبان", parent=self)

        phone = self.phone_var.get().strip()
        phone2 = self.phone2_var.get().strip()
        email = self.email_var.get().strip()
        tax = self.tax_var.get().strip()

        if not validate_phone(phone):
            return messagebox.showwarning("تنبيه", "رقم الهاتف غير صحيح", parent=self)
        if phone2 and not validate_phone(phone2):
            return messagebox.showwarning("تنبيه", "رقم الهاتف الثاني غير صحيح", parent=self)
        if not validate_email(email):
            return messagebox.showwarning("تنبيه", "البريد الإلكتروني غير صحيح", parent=self)
        if not validate_tax_number(tax):
            return messagebox.showwarning("تنبيه", "الرقم الضريبي غير صحيح", parent=self)

        with db_connection() as conn:
            cur = conn.cursor()
            try:
                if self.company_id:
                    cur.execute("SELECT id FROM companies WHERE code=? AND id!=?",
                                (code, self.company_id))
                else:
                    cur.execute("SELECT id FROM companies WHERE code=?", (code,))
                if cur.fetchone():
                    return messagebox.showerror("خطأ", "الكود مستخدم بالفعل", parent=self)

                if self.company_id:
                    cur.execute("""
                        UPDATE companies SET
                            code=?, name=?, legal_name=?, tax_number=?,
                            phone=?, phone2=?, email=?, website=?,
                            address=?, city=?, state=?, zip=?,
                            country_code=?, currency=?, commercial_register=?,
                            logo_path=?, updated_at=CURRENT_TIMESTAMP
                        WHERE id=?
                    """, (
                        code, name, self.legal_name_var.get(), self.tax_var.get(),
                        self.phone_var.get(), self.phone2_var.get(),
                        self.email_var.get(), self.website_var.get(),
                        self.address_var.get(), self.city_var.get(),
                        self.state_var.get(), self.zip_var.get(),
                        self.country_var.get(), self.currency_var.get(),
                        self.cr_var.get(), self.logo_path_var.get(),
                        self.company_id
                    ))
                else:
                    cur.execute("""
                        INSERT INTO companies (
                            code, name, legal_name, tax_number,
                            phone, phone2, email, website,
                            address, city, state, zip,
                            country_code, currency, commercial_register,
                            logo_path
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, (
                        code, name, self.legal_name_var.get(), self.tax_var.get(),
                        self.phone_var.get(), self.phone2_var.get(),
                        self.email_var.get(), self.website_var.get(),
                        self.address_var.get(), self.city_var.get(),
                        self.state_var.get(), self.zip_var.get(),
                        self.country_var.get(), self.currency_var.get(),
                        self.cr_var.get(), self.logo_path_var.get()
                    ))
                conn.commit()
                self.destroy()
                self.on_save()
                messagebox.showinfo("نجاح", "تم حفظ بيانات الشركة بنجاح", parent=self.app)
            except Exception as e:
                conn.rollback()
                messagebox.showerror("خطأ", f"فشل الحفظ: {str(e)}", parent=self)

# [LOCALIZE_v2]
