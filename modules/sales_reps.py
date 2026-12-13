# -*- coding: utf-8 -*-
"""موديول المندوبين + عمولاتهم"""
import tkinter as tk
from tkinter import ttk, messagebox
from core.ui_helpers import (
    get_colors, make_button, make_tree,
    make_searchable_combobox, generate_code_safe,
    bind_windows_shortcuts, bind_double_click_edit, add_context_menu,
    show_preview
)
from core.db import get_conn


# =====================================================================
# Dialogs
# =====================================================================
class SalesRepDialog(tk.Toplevel):
    def __init__(self, parent, on_save, rep_id=None):
        super().__init__(parent)
        self.on_save = on_save
        self.rep_id = rep_id
        self.parent = parent
        c = get_colors()

        self.title("مندوب" if not rep_id else "تعديل مندوب")
        self.geometry('1050x750')
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        self.data = {}
        if rep_id:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT * FROM sales_reps WHERE id=?", (rep_id,))
            row = cur.fetchone(); conn.close()
            if row:
                self.data = dict(row)

        # الحقول
        self.fields = {}
        row = 0

        # الكود
        tk.Label(self, text="الكود:", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.fields["code"] = tk.StringVar(value=self.data.get("code") or "")
        entry_code = tk.Entry(self, textvariable=self.fields["code"], width=30, state="readonly")
        entry_code.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        if not rep_id:
            self.fields["code"].set(generate_code_safe("sales_reps", "REP-", pad=3))
        row += 1

        # الاسم
        tk.Label(self, text="الاسم:", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.fields["name"] = tk.StringVar(value=self.data.get("name") or "")
        e = tk.Entry(self, textvariable=self.fields["name"], width=30)
        e.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        bind_windows_shortcuts(e)
        row += 1

        # الهاتف
        tk.Label(self, text="الهاتف:", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.fields["phone"] = tk.StringVar(value=self.data.get("phone") or "")
        e = tk.Entry(self, textvariable=self.fields["phone"], width=30)
        e.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        bind_windows_shortcuts(e)
        row += 1

        # الإيميل
        tk.Label(self, text="الإيميل:", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.fields["email"] = tk.StringVar(value=self.data.get("email") or "")
        e = tk.Entry(self, textvariable=self.fields["email"], width=30)
        e.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        bind_windows_shortcuts(e)
        row += 1

        # العنوان
        tk.Label(self, text="العنوان:", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.fields["address"] = tk.StringVar(value=self.data.get("address") or "")
        e = tk.Entry(self, textvariable=self.fields["address"], width=30)
        e.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        bind_windows_shortcuts(e)
        row += 1

        # نوع العمولة
        tk.Label(self, text="نوع العمولة:", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.comm_type_var = tk.StringVar()
        types_map = {"بدون": "none", "نسبة على المبيعات": "percentage", "قيمة لكل جهاز": "per_item"}
        self._types_map = types_map
        self._types_rev = {v: k for k, v in types_map.items()}
        current_type = self.data.get("commission_type") or "none"
        self.comm_type_var.set(self._types_rev.get(current_type, "بدون"))
        combo_type = ttk.Combobox(self, textvariable=self.comm_type_var,
                                   values=list(types_map.keys()), width=27, state="readonly")
        combo_type.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        row += 1

        # قيمة العمولة
        tk.Label(self, text="قيمة العمولة (نسبة % أو مبلغ):", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.fields["commission_rate"] = tk.StringVar(value=str(self.data.get("commission_rate") or 0))
        e = tk.Entry(self, textvariable=self.fields["commission_rate"], width=30)
        e.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        bind_windows_shortcuts(e)
        row += 1

        # ملاحظات
        tk.Label(self, text="ملاحظات:", bg=c["bg"]).grid(row=row, column=0, sticky="e", padx=10, pady=6)
        self.fields["notes"] = tk.StringVar(value=self.data.get("notes") or "")
        e = tk.Entry(self, textvariable=self.fields["notes"], width=30)
        e.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        bind_windows_shortcuts(e)
        row += 1

        # Active
        self.fields["is_active"] = tk.IntVar(value=int(self.data.get("is_active", 1) or 1))
        cb = tk.Checkbutton(self, text="نشط", variable=self.fields["is_active"], bg=c["bg"])
        cb.grid(row=row, column=1, sticky="w", padx=10, pady=6)
        row += 1

        # أزرار
        btn_frame = tk.Frame(self, bg=c["bg"])
        btn_frame.grid(row=row, column=0, columnspan=2, pady=20)
        make_button(btn_frame, "💾 حفظ", self._save, "success").pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger").pack(side="right", padx=10)

    def _save(self):
        name = self.fields["name"].get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "اسم المندوب مطلوب", parent=self)
            return
        try:
            rate = float(self.fields["commission_rate"].get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "قيمة العمولة يجب أن تكون رقم", parent=self)
            return

        comm_type = self._types_map.get(self.comm_type_var.get(), "none")

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.rep_id:
                cur.execute("""
                    UPDATE sales_reps
                    SET code=?, name=?, phone=?, email=?, address=?,
                        commission_type=?, commission_rate=?, notes=?, is_active=?
                    WHERE id=?
                """, (
                    self.fields["code"].get(),
                    name,
                    self.fields["phone"].get(),
                    self.fields["email"].get(),
                    self.fields["address"].get(),
                    comm_type,
                    rate,
                    self.fields["notes"].get(),
                    self.fields["is_active"].get(),
                    self.rep_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO sales_reps
                    (company_id, code, name, phone, email, address,
                     commission_type, commission_rate, notes, is_active)
                    VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.fields["code"].get(),
                    name,
                    self.fields["phone"].get(),
                    self.fields["email"].get(),
                    self.fields["address"].get(),
                    comm_type,
                    rate,
                    self.fields["notes"].get(),
                    self.fields["is_active"].get(),
                ))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
            return
        finally:
            conn.close()

        self.destroy()
        self.on_save()


class SalesRepCommissionsDialog(tk.Toplevel):
    """شاشة عمولات الأصناف المخصصة لمندوب"""
    def __init__(self, parent, rep_id, rep_name):
        super().__init__(parent)
        self.rep_id = rep_id
        self.parent = parent
        c = get_colors()

        self.title(f"عمولات الأصناف - {rep_name}")
        self.geometry('1050x750')
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        # Toolbar
        tb = tk.Frame(self, bg=c["bg"])
        tb.pack(fill="x", pady=8, padx=10)
        make_button(tb, "➕ إضافة عمولة صنف", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)

        # Tree
        tf = tk.Frame(self, bg=c["bg"])
        tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("م", "الصنف", "نوع العمولة", "القيمة")
        self.tree = make_tree(tf, cols, [50, 300, 150, 120], 20)
        self.tree.pack(fill="both", expand=True, side="right")

        bind_double_click_edit(self.tree, self._edit)
        add_context_menu(self.tree, [
            ("إضافة", self._add),
            ("تعديل", self._edit),
            ("حذف", self._delete),
        ])

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT src.*, i.name as item_name
            FROM sales_rep_commissions src
            JOIN items i ON src.item_id = i.id
            WHERE src.sales_rep_id=?
            ORDER BY src.id DESC
        """, (self.rep_id,))
        for row in cur.fetchall():
            type_ar = {"percentage": "نسبة %", "per_item": "قيمة لكل جهاز"}.get(row["commission_type"], row["commission_type"])
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["item_name"], type_ar, f"{row['commission_value']:.2f}"
            ))
        conn.close()

    def _add(self):
        CommissionLineDialog(self, self.rep_id, self._refresh)

    def _edit(self):
        sel = self.tree.selection()
        if not sel: return
        CommissionLineDialog(self, self.rep_id, self._refresh, line_id=int(sel[0]))

    def _delete(self):
        sel = self.tree.selection()
        if not sel: return
        if not messagebox.askyesno("تأكيد", "حذف العمولة؟", parent=self): return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("DELETE FROM sales_rep_commissions WHERE id=?", (int(sel[0]),))
        conn.commit(); conn.close()
        self._refresh()


class CommissionLineDialog(tk.Toplevel):
    def __init__(self, parent, rep_id, on_save, line_id=None):
        super().__init__(parent)
        self.rep_id = rep_id
        self.on_save = on_save
        self.line_id = line_id
        c = get_colors()

        self.title("عمولة صنف" if not line_id else "تعديل عمولة صنف")
        self.geometry('1050x750')
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        data = {}
        if line_id:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT * FROM sales_rep_commissions WHERE id=?", (line_id,))
            row = cur.fetchone(); conn.close()
            if row: data = dict(row)

        # تحميل الأصناف
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM items WHERE is_active=1 ORDER BY name")
        self.items = cur.fetchall()
        conn.close()

        row_idx = 0
        # الصنف
        tk.Label(self, text="الصنف:", bg=c["bg"]).grid(row=row_idx, column=0, sticky="e", padx=10, pady=8)
        self.item_var = tk.StringVar()
        item_names = [i["name"] for i in self.items]
        self._item_map = {i["name"]: i["id"] for i in self.items}
        combo_item = make_searchable_combobox(self, values=item_names, width=30)
        combo_item.grid(row=row_idx, column=1, sticky="w", padx=10, pady=8)
        if data.get("item_id"):
            for i in self.items:
                if i["id"] == data["item_id"]:
                    combo_item.set(i["name"]); break
        self._item_combo = combo_item
        row_idx += 1

        # نوع العمولة
        tk.Label(self, text="نوع العمولة:", bg=c["bg"]).grid(row=row_idx, column=0, sticky="e", padx=10, pady=8)
        self.type_var = tk.StringVar()
        types_map = {"نسبة %": "percentage", "قيمة لكل جهاز": "per_item"}
        self._types_map = types_map
        self._types_rev = {v: k for k, v in types_map.items()}
        self.type_var.set(self._types_rev.get(data.get("commission_type", "per_item"), "قيمة لكل جهاز"))
        ttk.Combobox(self, textvariable=self.type_var, values=list(types_map.keys()),
                     width=27, state="readonly").grid(row=row_idx, column=1, sticky="w", padx=10, pady=8)
        row_idx += 1

        # القيمة
        tk.Label(self, text="القيمة:", bg=c["bg"]).grid(row=row_idx, column=0, sticky="e", padx=10, pady=8)
        self.value_var = tk.StringVar(value=str(data.get("commission_value", 0)))
        e = tk.Entry(self, textvariable=self.value_var, width=30)
        e.grid(row=row_idx, column=1, sticky="w", padx=10, pady=8)
        bind_windows_shortcuts(e)
        row_idx += 1

        # أزرار
        btn_frame = tk.Frame(self, bg=c["bg"])
        btn_frame.grid(row=row_idx, column=0, columnspan=2, pady=20)
        make_button(btn_frame, "💾 حفظ", self._save, "success").pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger").pack(side="right", padx=10)

    def _save(self):
        item_name = self._item_combo.get()
        if not item_name or item_name not in self._item_map:
            messagebox.showwarning("تنبيه", "اختر صنف صحيح", parent=self)
            return
        item_id = self._item_map[item_name]
        try:
            value = float(self.value_var.get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "القيمة يجب أن تكون رقم", parent=self)
            return
        ctype = self._types_map.get(self.type_var.get(), "per_item")

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.line_id:
                cur.execute("""
                    UPDATE sales_rep_commissions
                    SET item_id=?, commission_type=?, commission_value=?
                    WHERE id=?
                """, (item_id, ctype, value, self.line_id))
            else:
                cur.execute("""
                    INSERT INTO sales_rep_commissions
                    (company_id, sales_rep_id, item_id, commission_type, commission_value)
                    VALUES (1, ?, ?, ?, ?)
                """, (self.rep_id, item_id, ctype, value))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
            return
        finally:
            conn.close()

        self.destroy()
        self.on_save()


# =====================================================================
# الشاشة الرئيسية للمندوبين
# =====================================================================
class SalesRepsModule:
    def __init__(self, app):
        self.app = app
        self.search_var = None
        self.tree = None

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        c = get_colors()

        # Header
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="👤 المندوبين", bg=c["primary"], fg="white",
                 font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        # Toolbar
        tb = tk.Frame(parent, bg=c["bg"])
        tb.pack(fill="x", pady=8, padx=10)
        make_button(tb, "➕ إضافة", self._add, "success").pack(side="right", padx=4)
        make_button(tb, "✏️ تعديل", self._edit, "warning").pack(side="right", padx=4)
        make_button(tb, "🗑️ حذف", self._delete, "danger").pack(side="right", padx=4)
        make_button(tb, "🎯 عمولات الأصناف", self._commissions, "info").pack(side="right", padx=4)
        make_button(tb, "🖨️ طباعة/Excel", self._print, "primary").pack(side="right", padx=4)
        make_button(tb, "🔄 تحديث", self._refresh, "primary").pack(side="left", padx=4)

        # Search
        search_frame = tk.Frame(parent, bg=c["bg"])
        search_frame.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(search_frame, text="🔍 بحث:", bg=c["bg"]).pack(side="right", padx=4)
        self.search_var = tk.StringVar()
        e = tk.Entry(search_frame, textvariable=self.search_var, width=40)
        e.pack(side="right", padx=4)
        bind_windows_shortcuts(e)
        self.search_var.trace_add("write", lambda *a: self._refresh())

        # Tree
        tf = tk.Frame(parent, bg=c["bg"])
        tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("ID", "الكود", "الاسم", "الهاتف", "نوع العمولة", "القيمة", "نشط")
        self.tree = make_tree(tf, cols, [50, 100, 200, 120, 150, 100, 60], 20)
        self.tree.pack(fill="both", expand=True, side="right")

        bind_double_click_edit(self.tree, self._edit)
        add_context_menu(self.tree, [
            ("إضافة", self._add),
            ("تعديل", self._edit),
            ("حذف", self._delete),
            ("عمولات الأصناف", self._commissions),
        ])

        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children():
            self.tree.delete(r)
        search = (self.search_var.get() or "").strip() if self.search_var else ""
        conn = get_conn(); cur = conn.cursor()
        sql = "SELECT * FROM sales_reps WHERE company_id=1"
        params = []
        if search:
            sql += " AND (name LIKE ? OR phone LIKE ? OR code LIKE ?)"
            params = [f"%{search}%"] * 3
        sql += " ORDER BY id DESC LIMIT 200"
        cur.execute(sql, params)
        for row in cur.fetchall():
            type_ar = {"none": "بدون", "percentage": "نسبة %", "per_item": "لكل جهاز"}.get(row["commission_type"], "-")
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"], row["phone"] or "",
                type_ar, f"{row['commission_rate'] or 0:.2f}", "✓" if row["is_active"] else "✗"
            ))
        conn.close()

    def _get_selected_id(self):
        sel = self.tree.selection()
        if not sel: return None
        return int(sel[0])

    def _add(self):
        SalesRepDialog(self.app, self._refresh)

    def _edit(self):
        rid = self._get_selected_id()
        if not rid:
            messagebox.showinfo("تنبيه", "اختر مندوب أولاً")
            return
        SalesRepDialog(self.app, self._refresh, rep_id=rid)

    def _delete(self):
        rid = self._get_selected_id()
        if not rid:
            messagebox.showinfo("تنبيه", "اختر مندوب أولاً")
            return
        if not messagebox.askyesno("تأكيد", "حذف المندوب (Soft Delete)؟"):
            return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("UPDATE sales_reps SET is_active=0 WHERE id=?", (rid,))
        conn.commit(); conn.close()
        self._refresh()

    def _commissions(self):
        rid = self._get_selected_id()
        if not rid:
            messagebox.showinfo("تنبيه", "اختر مندوب أولاً")
            return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT name FROM sales_reps WHERE id=?", (rid,))
        row = cur.fetchone(); conn.close()
        name = row["name"] if row else ""
        SalesRepCommissionsDialog(self.app, rid, name)

    def _print(self):
        try:
            from printing.pdf_base import generate_pdf_to_temp
            from printing.excel_base import export_tree_to_excel
            from printing.preview_window import PrintPreviewWindow

            pdf_path = generate_pdf_to_temp(self.tree, "المندوبين", "sales_reps")
            if not pdf_path:
                return

            PrintPreviewWindow(
                self.app,
                pdf_path=pdf_path,
                title="معاينة - المندوبين",
                on_export_excel=lambda: export_tree_to_excel(self.tree, "المندوبين", "sales_reps"),
            )
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح المعاينة: {e}")


# [LOCALIZE_v2]
