# -*- coding: utf-8 -*-
"""موديول إدارة الترويسات"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
import shutil
import os
from core.ui_helpers import (
    get_colors, make_button, make_tree,
    bind_windows_shortcuts, bind_double_click_edit, add_context_menu
)
from core.db import get_conn


# كل الموديولات المتاحة
ALL_MODULES = [
    ("receipt_note", "أذون الاستلام"),
    ("sales_invoice", "فواتير البيع"),
    ("collection", "التحصيلات"),
    ("purchase_invoice", "فواتير الشراء"),
    ("supplier_payment", "مدفوعات الموردين"),
    ("sales_return", "مرتجعات البيع"),
    ("purchase_return", "مرتجعات الشراء"),
    ("opening_balance", "أرصدة أول المدة"),
    ("account_statement", "كشوف الحسابات"),
    ("customer_report", "تقارير العملاء"),
    ("supplier_report", "تقارير الموردين"),
    ("vehicle_exit_permit", "تصريح خروج سيارة"),
    ("balance_sheet", "الميزانية"),
]

ASSETS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "letterheads"
)


# =====================================================================
# نافذة إضافة/تعديل ترويسة
# =====================================================================
class LetterheadDialog(tk.Toplevel):
    def __init__(self, parent, on_save, letterhead_id=None):
        super().__init__(parent)
        self.on_save = on_save
        self.letterhead_id = letterhead_id
        self.parent = parent
        c = get_colors()

        self.title("ترويسة جديدة" if not letterhead_id else "تعديل ترويسة")
        self.geometry('1050x750')
        self.minsize(700, 700)
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        os.makedirs(ASSETS_DIR, exist_ok=True)

        self.data = {}
        self.module_checks = {}
        if letterhead_id:
            self._load(letterhead_id)

        self._build(c)

    def _load(self, letterhead_id):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM company_letterheads WHERE id=?", (letterhead_id,))
        row = cur.fetchone()
        if row:
            self.data = dict(row)
        cur.execute("SELECT module_key FROM letterhead_modules WHERE letterhead_id=?", (letterhead_id,))
        self.modules_set = {r["module_key"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        # Canvas للتمرير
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
                       lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"), add="+")

        # ===== الاسم =====
        r = 0
        tk.Label(inner, text="الاسم:", bg=c["bg"], font=("Arial", 11, "bold")).grid(
            row=r, column=0, sticky="e", padx=10, pady=10)
        self.name_var = tk.StringVar(value=self.data.get("name") or "")
        e = tk.Entry(inner, textvariable=self.name_var, width=40)
        e.grid(row=r, column=1, sticky="w", padx=10, pady=10)
        bind_windows_shortcuts(e)
        r += 1

        # ===== الصورة العلوية =====
        r = self._build_image_section(
            inner, r, c, "🖼️ الترويسة العلوية:", "header_image",
            self.data.get("header_image"))
        # ===== الصورة السفلية =====
        r = self._build_image_section(
            inner, r, c, "🖼️ الترويسة السفلية:", "footer_image",
            self.data.get("footer_image"))

        # ===== النص السفلي =====
        tk.Label(inner, text="📝 نص الترويسة السفلية:", bg=c["bg"],
                 font=("Arial", 11, "bold")).grid(row=r, column=0, columnspan=2,
                                                  sticky="w", padx=10, pady=(15, 4))
        r += 1
        self.footer_text = tk.Text(inner, width=80, height=4)
        self.footer_text.grid(row=r, column=0, columnspan=2, sticky="w", padx=10, pady=4)
        bind_windows_shortcuts(self.footer_text)
        if self.data.get("footer_text"):
            self.footer_text.insert("1.0", self.data["footer_text"])
        r += 1

        # ===== افتراضي =====
        self.is_default_var = tk.IntVar(value=int(self.data.get("is_default", 0)))
        tk.Checkbutton(inner, text="⭐ ترويسة افتراضية للشركة",
                       variable=self.is_default_var, bg=c["bg"],
                       font=("Arial", 10, "bold")).grid(
            row=r, column=0, columnspan=2, sticky="w", padx=10, pady=10)
        r += 1

        # ===== التصميم =====
        tk.Label(inner, text="🎨 التصميم", bg=c["bg"],
                 font=("Arial", 12, "bold")).grid(row=r, column=0, columnspan=2,
                                                  sticky="w", padx=10, pady=(15, 4))
        r += 1

        design_frame = tk.Frame(inner, bg=c["bg"])
        design_frame.grid(row=r, column=0, columnspan=2, sticky="w", padx=10, pady=4)
        r += 1

        # --- حجم اللوجو ---
        tk.Label(design_frame, text="حجم اللوجو:", bg=c["bg"],
                 font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=4, pady=4)
        self.logo_size_var = tk.StringVar(value=self.data.get("header_logo_size") or "medium")
        lf = tk.Frame(design_frame, bg=c["bg"])
        lf.grid(row=0, column=1, sticky="w", padx=4, pady=4)
        for v, label in [("small", "صغير"), ("medium", "متوسط"), ("large", "كبير")]:
            tk.Radiobutton(lf, text=label, variable=self.logo_size_var, value=v,
                           bg=c["bg"], font=("Arial", 9)).pack(side="right", padx=4)

        # --- محاذاة اللوجو ---
        tk.Label(design_frame, text="محاذاة اللوجو:", bg=c["bg"],
                 font=("Arial", 10, "bold")).grid(row=1, column=0, sticky="e", padx=4, pady=4)
        self.logo_align_var = tk.StringVar(value=self.data.get("header_alignment") or "center")
        af = tk.Frame(design_frame, bg=c["bg"])
        af.grid(row=1, column=1, sticky="w", padx=4, pady=4)
        for v, label in [("right", "يمين"), ("center", "وسط"), ("left", "يسار")]:
            tk.Radiobutton(af, text=label, variable=self.logo_align_var, value=v,
                           bg=c["bg"], font=("Arial", 9)).pack(side="right", padx=4)

        # --- حجم النص السفلي ---
        tk.Label(design_frame, text="حجم النص السفلي:", bg=c["bg"],
                 font=("Arial", 10, "bold")).grid(row=2, column=0, sticky="e", padx=4, pady=4)
        self.footer_size_var = tk.IntVar(value=int(self.data.get("footer_text_size") or 9))
        ttk.Combobox(design_frame, textvariable=self.footer_size_var,
                     values=list(range(8, 17)), width=5, state="readonly").grid(
            row=2, column=1, sticky="w", padx=4, pady=4)

        # --- محاذاة النص السفلي ---
        tk.Label(design_frame, text="محاذاة النص السفلي:", bg=c["bg"],
                 font=("Arial", 10, "bold")).grid(row=3, column=0, sticky="e", padx=4, pady=4)
        self.footer_align_var = tk.StringVar(value=self.data.get("footer_text_alignment") or "center")
        faf = tk.Frame(design_frame, bg=c["bg"])
        faf.grid(row=3, column=1, sticky="w", padx=4, pady=4)
        for v, label in [("right", "يمين"), ("center", "وسط"), ("left", "يسار")]:
            tk.Radiobutton(faf, text=label, variable=self.footer_align_var, value=v,
                           bg=c["bg"], font=("Arial", 9)).pack(side="right", padx=4)

        # --- حجم التوقيعات ---
        tk.Label(design_frame, text="حجم التوقيعات:", bg=c["bg"],
                 font=("Arial", 10, "bold")).grid(row=4, column=0, sticky="e", padx=4, pady=4)
        self.sig_size_var = tk.IntVar(value=int(self.data.get("signature_size") or 9))
        ttk.Combobox(design_frame, textvariable=self.sig_size_var,
                     values=list(range(8, 17)), width=5, state="readonly").grid(
            row=4, column=1, sticky="w", padx=4, pady=4)

        # --- محاذاة التوقيعات ---
        tk.Label(design_frame, text="محاذاة التوقيعات:", bg=c["bg"],
                 font=("Arial", 10, "bold")).grid(row=5, column=0, sticky="e", padx=4, pady=4)
        self.sig_align_var = tk.StringVar(value=self.data.get("signature_alignment") or "center")
        saf = tk.Frame(design_frame, bg=c["bg"])
        saf.grid(row=5, column=1, sticky="w", padx=4, pady=4)
        for v, label in [("right", "يمين"), ("center", "وسط"), ("left", "يسار")]:
            tk.Radiobutton(saf, text=label, variable=self.sig_align_var, value=v,
                           bg=c["bg"], font=("Arial", 9)).pack(side="right", padx=4)

        # --- تباعد التوقيعات ---
        tk.Label(design_frame, text="تباعد التوقيعات:", bg=c["bg"],
                 font=("Arial", 10, "bold")).grid(row=6, column=0, sticky="e", padx=4, pady=4)
        self.sig_spacing_var = tk.StringVar(value=self.data.get("signature_spacing") or "normal")
        spf = tk.Frame(design_frame, bg=c["bg"])
        spf.grid(row=6, column=1, sticky="w", padx=4, pady=4)
        for v, label in [("small", "صغير"), ("normal", "عادي"), ("large", "كبير")]:
            tk.Radiobutton(spf, text=label, variable=self.sig_spacing_var, value=v,
                           bg=c["bg"], font=("Arial", 9)).pack(side="right", padx=4)

        # ===== الموديولات =====
        tk.Label(inner, text="📋 الموديولات التي تظهر فيها:",
                 bg=c["bg"], font=("Arial", 11, "bold")).grid(
            row=r, column=0, columnspan=2, sticky="w", padx=10, pady=(15, 4))
        r += 1

        mods_frame = tk.Frame(inner, bg=c["bg"])
        mods_frame.grid(row=r, column=0, columnspan=2, sticky="w", padx=10, pady=4)
        r += 1

        # عرض 2 لكل صف
        for i, (key, label) in enumerate(ALL_MODULES):
            var = tk.IntVar(value=1 if key in getattr(self, "modules_set", set()) else 0)
            cb = tk.Checkbutton(mods_frame, text=label, variable=var, bg=c["bg"],
                                font=("Arial", 10))
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=20, pady=4)
            self.module_checks[key] = var

        # ===== أزرار =====
        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", fill="x", pady=10)
        make_button(btn, "💾 حفظ", self._save, "success", width=18).pack(side="right", padx=15)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", width=18).pack(side="right", padx=15)

    def _build_image_section(self, parent, r, c, label_text, field_name, current_path):
        tk.Label(parent, text=label_text, bg=c["bg"],
                 font=("Arial", 11, "bold")).grid(
            row=r, column=0, columnspan=2, sticky="w", padx=10, pady=(15, 4))
        r += 1

        frame = tk.Frame(parent, bg=c["bg"])
        frame.grid(row=r, column=0, columnspan=2, sticky="w", padx=10, pady=4)
        r += 1

        var = tk.StringVar(value=current_path or "")
        setattr(self, f"_{field_name}_var", var)

        # Path label
        path_lbl = tk.Label(frame, text=current_path or "(لا توجد صورة)", bg=c["bg"],
                            fg=c["text_muted"], font=("Arial", 9))
        path_lbl.pack(side="top", anchor="w")

        # Preview
        preview_lbl = tk.Label(frame, text="(معاينة)", bg="#f0f0f0",
                                width=40, height=3, relief="solid", borderwidth=1)
        preview_lbl.pack(side="top", anchor="w", pady=4)

        # Buttons
        bf = tk.Frame(frame, bg=c["bg"])
        bf.pack(side="top", anchor="w", pady=4)

        def _choose():
            path = filedialog.askopenfilename(
                title=f"اختر صورة {label_text}",
                filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp")]
            )
            if not path: return
            # ننسخ الصورة إلى assets/letterheads/
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            ext = os.path.splitext(path)[1]
            new_name = f"{field_name}_{ts}{ext}"
            dest = os.path.join(ASSETS_DIR, new_name)
            shutil.copy2(path, dest)
            var.set(dest)
            path_lbl.config(text=dest)
            self._show_preview(preview_lbl, dest)

        def _clear():
            var.set("")
            path_lbl.config(text="(لا توجد صورة)")
            preview_lbl.config(image="", text="(معاينة)")
            preview_lbl.image = None

        make_button(bf, "📁 اختر صورة", _choose, "info", width=14).pack(side="left", padx=4)
        make_button(bf, "🗑️ مسح", _clear, "danger", width=10).pack(side="left", padx=4)

        # عرض الصورة الحالية لو موجودة
        if current_path and os.path.exists(current_path):
            self._show_preview(preview_lbl, current_path)

        return r

    def _show_preview(self, label, path):
        try:
            from PIL import Image, ImageTk
            img = Image.open(path)
            img.thumbnail((300, 80))
            tkimg = ImageTk.PhotoImage(img)
            label.config(image=tkimg, text="")
            label.image = tkimg
        except Exception:
            label.config(text="(تعذر تحميل المعاينة)", image="")
            label.image = None

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "اسم الترويسة مطلوب", parent=self); return

        header_img = getattr(self, "_header_image_var").get()
        footer_img = getattr(self, "_footer_image_var").get()
        footer_txt = self.footer_text.get("1.0", "end").strip()
        is_default = self.is_default_var.get()

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.letterhead_id:
                cur.execute("""
                    UPDATE company_letterheads SET
                        name=?, header_image=?, footer_image=?, footer_text=?,
                        is_default=?,
                        header_logo_size=?, header_alignment=?,
                        footer_text_size=?, footer_text_alignment=?,
                        signature_size=?, signature_alignment=?, signature_spacing=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (name, header_img, footer_img, footer_txt,
                      is_default,
                      self.logo_size_var.get(), self.logo_align_var.get(),
                      self.footer_size_var.get(), self.footer_align_var.get(),
                      self.sig_size_var.get(), self.sig_align_var.get(),
                      self.sig_spacing_var.get(),
                      self.letterhead_id))
                lid = self.letterhead_id
                cur.execute("DELETE FROM letterhead_modules WHERE letterhead_id=?", (lid,))
            else:
                cur.execute("""
                    INSERT INTO company_letterheads
                    (company_id, name, header_image, footer_image, footer_text, is_default,
                     header_logo_size, header_alignment, footer_text_size, footer_text_alignment,
                     signature_size, signature_alignment, signature_spacing)
                    VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (name, header_img, footer_img, footer_txt, is_default,
                      self.logo_size_var.get(), self.logo_align_var.get(),
                      self.footer_size_var.get(), self.footer_align_var.get(),
                      self.sig_size_var.get(), self.sig_align_var.get(),
                      self.sig_spacing_var.get()))
                lid = cur.lastrowid

            # الموديولات
            for key, var in self.module_checks.items():
                if var.get():
                    cur.execute("""
                        INSERT OR IGNORE INTO letterhead_modules
                        (letterhead_id, module_key) VALUES (?, ?)
                    """, (lid, key))

            # لو افتراضي، نشيل الافتراضي من التانيين
            if is_default:
                cur.execute("""
                    UPDATE company_letterheads SET is_default=0
                    WHERE company_id=1 AND id != ?
                """, (lid,))
                cur.execute("UPDATE companies SET default_header_id=? WHERE id=1", (lid,))

            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self); return
        finally:
            conn.close()

        self.destroy()
        self.on_save()


# =====================================================================
# الشاشة الرئيسية
# =====================================================================
class CompanyLetterheadsModule:
    def __init__(self, app):
        self.app = app
        self.tree = None

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        c = get_colors()

        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x"); header.pack_propagate(False)
        tk.Label(header, text="🎨 الترويسات", bg=c["primary"], fg="white",
                 font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        tb = tk.Frame(parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "➕ جديد", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)
        make_button(tb, "⭐ افتراضي", self._make_default, "info").pack(side="right", padx=4)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)
        make_button(tb, "👁️ معاينة", self._preview, "info").pack(side="right", padx=4)

        tf = tk.Frame(parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("م", "الاسم", "علوية", "سفلية", "نص سفلي", "افتراضي", "الموديولات")
        self.tree = make_tree(tf, cols, [40, 200, 60, 60, 60, 80, 250], 20)
        self.tree.pack(fill="both", expand=True, side="right")

        bind_double_click_edit(self.tree, self._edit)
        add_context_menu(self.tree, [
            ("إضافة", self._add),
            ("تعديل", self._edit),
            ("حذف", self._delete),
            ("معاينة", self._preview),
            ("تعيين كافتراضي", self._make_default),
        ])

        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM company_letterheads WHERE company_id=1 ORDER BY id")
        rows = cur.fetchall()
        for row in rows:
            cur.execute("SELECT COUNT(*) FROM letterhead_modules WHERE letterhead_id=?", (row["id"],))
            mod_count = cur.fetchone()[0]
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["name"],
                "✓" if row["header_image"] else "-",
                "✓" if row["footer_image"] else "-",
                "✓" if row["footer_text"] else "-",
                "⭐" if row["is_default"] else "-",
                f"{mod_count} موديول",
            ))
        conn.close()

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        LetterheadDialog(self.app, self._refresh)

    def _edit(self):
        lid = self._sel()
        if not lid:
            messagebox.showinfo("تنبيه", "اختر ترويسة أولاً"); return
        LetterheadDialog(self.app, self._refresh, letterhead_id=lid)

    def _delete(self):
        lid = self._sel()
        if not lid:
            messagebox.showinfo("تنبيه", "اختر ترويسة أولاً"); return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT is_default FROM company_letterheads WHERE id=?", (lid,))
        r = cur.fetchone()
        if r and r["is_default"]:
            conn.close()
            messagebox.showwarning("تنبيه", "لا يمكن حذف الترويسة الافتراضية"); return
        if not messagebox.askyesno("تأكيد", "حذف الترويسة؟"):
            conn.close(); return
        cur.execute("DELETE FROM letterhead_modules WHERE letterhead_id=?", (lid,))
        cur.execute("DELETE FROM company_letterheads WHERE id=?", (lid,))
        conn.commit(); conn.close()
        self._refresh()


    def _preview(self):
        lid = self._sel()
        if not lid:
            messagebox.showinfo("تنبيه", "اختر ترويسة أولاً"); return
        try:
            from printing.letterhead_preview_pdf import generate_letterhead_preview
            from printing.preview_window import PrintPreviewWindow
            pdf = generate_letterhead_preview(lid)
            if not pdf: return
            PrintPreviewWindow(
                self.app, pdf_path=pdf,
                title="معاينة الترويسة",
            )
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المعاينة: {e}")

    def _make_default(self):
        lid = self._sel()
        if not lid:
            messagebox.showinfo("تنبيه", "اختر ترويسة أولاً"); return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("UPDATE company_letterheads SET is_default=0 WHERE company_id=1")
        cur.execute("UPDATE company_letterheads SET is_default=1 WHERE id=?", (lid,))
        cur.execute("UPDATE companies SET default_header_id=? WHERE id=1", (lid,))
        conn.commit(); conn.close()
        self._refresh()
        messagebox.showinfo("تم", "تم تعيين الترويسة كافتراضية")


# [LOCALIZE_v2]
