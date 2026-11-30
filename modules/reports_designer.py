# -*- coding: utf-8 -*-
"""
Factory v3 — Reports Designer (v3.0) - Part A
==============================================
- الثوابت (AVAILABLE_TABLES, RELATIONSHIPS)
- بداية كلاس ReportsDesignerModule
- دالة show()
- دالة _build_joins_section()
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button


AVAILABLE_TABLES = {
    "sales_invoices": "فواتير المبيعات",
    "sales_invoice_lines": "أسطر فواتير المبيعات",
    "sales_returns": "مرتجعات المبيعات",
    "purchase_invoices": "فواتير المشتريات",
    "purchase_invoice_lines": "أسطر فواتير المشتريات",
    "items": "الأصناف",
    "partners": "الشركاء",
    "collections": "التحصيلات",
    "supplier_payments": "مدفوعات الموردين",
    "journal_entries": "القيود اليومية",
    "journal_lines": "أسطر القيود",
    "employees": "الموظفين",
    "fixed_assets": "الأصول الثابتة",
    "stock_moves": "حركات المخزون",
}

RELATIONSHIPS = {
    "purchase_invoices": {
        "partners": {"direction": "base_to_rel", "fk": "partner_id", "ref": "id",
                     "alias": "p", "label": "partners (المورد)"},
        "collections": {"direction": "rel_to_base", "fk": "id", "ref": "invoice_id",
                        "alias": "c", "label": "collections (التحصيلات)"},
        "purchase_invoice_lines": {"direction": "rel_to_base", "fk": "id", "ref": "invoice_id",
                                    "alias": "pil", "label": "purchase_invoice_lines"},
        "journal_entries": {"direction": "base_to_rel", "fk": "journal_entry_id", "ref": "id",
                             "alias": "je", "label": "journal_entries (القيود)"},
    },
    "sales_invoices": {
        "partners": {"direction": "base_to_rel", "fk": "partner_id", "ref": "id",
                     "alias": "p", "label": "partners (العميل)"},
        "sales_invoice_lines": {"direction": "rel_to_base", "fk": "id", "ref": "invoice_id",
                                 "alias": "sil", "label": "sales_invoice_lines"},
        "journal_entries": {"direction": "base_to_rel", "fk": "journal_entry_id", "ref": "id",
                             "alias": "je", "label": "journal_entries"},
    },
    "sales_invoice_lines": {
        "items": {"direction": "base_to_rel", "fk": "item_id", "ref": "id",
                  "alias": "i", "label": "items (الصنف)"},
        "sales_invoices": {"direction": "base_to_rel", "fk": "invoice_id", "ref": "id",
                           "alias": "si", "label": "sales_invoices (الفاتورة)"},
    },
    "purchase_invoice_lines": {
        "items": {"direction": "base_to_rel", "fk": "item_id", "ref": "id",
                  "alias": "i", "label": "items (الصنف)"},
        "purchase_invoices": {"direction": "base_to_rel", "fk": "invoice_id", "ref": "id",
                              "alias": "pi", "label": "purchase_invoices (الفاتورة)"},
    },
    "collections": {
        "partners": {"direction": "base_to_rel", "fk": "partner_id", "ref": "id",
                     "alias": "p", "label": "partners (العميل)"},
        "purchase_invoices": {"direction": "base_to_rel", "fk": "invoice_id", "ref": "id",
                              "alias": "pi", "label": "purchase_invoices (الفاتورة)"},
    },
    "sales_returns": {
        "partners": {"direction": "base_to_rel", "fk": "partner_id", "ref": "id",
                     "alias": "p", "label": "partners (العميل)"},
        "sales_invoices": {"direction": "base_to_rel", "fk": "invoice_id", "ref": "id",
                           "alias": "si", "label": "sales_invoices (الفاتورة الأصلية)"},
    },
    "stock_moves": {
        "items": {"direction": "base_to_rel", "fk": "item_id", "ref": "id",
                  "alias": "i", "label": "items (الصنف)"},
        "warehouses": {"direction": "base_to_rel", "fk": "warehouse_id", "ref": "id",
                       "alias": "w", "label": "warehouses (المخزن)"},
    },
}


class ReportsDesignerModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)
        self.current_table = None
        self.joined_tables = {}
        self.selected_columns = []
        self.filters = []
        self.current_template_id = None

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.main_frame

        c = get_colors()
        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="🎨 مصمم التقارير",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold")
        ).pack(side="right", padx=20, pady=10)

        main_container = tk.Frame(parent, bg=c["bg"])
        main_container.pack(fill="both", expand=True, padx=10, pady=10)

        # شريط الأدوات العلوي
        toolbar = tk.Frame(main_container, bg=c["bg"])
        toolbar.pack(fill="x", pady=(0, 5))

        tk.Label(toolbar, text="📁 الجدول الأساسي:",
                 bg=c["bg"], fg=c["primary"],
                 font=("Arial", 11, "bold")).pack(side="right", padx=5)

        self.table_var = tk.StringVar()
        self.table_combo = ttk.Combobox(
            toolbar, textvariable=self.table_var,
            values=[f"{k} — {v}" for k, v in AVAILABLE_TABLES.items()],
            state="readonly", width=40
        )
        self.table_combo.pack(side="right", padx=5)
        self.table_combo.bind("<<ComboboxSelected>>", self._on_table_selected)

        # قسم الجداول المرتبطة
        self.joins_frame = tk.LabelFrame(
            main_container, text=" 🔗 الجداول المرتبطة ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        self.joins_frame.pack(fill="x", pady=(0, 10))

        self.join_vars = {}
        self._joins_container = tk.Frame(self.joins_frame, bg=c["bg"])
        self._joins_container.pack(fill="x")

        tk.Label(
            self._joins_container,
            text="(اختر الجدول الأساسي أولاً)",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
        ).pack(anchor="e")

        # الواجهة الرئيسية
        body = tk.Frame(main_container, bg=c["bg"])
        body.pack(fill="both", expand=True)

        left_frame = tk.LabelFrame(
            body, text=" 📋 الحقول المتاحة ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=10
        )
        left_frame.pack(side="right", fill="both", expand=True, padx=(5, 10))

        self.available_listbox = tk.Listbox(
            left_frame, bg="white", fg=c["text"],
            selectmode="extended", height=18,
            font=("Consolas", 10)
        )
        vsb_left = ttk.Scrollbar(left_frame, orient="vertical",
                                  command=self.available_listbox.yview)
        self.available_listbox.configure(yscrollcommand=vsb_left.set)
        vsb_left.pack(side="right", fill="y")
        self.available_listbox.pack(side="right", fill="both", expand=True)

        middle = tk.Frame(body, bg=c["bg"])
        middle.pack(side="right", fill="y", padx=5)

        make_button(middle, "→ إضافة", self._add_column, "success", 12).pack(pady=6)
        make_button(middle, "← إزالة", self._remove_column, "danger", 12).pack(pady=6)
        make_button(middle, "✏️ تسمية", self._rename_column, "info", 12).pack(pady=6)
        make_button(middle, "⬆️ أعلى", self._move_up, "info", 12).pack(pady=6)
        make_button(middle, "⬇️ أسفل", self._move_down, "info", 12).pack(pady=6)
        make_button(middle, "🗑️ حذف الكل", self._clear_columns, "warning", 12).pack(pady=6)

        right_frame = tk.LabelFrame(
            body, text=" ✅ الأعمدة المختارة ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=10
        )
        right_frame.pack(side="right", fill="both", expand=True, padx=(10, 5))

        self.selected_tree = ttk.Treeview(
            right_frame,
            columns=("seq", "column", "label", "source"),
            show="headings", height=18
        )
        self.selected_tree.heading("seq", text="#")
        self.selected_tree.heading("column", text="اسم العمود")
        self.selected_tree.heading("label", text="التسمية العربية")
        self.selected_tree.heading("source", text="المصدر")
        self.selected_tree.column("seq", width=40, anchor="center")
        self.selected_tree.column("column", width=130)
        self.selected_tree.column("label", width=180)
        self.selected_tree.column("source", width=100, anchor="center")

        vsb_right = ttk.Scrollbar(right_frame, orient="vertical",
                                   command=self.selected_tree.yview)
        self.selected_tree.configure(yscrollcommand=vsb_right.set)
        vsb_right.pack(side="right", fill="y")
        self.selected_tree.pack(side="right", fill="both", expand=True)

        self.selected_tree.bind("<Double-1>", lambda e: self._rename_column())

        # قسم الفلاتر
        self._build_filters_section(main_container)

        # شريط الأزرار السفلي
        bottom = tk.Frame(main_container, bg=c["bg"])
        bottom.pack(fill="x", pady=(10, 0))

        make_button(bottom, "🔍 معاينة", self._preview, "warning", 12).pack(side="right", padx=3)
        make_button(bottom, "💾 حفظ", self._save_template, "success", 12).pack(side="right", padx=3)
        make_button(bottom, "📋 القوالب", self._load_templates, "info", 12).pack(side="right", padx=3)
        make_button(bottom, "🖨️ PDF", self._export_pdf, "danger", 10).pack(side="right", padx=3)
        make_button(bottom, "📊 Excel", self._export_excel, "primary", 10).pack(side="right", padx=3)

        # إطار المعاينة
        preview_frame = tk.LabelFrame(
            main_container, text=" 📊 معاينة النتائج ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=10
        )
        preview_frame.pack(fill="both", expand=True, pady=(10, 0))

        self.preview_tree_frame = tk.Frame(preview_frame, bg=c["bg"])
        self.preview_tree_frame.pack(fill="both", expand=True)

        self.preview_tree = None
        self.preview_status = tk.Label(
            preview_frame, text="اختر جدولاً وحدد الأعمدة ثم اضغط 'معاينة'",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
        )
        self.preview_status.pack(pady=5)

    # ============================================================
    # الجداول المرتبطة
    # ============================================================
    def _build_joins_section(self):
        for w in self._joins_container.winfo_children():
            w.destroy()
        self.join_vars = {}

        relationships = RELATIONSHIPS.get(self.current_table, {})
        c = get_colors()

        if not relationships:
            tk.Label(
                self._joins_container,
                text="(لا توجد جداول مرتبطة)",
                bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
            ).pack(anchor="e")
            return

        for table_name, info in relationships.items():
            var = tk.IntVar(value=0)
            self.join_vars[table_name] = var
            cb = tk.Checkbutton(
                self._joins_container,
                text=f"  {info['label']}",
                variable=var, bg=c["bg"],
                command=lambda t=table_name: self._on_join_toggled(t)
            )
            cb.pack(anchor="e", padx=15, pady=2)

    def _on_join_toggled(self, table_name):
        if self.join_vars[table_name].get() == 1:
            self.joined_tables[table_name] = RELATIONSHIPS[self.current_table][table_name]
        else:
            if table_name in self.joined_tables:
                del self.joined_tables[table_name]
        self._reload_available_fields()

    def _on_table_selected(self, event=None):
        selected = self.table_var.get()
        if not selected:
            return

        self.current_table = selected.split(" — ")[0].strip()
        self.joined_tables = {}
        self.selected_columns = []
        self.filters = []

        self._build_joins_section()
        self._reload_available_fields()
        self._refresh_selected_tree()
        self._refresh_filters_ui()


# نهاية الجزء A

    # ============================================================
    # تحميل الحقول المتاحة
    # ============================================================
    def _reload_available_fields(self):
        if not self.current_table:
            return

        self.available_listbox.delete(0, "end")
        self._available_map = {}

        try:
            conn = get_conn()
            cur = conn.cursor()

            # حقول الجدول الأساسي
            cur.execute(f"PRAGMA table_info({self.current_table})")
            base_columns = cur.fetchall()

            self.available_listbox.insert("end", f"━━━ {self.current_table} ━━━")
            for col in base_columns:
                display = f"  {col['name']}"
                self.available_listbox.insert("end", display)
                self._available_map[display] = {
                    "sql_expr": f"{self.current_table}.{col['name']}",
                    "table": self.current_table,
                    "column": col["name"]
                }

            # حقول الجداول المرتبطة
            for tbl, info in self.joined_tables.items():
                alias = info["alias"]
                try:
                    cur.execute(f"PRAGMA table_info({tbl})")
                    cols = cur.fetchall()
                except Exception:
                    continue

                self.available_listbox.insert("end", f"━━━ 🔗 {tbl} ({alias}) ━━━")
                for col in cols:
                    display = f"  🔗 {tbl}.{col['name']}"
                    self.available_listbox.insert("end", display)
                    self._available_map[display] = {
                        "sql_expr": f"{alias}.{col['name']}",
                        "table": tbl,
                        "column": col["name"],
                        "alias": alias
                    }

            conn.close()
            self.preview_status.config(
                text=f"تم تحميل {len(self._available_map)} حقل"
            )

        except Exception as e:
            messagebox.showerror(
                "خطأ", f"تعذر تحميل الحقول:\n{e}", parent=self.app
            )

    # ============================================================
    # إضافة عمود
    # ============================================================
    def _add_column(self):
        selections = self.available_listbox.curselection()
        if not selections:
            return

        for idx in selections:
            display = self.available_listbox.get(idx)
            if display.startswith("━"):
                continue
            if display not in self._available_map:
                continue

            info = self._available_map[display]
            if any(c["sql_expr"] == info["sql_expr"] for c in self.selected_columns):
                continue

            self.selected_columns.append({
                "sql_expr": info["sql_expr"],
                "column": info["column"],
                "table": info["table"],
                "alias": info.get("alias", ""),
                "label": info["column"]
            })

        self._refresh_selected_tree()

    # ============================================================
    # تحديث جدول الأعمدة المختارة
    # ============================================================
    def _refresh_selected_tree(self):
        for item in self.selected_tree.get_children():
            self.selected_tree.delete(item)
        for idx, col in enumerate(self.selected_columns, 1):
            source = col["table"]
            if col.get("alias"):
                source = f"{col['table']} ({col['alias']})"
            self.selected_tree.insert(
                "", "end", iid=str(idx - 1),
                values=(idx, col["column"], col["label"], source)
            )

    # ============================================================
    # تسمية عربية
    # ============================================================
    def _rename_column(self):
        selection = self.selected_tree.selection()
        if not selection:
            messagebox.showwarning("تنبيه", "اختر عموداً", parent=self.app)
            return

        idx = int(selection[0])
        if idx < 0 or idx >= len(self.selected_columns):
            return

        current = self.selected_columns[idx]

        dialog = tk.Toplevel(self.app)
        dialog.title("تسمية العمود")
        dialog.geometry("400x200")
        dialog.transient(self.app)
        dialog.grab_set()

        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(dialog, text=f"العمود: {current['table']}.{current['column']}",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold")).pack(pady=15)

        tk.Label(dialog, text="التسمية العربية:", bg=c["bg"]).pack()
        label_var = tk.StringVar(value=current["label"])
        entry = tk.Entry(dialog, textvariable=label_var, width=40, font=("Arial", 12))
        entry.pack(pady=10)
        entry.select_range(0, "end")
        entry.focus_set()

        def _save():
            new_label = label_var.get().strip()
            if not new_label:
                return
            self.selected_columns[idx]["label"] = new_label
            self._refresh_selected_tree()
            dialog.destroy()

        btn_frame = tk.Frame(dialog, bg=c["bg"])
        btn_frame.pack(pady=10)
        make_button(btn_frame, "💾 حفظ", _save, "success", 15).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)

        entry.bind("<Return>", lambda e: _save())

    # ============================================================
    # إزالة عمود
    # ============================================================
    def _remove_column(self):
        selections = self.selected_tree.selection()
        if not selections:
            return
        indices = sorted([int(i) for i in selections], reverse=True)
        for i in indices:
            if 0 <= i < len(self.selected_columns):
                del self.selected_columns[i]
        self._refresh_selected_tree()

    # ============================================================
    # تحريك أعلى / أسفل
    # ============================================================
    def _move_up(self):
        sel = self.selected_tree.selection()
        if not sel:
            return
        i = int(sel[0])
        if i <= 0:
            return
        self.selected_columns[i], self.selected_columns[i-1] = (
            self.selected_columns[i-1], self.selected_columns[i]
        )
        self._refresh_selected_tree()
        self.selected_tree.selection_set(str(i-1))

    def _move_down(self):
        sel = self.selected_tree.selection()
        if not sel:
            return
        i = int(sel[0])
        if i >= len(self.selected_columns) - 1:
            return
        self.selected_columns[i], self.selected_columns[i+1] = (
            self.selected_columns[i+1], self.selected_columns[i]
        )
        self._refresh_selected_tree()
        self.selected_tree.selection_set(str(i+1))

    def _clear_columns(self):
        if not self.selected_columns:
            return
        if not messagebox.askyesno("تأكيد", "حذف كل الأعمدة؟", parent=self.app):
            return
        self.selected_columns = []
        self._refresh_selected_tree()


# نهاية الجزء B

    # ============================================================
    # بناء SQL (مع JOIN + WHERE)
    # ============================================================
    def _build_sql(self, limit=100):
        if not self.current_table or not self.selected_columns:
            return None, None, []

        select_parts = [f"{col['sql_expr']} AS `{col['label']}`"
                        for col in self.selected_columns]
        select_sql = ", ".join(select_parts)

        from_sql = f"FROM {self.current_table}"

        join_parts = []
        for tbl, info in self.joined_tables.items():
            alias = info["alias"]
            direction = info.get("direction", "base_to_rel")
            fk = info["fk"]
            ref = info.get("ref", "id")
            if direction == "base_to_rel":
                condition = f"{self.current_table}.{fk} = {alias}.{ref}"
            else:
                condition = f"{alias}.{ref} = {self.current_table}.{fk}"
            join_parts.append(f"LEFT JOIN {tbl} AS {alias} ON {condition}")

        where_parts = []
        params = []
        for f in self.filters:
            op = f["operator"]
            val = f["value"]
            col = f["sql_expr"]
            if op == "LIKE":
                where_parts.append(f"{col} LIKE ?")
                params.append(f"%{val}%")
            else:
                where_parts.append(f"{col} {op} ?")
                params.append(val)

        sql = f"SELECT {select_sql} {from_sql}"
        if join_parts:
            sql += " " + " ".join(join_parts)
        if where_parts:
            sql += " WHERE " + " AND ".join(where_parts)
        sql += f" LIMIT {limit}"

        return sql, [c["label"] for c in self.selected_columns], params

    # ============================================================
    # معاينة النتائج
    # ============================================================
    def _preview(self):
        if not self.selected_columns:
            messagebox.showwarning("تنبيه", "أضف عموداً على الأقل", parent=self.app)
            return

        try:
            sql, labels, params = self._build_sql(limit=100)
            if not sql:
                return

            conn = get_conn()
            cur = conn.cursor()
            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            if self.preview_tree:
                self.preview_tree.destroy()

            self.preview_tree = ttk.Treeview(
                self.preview_tree_frame,
                columns=labels, show="headings", height=10
            )
            for lbl in labels:
                self.preview_tree.heading(lbl, text=lbl)
                self.preview_tree.column(lbl, width=130, anchor="center")

            vsb = ttk.Scrollbar(self.preview_tree_frame, orient="vertical",
                                 command=self.preview_tree.yview)
            self.preview_tree.configure(yscrollcommand=vsb.set)
            vsb.pack(side="right", fill="y")
            self.preview_tree.pack(fill="both", expand=True)

            for row in rows:
                values = [row[i] if row[i] is not None else "-"
                         for i in range(len(labels))]
                self.preview_tree.insert("", "end", values=values)

            self.preview_status.config(text=f"تم تحميل {len(rows)} صف")

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر المعاينة:\n{e}", parent=self.app)

    # ============================================================
    # قسم الفلاتر
    # ============================================================
    def _build_filters_section(self, parent):
        c = get_colors()
        self.filters_frame = tk.LabelFrame(
            parent, text=" 🔎 الفلاتر (الشروط) ",
            bg=c["bg"], fg=c["primary"], padx=10, pady=5
        )
        self.filters_frame.pack(fill="x", pady=(10, 0))

        filter_toolbar = tk.Frame(self.filters_frame, bg=c["bg"])
        filter_toolbar.pack(fill="x")

        make_button(
            filter_toolbar, "➕ إضافة فلتر",
            self._add_filter, "success", 15
        ).pack(side="right", padx=5)

        make_button(
            filter_toolbar, "🗑️ مسح الفلاتر",
            self._clear_filters, "danger", 15
        ).pack(side="right", padx=5)

        self.filters_container = tk.Frame(self.filters_frame, bg=c["bg"])
        self.filters_container.pack(fill="x", pady=5)

        self._refresh_filters_ui()

    def _refresh_filters_ui(self):
        if not hasattr(self, "filters_container"):
            return

        for w in self.filters_container.winfo_children():
            w.destroy()

        c = get_colors()
        if not self.filters:
            tk.Label(
                self.filters_container,
                text="(لا توجد فلاتر - سيتم عرض كل البيانات)",
                bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)
            ).pack(anchor="e", pady=5)
            return

        for idx, f in enumerate(self.filters):
            row = tk.Frame(self.filters_container, bg=c["bg"])
            row.pack(fill="x", pady=2)

            tk.Label(
                row, text=f"{idx+1}. {f['column']} {f['operator']}",
                bg=c["bg"], fg=c["text"], font=("Arial", 10),
                width=30, anchor="e"
            ).pack(side="right", padx=5)

            tk.Label(
                row, text=str(f["value"]),
                bg="#f0f0f0", fg=c["primary"],
                font=("Arial", 10, "bold"), width=20, anchor="w",
                relief="sunken", padx=5
            ).pack(side="right", padx=5)

            make_button(
                row, "🗑️", lambda i=idx: self._remove_filter(i),
                "danger", 3
            ).pack(side="left", padx=5)

    def _add_filter(self):
        if not self.current_table:
            messagebox.showwarning(
                "تنبيه", "اختر الجدول الأساسي أولاً", parent=self.app
            )
            return

        if not self.selected_columns:
            messagebox.showwarning(
                "تنبيه", "أضف عموداً واحداً على الأقل أولاً", parent=self.app
            )
            return

        # الحصول على الفلتر الجديد
        result = FilterDialog(self.app, self.selected_columns).get_result()
        if result:
            self.filters.append(result)
            self._refresh_filters_ui()

    def _remove_filter(self, idx):
        if 0 <= idx < len(self.filters):
            del self.filters[idx]
            self._refresh_filters_ui()

    def _clear_filters(self):
        if not self.filters:
            return
        if not messagebox.askyesno("تأكيد", "مسح كل الفلاتر؟", parent=self.app):
            return
        self.filters = []
        self._refresh_filters_ui()


# نهاية الجزء C

    # ============================================================
    # حفظ القالب
    # ============================================================
    def _save_template(self):
        if not self.current_table:
            messagebox.showwarning(
                "تنبيه", "اختر الجدول الأساسي أولاً", parent=self.app
            )
            return

        if not self.selected_columns:
            messagebox.showwarning(
                "تنبيه", "أضف عموداً واحداً على الأقل", parent=self.app
            )
            return

        dialog = tk.Toplevel(self.app)
        dialog.title("حفظ القالب")
        dialog.geometry("450x250")
        dialog.transient(self.app)
        dialog.grab_set()

        c = get_colors()
        dialog.configure(bg=c["bg"])

        tk.Label(
            dialog, text="💾 حفظ قالب التقرير",
            bg=c["bg"], fg=c["primary"], font=("Arial", 14, "bold")
        ).pack(pady=15)

        tk.Label(dialog, text="اسم القالب *:", bg=c["bg"]).pack(anchor="e", padx=20)
        name_var = tk.StringVar(value=f"تقرير {self.current_table}")
        tk.Entry(dialog, textvariable=name_var, width=40, font=("Arial", 11)).pack(pady=5)

        tk.Label(dialog, text="الوصف:", bg=c["bg"]).pack(anchor="e", padx=20, pady=(10, 0))
        desc_var = tk.StringVar()
        tk.Entry(dialog, textvariable=desc_var, width=40, font=("Arial", 11)).pack(pady=5)

        def _do_save():
            name = name_var.get().strip()
            if not name:
                messagebox.showwarning("تنبيه", "أدخل اسم القالب", parent=dialog)
                return

            try:
                layout = {
                    "base_table": self.current_table,
                    "columns": [
                        {
                            "sql_expr": col["sql_expr"],
                            "column": col["column"],
                            "table": col["table"],
                            "alias": col.get("alias", ""),
                            "label": col["label"]
                        }
                        for col in self.selected_columns
                    ],
                    "joins": [
                        {
                            "table": tbl,
                            "alias": info["alias"],
                            "direction": info.get("direction", "base_to_rel"),
                            "fk": info["fk"],
                            "ref": info.get("ref", "id")
                        }
                        for tbl, info in self.joined_tables.items()
                    ],
                    "filters": self.filters
                }
                layout_json = json.dumps(layout, ensure_ascii=False)
                filters_json = json.dumps(self.filters, ensure_ascii=False)

                conn = get_conn()
                cur = conn.cursor()
                cur.execute("""
                    SELECT MAX(CAST(SUBSTR(code, 5) AS INTEGER))
                    FROM report_templates
                    WHERE company_id=? AND code LIKE 'RPT-%'
                """, (self.company_id,))
                max_n = cur.fetchone()[0] or 0
                code = f"RPT-{str(max_n + 1).zfill(3)}"

                cur.execute("""
                    INSERT INTO report_templates (
                        company_id, code, name, module_key,
                        description, layout_json, default_filters_json,
                        is_active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """, (
                    self.company_id, code, name, self.current_table,
                    desc_var.get(), layout_json, filters_json
                ))
                conn.commit()
                conn.close()

                messagebox.showinfo(
                    "نجاح",
                    f"تم حفظ القالب '{name}' بكود {code}",
                    parent=self.app
                )
                dialog.destroy()

            except Exception as e:
                messagebox.showerror(
                    "خطأ", f"فشل الحفظ:\n{e}", parent=dialog
                )

        btn_frame = tk.Frame(dialog, bg=c["bg"])
        btn_frame.pack(pady=20)
        make_button(btn_frame, "💾 حفظ", _do_save, "success", 15).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", dialog.destroy, "danger", 15).pack(side="right", padx=10)

    # ============================================================
    # تحميل القوالب
    # ============================================================
    def _load_templates(self):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT id, code, name, module_key, description, layout_json
                FROM report_templates
                WHERE company_id=? AND is_deleted=0 AND is_active=1
                ORDER BY id DESC
            """, (self.company_id,))
            templates = cur.fetchall()
            conn.close()

            if not templates:
                messagebox.showinfo(
                    "معلومة",
                    "لا توجد قوالب محفوظة بعد.\n"
                    "قم بتصميم تقرير ثم اضغط 'حفظ'.",
                    parent=self.app
                )
                return

            dialog = tk.Toplevel(self.app)
            dialog.title("القوالب المحفوظة")
            dialog.geometry("700x400")
            dialog.transient(self.app)
            dialog.grab_set()

            c = get_colors()
            dialog.configure(bg=c["bg"])

            tk.Label(
                dialog, text="📋 القوالب المحفوظة",
                bg=c["bg"], fg=c["primary"], font=("Arial", 14, "bold")
            ).pack(pady=10)

            tree = ttk.Treeview(
                dialog,
                columns=("code", "name", "module", "desc"),
                show="headings", height=12
            )
            tree.heading("code", text="الكود")
            tree.heading("name", text="الاسم")
            tree.heading("module", text="الجدول")
            tree.heading("desc", text="الوصف")
            tree.column("code", width=80, anchor="center")
            tree.column("name", width=200)
            tree.column("module", width=150)
            tree.column("desc", width=200)

            vsb = ttk.Scrollbar(dialog, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=vsb.set)
            vsb.pack(side="right", fill="y")
            tree.pack(fill="both", expand=True, padx=10, pady=5)

            for t in templates:
                tree.insert("", "end", iid=str(t["id"]), values=(
                    t["code"], t["name"],
                    t["module_key"] or "-",
                    t["description"] or "-"
                ))

            def _load_selected():
                sel = tree.selection()
                if not sel:
                    messagebox.showwarning("تنبيه", "اختر قالباً", parent=dialog)
                    return

                tpl_id = int(sel[0])
                tpl = next((t for t in templates if t["id"] == tpl_id), None)
                if not tpl:
                    return

                try:
                    layout = json.loads(tpl["layout_json"] or "{}")
                    self._apply_layout(layout)
                    self.current_template_id = tpl_id
                    dialog.destroy()
                    messagebox.showinfo(
                        "نجاح",
                        f"تم تحميل القالب '{tpl['name']}'",
                        parent=self.app
                    )
                except Exception as e:
                    messagebox.showerror(
                        "خطأ", f"فشل تحميل القالب:\n{e}", parent=dialog
                    )

            def _delete_selected():
                sel = tree.selection()
                if not sel:
                    return
                if not messagebox.askyesno("تأكيد", "حذف القالب؟", parent=dialog):
                    return

                tpl_id = int(sel[0])
                conn = get_conn()
                cur = conn.cursor()
                cur.execute("UPDATE report_templates SET is_deleted=1 WHERE id=?", (tpl_id,))
                conn.commit()
                conn.close()
                tree.delete(sel[0])
                messagebox.showinfo("نجاح", "تم الحذف", parent=dialog)

            btn_frame = tk.Frame(dialog, bg=c["bg"])
            btn_frame.pack(pady=10)

            make_button(btn_frame, "📥 تحميل", _load_selected, "success", 15).pack(side="right", padx=5)
            make_button(btn_frame, "🗑️ حذف", _delete_selected, "danger", 15).pack(side="right", padx=5)
            make_button(btn_frame, "❌ إغلاق", dialog.destroy, "info", 15).pack(side="right", padx=5)

        except Exception as e:
            messagebox.showerror(
                "خطأ", f"تعذر تحميل القوالب:\n{e}", parent=self.app
            )

    def _apply_layout(self, layout):
        base_table = layout.get("base_table", "")
        if not base_table:
            return

        self.current_table = base_table
        display_value = f"{base_table} — {AVAILABLE_TABLES.get(base_table, '')}"
        self.table_var.set(display_value)

        self.joined_tables = {}
        self._build_joins_section()

        for j in layout.get("joins", []):
            tbl = j.get("table")
            if tbl and tbl in RELATIONSHIPS.get(base_table, {}):
                self.joined_tables[tbl] = RELATIONSHIPS[base_table][tbl]
                if tbl in self.join_vars:
                    self.join_vars[tbl].set(1)

        self._reload_available_fields()

        self.selected_columns = []
        for col in layout.get("columns", []):
            self.selected_columns.append({
                "sql_expr": col.get("sql_expr", ""),
                "column": col.get("column", ""),
                "table": col.get("table", ""),
                "alias": col.get("alias", ""),
                "label": col.get("label", "")
            })
        self._refresh_selected_tree()

        self.filters = layout.get("filters", [])
        self._refresh_filters_ui()

    # ============================================================
    # تصدير PDF
    # ============================================================
    def _export_pdf(self):
        if not self.selected_columns:
            messagebox.showwarning("تنبيه", "أضف عموداً على الأقل", parent=self.app)
            return

        try:
            from printing.pdf_base import build_document, get_company_info
        except ImportError:
            messagebox.showerror(
                "خطأ", "مكتبة الطباعة غير متوفرة", parent=self.app
            )
            return

        try:
            sql, labels, params = self._build_sql(limit=10000)
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            if not rows:
                messagebox.showinfo(
                    "معلومة", "لا توجد بيانات للتصدير", parent=self.app
                )
                return

            # تحويل البيانات إلى قائمة dicts (labels كمفاتيح)
            lines_data = []
            for row in rows:
                line = {}
                for i, lbl in enumerate(labels):
                    line[lbl] = row[i] if row[i] is not None else ""
                lines_data.append(line)

            # الأعمدة: list of (key, header, width)
            lines_columns = [(lbl, lbl, 30) for lbl in labels]

            # الحقول الإضافية (header)
            header_fields = [
                ("الجدول الأساسي", self.current_table),
                ("عدد الصفوف", str(len(rows))),
                ("تاريخ الإنشاء", datetime.now().strftime("%Y-%m-%d %H:%M")),
            ]

            # جلب معلومات الشركة
            conn = get_conn()
            company_info = get_company_info(self.company_id, conn)
            conn.close()

            # استدعاء الدالة بالتوقيع الصحيح
            import os
            import tempfile
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            temp_dir = tempfile.gettempdir()
            filename = os.path.join(temp_dir, f"custom_report_{timestamp}.pdf")

            pdf_path = build_document(
                company_info=company_info,
                doc_title="تقرير مخصص",
                doc_header_fields=header_fields,
                lines_data=lines_data,
                lines_columns=lines_columns,
                totals_data=None,
                signatures=None,
                filename=filename
            )

            if pdf_path and os.path.exists(pdf_path):
                os.startfile(pdf_path)
            else:
                messagebox.showerror(
                    "خطأ", "تم إنشاء التقرير لكن الملف غير موجود.", parent=self.app
                )

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror(
                "خطأ", f"فشل التصدير:\n{e}", parent=self.app
            )

    # ============================================================
    # تصدير Excel
    # ============================================================
    def _export_excel(self):
        if not self.selected_columns:
            messagebox.showwarning("تنبيه", "أضف عموداً واحداً على الأقل", parent=self.app)
            return

        try:
            import openpyxl
            from tkinter import filedialog
        except ImportError:
            messagebox.showerror(
                "خطأ", "مكتبة openpyxl غير مثبتة", parent=self.app
            )
            return

        try:
            sql, labels, params = self._build_sql(limit=10000)
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(sql, params)
            rows = cur.fetchall()
            conn.close()

            if not rows:
                messagebox.showinfo(
                    "معلومة", "لا توجد بيانات للتصدير", parent=self.app
                )
                return

            file_path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                filetypes=[("Excel", "*.xlsx")],
                initialfile=f"report_{self.current_table}.xlsx"
            )
            if not file_path:
                return

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "تقرير مخصص"

            ws.append(labels)
            for cell in ws[1]:
                cell.font = openpyxl.styles.Font(bold=True)
                cell.fill = openpyxl.styles.PatternFill(
                    start_color="1F4E79", end_color="1F4E79"
                )
                cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")

            for row in rows:
                ws.append([row[i] if row[i] is not None else ""
                           for i in range(len(labels))])

            wb.save(file_path)
            messagebox.showinfo(
                "نجاح", f"تم الحفظ في:\n{file_path}", parent=self.app
            )

        except Exception as e:
            messagebox.showerror(
                "خطأ", f"فشل التصدير:\n{e}", parent=self.app
            )


# ============================================================
# نافذة إضافة فلتر
# ============================================================
class FilterDialog(tk.Toplevel):
    def __init__(self, app, selected_columns):
        super().__init__(app)
        self.app = app
        self.selected_columns = selected_columns
        self.result = None

        c = get_colors()
        self.configure(bg=c["bg"])
        self.title("إضافة فلتر")
        self.geometry("500x380")
        self.transient(app)
        self.grab_set()

        tk.Label(
            self, text="➕ إضافة فلتر جديد",
            bg=c["bg"], fg=c["primary"],
            font=("Arial", 14, "bold")
        ).pack(pady=15)

        tk.Label(self, text="الحقل:", bg=c["bg"]).pack(anchor="e", padx=20)
        self.column_var = tk.StringVar()
        column_options = [f"{c['label']} ({c['column']})"
                          for c in selected_columns]
        self.column_combo = ttk.Combobox(
            self, textvariable=self.column_var,
            values=column_options, state="readonly", width=45
        )
        self.column_combo.pack(pady=5)
        if column_options:
            self.column_combo.current(0)

        tk.Label(self, text="العملية:", bg=c["bg"]).pack(anchor="e", padx=20, pady=(10, 0))
        self.operator_var = tk.StringVar(value="=")
        ttk.Combobox(
            self, textvariable=self.operator_var,
            values=["=", "!=", ">", ">=", "<", "<=", "LIKE"],
            state="readonly", width=20
        ).pack(pady=5)

        tk.Label(self, text="القيمة:", bg=c["bg"]).pack(anchor="e", padx=20, pady=(10, 0))
        self.value_var = tk.StringVar()
        tk.Entry(self, textvariable=self.value_var, width=45).pack(pady=5)

        btn_frame = tk.Frame(self, bg=c["bg"])
        btn_frame.pack(pady=20)

        make_button(btn_frame, "💾 إضافة", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _save(self):
        col_display = self.column_var.get()
        if not col_display:
            messagebox.showwarning("تنبيه", "اختر حقلاً", parent=self)
            return

        label = col_display.split(" (")[0]
        col = next((c for c in self.selected_columns if c["label"] == label), None)
        if not col:
            return

        val = self.value_var.get().strip()
        if not val:
            messagebox.showwarning("تنبيه", "أدخل قيمة", parent=self)
            return

        self.result = {
            "column": col["label"],
            "sql_expr": col["sql_expr"],
            "operator": self.operator_var.get(),
            "value": val
        }
        self.destroy()

    def get_result(self):
        self.wait_window()
        return self.result


# نهاية الجزء D