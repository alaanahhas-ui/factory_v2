# -*- coding: utf-8 -*-
"""
Factory v3 — Item Serials Module (v4.0)
=========================================
إدارة السيريالات (Serial Numbers) — Odoo Style.

الميزات:
- List Screen (بحث + فلترة بالحالة + بالمخزن)
- إضافة سيريال واحد (Dialog)
- إضافة مجموعة (Bulk) — بادئة + from/to + padding
- استيراد Excel/CSV (XLSX / CSV)
- تعديل / حذف (حماية للـ sold)
- تصدير CSV

Author: Factory v3 Team
Date: 2026-10-24
Version: 4.0
"""
import csv
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    bind_windows_shortcuts, attach_standard_events, build_standard_screen,
)


STATUS_LABELS = {
    "in_stock": "في المخزن",
    "sold": "مبيع",
    "returned": "مرتجع",
    "scrap": "تالف",
    "delivered": "تم التسليم",
    "reserved": "محجوز",
}

STATUS_COLORS = {
    "in_stock": "#2ecc71",
    "sold": "#e74c3c",
    "returned": "#f39c12",
    "scrap": "#7f8c8d",
    "delivered": "#3498db",
    "reserved": "#9b59b6",
}


# ============================================================
# MAIN MODULE
# ============================================================
class ItemSerialsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        c = get_colors()

        header = tk.Frame(parent, bg=c["primary"], height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header, text="🔖 إدارة السيريالات",
            bg=c["primary"], fg="white",
            font=("Arial", 16, "bold"),
        ).pack(side="right", padx=20, pady=10)

        ItemSerialsTab(self.app, self.company_id, parent).build()


# ============================================================
# LIST TAB
# ============================================================
class ItemSerialsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self.search_var = None
        self.status_label = None
        self._all_rows = []
        self._filter_status_var = None
        self._filter_wh_var = None
        self._filter_item_var = None
        self._status_map = {"all": None}
        self._wh_map = {"all": None}
        self._item_map = {"all": None}

    def build(self):
        c = get_colors()

        # ============ Toolbar ============
        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        # Search
        tk.Label(toolbar, text="🔍 بحث:", bg=c["bg"]).pack(side="left", padx=4)
        self.search_var = tk.StringVar()
        e = tk.Entry(toolbar, textvariable=self.search_var, width=25)
        e.pack(side="left", padx=4)
        bind_windows_shortcuts(e)
        self.search_var.trace_add("write", lambda *a: self._refresh())

        # Filters
        tk.Label(toolbar, text="الحالة:", bg=c["bg"]).pack(side="left", padx=(15, 4))
        self._filter_status_var = tk.StringVar(value="all")
        status_combo = ttk.Combobox(
            toolbar, textvariable=self._filter_status_var,
            values=["all"] + list(STATUS_LABELS.keys()),
            state="readonly", width=12,
        )
        status_combo.pack(side="left", padx=4)
        status_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        tk.Label(toolbar, text="المخزن:", bg=c["bg"]).pack(side="left", padx=(15, 4))
        self._filter_wh_var = tk.StringVar(value="all")
        self._wh_combo = ttk.Combobox(
            toolbar, textvariable=self._filter_wh_var,
            state="readonly", width=18,
        )
        self._wh_combo.pack(side="left", padx=4)
        self._wh_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        # Buttons (left = refresh)
        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 10).pack(side="left", padx=4)
        make_button(toolbar, "📤 تصدير", self._export_csv, "info", 10).pack(side="left", padx=4)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 10).pack(side="left", padx=4)

        # Buttons (right = actions)
        make_button(toolbar, "➕ إضافة", self._add, "success", 12).pack(side="right", padx=3)
        make_button(toolbar, "🔢 إضافة مجموعة", self._add_bulk, "success", 15).pack(side="right", padx=3)
        make_button(toolbar, "📥 استيراد Excel", self._import_excel, "info", 15).pack(side="right", padx=3)
        make_button(toolbar, "✏️ تعديل", self._edit, "warning", 10).pack(side="right", padx=3)
        make_button(toolbar, "🗑️ حذف", self._delete, "danger", 10).pack(side="right", padx=3)

        # ============ Tree ============
        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("م", "السيريال", "الصنف", "المخزن", "الحالة", "التكلفة", "تاريخ الإضافة", "ملاحظات")
        widths = [50, 160, 240, 130, 100, 100, 130, 200]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())

        # ============ Status bar ============
        status_frame = tk.Frame(self.parent, bg=c["bg"])
        status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            status_frame, text="", bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", pady=4)

        self._load_filters()
        self._refresh()

    def _load_filters(self):
        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT id, name FROM warehouses
            WHERE company_id=? AND is_deleted=0
            ORDER BY name
        """, (self.company_id,))
        self._wh_map = {"all": None}
        for r in cur.fetchall():
            self._wh_map[r["name"]] = r["id"]
        self._wh_combo["values"] = ["all"] + list(self._wh_map.keys())[1:]
        self._wh_combo.set("all")

        conn.close()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()

        sql = """
            SELECT s.id, s.serial_no, s.status, s.unit_cost, s.created_at, s.notes,
                   i.code AS item_code, i.name AS item_name,
                   w.name AS wh_name
            FROM item_serials s
            LEFT JOIN items i ON s.item_id = i.id
            LEFT JOIN warehouses w ON s.warehouse_id = w.id
            WHERE s.company_id=? AND s.is_deleted=0
        """
        params = [self.company_id]

        # Filter by status
        st = self._filter_status_var.get() if self._filter_status_var else "all"
        if st != "all" and st in STATUS_LABELS:
            sql += " AND s.status = ?"
            params.append(st)

        # Filter by warehouse
        wh_val = self._filter_wh_var.get() if self._filter_wh_var else "all"
        if wh_val != "all" and wh_val in self._wh_map and self._wh_map[wh_val]:
            sql += " AND s.warehouse_id = ?"
            params.append(self._wh_map[wh_val])

        sql += " ORDER BY s.id DESC LIMIT 2000"

        cur.execute(sql, params)
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        self._render(self._all_rows)
        if self.status_label:
            self.status_label.config(text=f"إجمالي: {len(self._all_rows)} سيريال")

    def _render(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)

        search = (self.search_var.get() or "").strip().lower() if self.search_var else ""
        for row in rows:
            label = f"{row['item_code'] or ''} - {row['item_name'] or ''}"
            if search and (search not in (row["serial_no"] or "").lower()
                           and search not in label.lower()):
                continue
            self.tree.insert(
                "", "end", iid=row["id"],
                values=(
                    row["id"],
                    row["serial_no"] or "",
                    label,
                    row["wh_name"] or "-",
                    STATUS_LABELS.get(row["status"], row["status"]),
                    f"{row['unit_cost'] or 0:,.2f}",
                    (row["created_at"] or "")[:19],
                    (row["notes"] or "")[:50],
                ),
            )

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        SerialDialog(self.app, self.company_id, self._refresh)

    def _add_bulk(self):
        BulkSerialDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر سيريالاً أولاً", parent=self.app)
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT status, production_receipt_id FROM item_serials WHERE id=?",
            (iid,))
        r = cur.fetchone()
        conn.close()
        if r and r["status"] == "reserved" and r["production_receipt_id"]:
            messagebox.showwarning(
                "تنبيه",
                "هذا السيريال محجوز لإيصال إنتاج. عدّل الإيصال من مديول الإنتاج.",
                parent=self.app,
            )
            return
        if r and r["status"] in ("sold", "delivered"):
            messagebox.showwarning(
                "تنبيه",
                f"لا يمكن تعديل سيريال حالته: {STATUS_LABELS.get(r['status'], r['status'])}",
                parent=self.app,
            )
            return
        SerialDialog(self.app, self.company_id, self._refresh, serial_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر سيريالاً أولاً", parent=self.app)
            return
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT serial_no, status, production_receipt_id "
            "FROM item_serials WHERE id=?",
            (iid,))
        r = cur.fetchone()
        if not r:
            conn.close()
            return
        if r["status"] == "reserved" and r["production_receipt_id"]:
            conn.close()
            messagebox.showwarning(
                "تنبيه",
                "هذا السيريال محجوز لإيصال إنتاج. عدّل الإيصال من مديول الإنتاج.",
                parent=self.app,
            )
            return
        if r["status"] in ("sold", "delivered"):
            conn.close()
            messagebox.showwarning(
                "تنبيه",
                f"لا يمكن حذف سيريال حالته: {STATUS_LABELS.get(r['status'], r['status'])}",
                parent=self.app,
            )
            return
        if not messagebox.askyesno(
            "تأكيد",
            f"حذف السيريال {r['serial_no']}؟\n(حذف منطقي)",
            parent=self.app,
        ):
            conn.close()
            return
        try:
            cur.execute(
                "UPDATE item_serials SET is_deleted=1 WHERE id=?",
                (iid,),
            )
            conn.commit()
            conn.close()
            self._refresh()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self.app)

    def _import_excel(self):
        """استيراد من Excel/CSV"""
        path = filedialog.askopenfilename(
            title="اختر ملف Excel/CSV",
            filetypes=[
                ("Excel", "*.xlsx *.xls"),
                ("CSV", "*.csv"),
                ("All", "*.*"),
            ],
        )
        if not path:
            return
        try:
            ImportDialog(self.app, self.company_id, path, self._refresh)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)

    def _print(self):
        # [P02] Print Serials
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "إدارة السيريالات", "serials", self.company_id)

    def _export_csv(self):
        if not self._all_rows:
            messagebox.showinfo("تنبيه", "لا توجد بيانات", parent=self.app)
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile=f"item_serials_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow([
                    "ID", "السيريال", "الصنف", "المخزن", "الحالة",
                    "التكلفة", "تاريخ الإضافة", "ملاحظات",
                ])
                for row in self._all_rows:
                    w.writerow([
                        row["id"], row["serial_no"], 
                        f"{row['item_code'] or ''} - {row['item_name'] or ''}",
                        row["wh_name"] or "",
                        STATUS_LABELS.get(row["status"], row["status"]),
                        row["unit_cost"] or 0,
                        (row["created_at"] or "")[:19],
                        row["notes"] or "",
                    ])
            messagebox.showinfo("تم", f"تم التصدير إلى:\n{path}", parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ============================================================
# SERIAL DIALOG (Add/Edit Single)
# ============================================================
class SerialDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, serial_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.serial_id = serial_id

        c = get_colors()
        setup_dynamic_window(
            self,
            "تعديل سيريال" if serial_id else "إضافة سيريال",
            600, 550,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._item_map = {}
        self._wh_map = {}

        self._build(c)
        self._load_lookups()
        if serial_id:
            self._load_serial(serial_id)

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0

        # الصنف
        tk.Label(f, text="الصنف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_var = tk.StringVar()
        self.item_combo = ttk.Combobox(f, textvariable=self.item_var, state="readonly", width=40)
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        # السيريال
        tk.Label(f, text="السيريال *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.serial_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.serial_var, width=40)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(e)
        r += 1

        # المخزن
        tk.Label(f, text="المخزن *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(f, textvariable=self.wh_var, state="readonly", width=40)
        self.wh_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        # التكلفة
        tk.Label(f, text="التكلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value="0")
        cost_entry = tk.Entry(f, textvariable=self.cost_var, width=20)
        cost_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        bind_windows_shortcuts(cost_entry)
        r += 1

        # الحالة
        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.status_var = tk.StringVar(value="in_stock")
        ttk.Combobox(
            f, textvariable=self.status_var,
            values=list(STATUS_LABELS.keys()),
            state="readonly", width=20,
        ).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        # ملاحظات
        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=45, height=3)
        self.notes_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        # أزرار
        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=4, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name, cost FROM items
            WHERE company_id=? AND is_deleted=0 AND is_active=1
              AND has_serial=1
            ORDER BY code
        """, (self.company_id,))
        self._item_map = {}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self._item_map[label] = {
                "id": r["id"],
                "code": r["code"],
                "name": r["name"],
                "cost": float(r["cost"] or 0),
            }
        self.item_combo["values"] = list(self._item_map.keys())

        cur.execute("""
            SELECT id, name FROM warehouses
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        self.wh_combo["values"] = list(self._wh_map.keys())
        if self._wh_map:
            self.wh_combo.current(0)

        conn.close()

    def _on_item_change(self):
        """يحدّث التكلفة الافتراضية من الصنف"""
        item_label = self.item_var.get()
        if item_label in self._item_map:
            item = self._item_map[item_label]
            if not self.cost_var.get() or self.cost_var.get() == "0":
                self.cost_var.set(str(item["cost"]))

    def _load_serial(self, sid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM item_serials WHERE id=?", (sid,))
        r = cur.fetchone()
        if not r:
            conn.close()
            self.destroy()
            return

        self.serial_var.set(r["serial_no"] or "")
        self.cost_var.set(str(r["unit_cost"] or 0))
        self.status_var.set(r["status"] or "in_stock")
        if r["notes"]:
            self.notes_text.insert("1.0", r["notes"])

        # Item
        for label, info in self._item_map.items():
            if info["id"] == r["item_id"]:
                self.item_var.set(label)
                break

        # Wh
        for name, wid in self._wh_map.items():
            if wid == r["warehouse_id"]:
                self.wh_var.set(name)
                break

        conn.close()

    def _save(self):
        item_label = self.item_var.get()
        serial = self.serial_var.get().strip()
        wh_label = self.wh_var.get()

        if not item_label or item_label not in self._item_map:
            messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
            return
        if not serial:
            messagebox.showwarning("تنبيه", "السيريال مطلوب", parent=self)
            return
        if not wh_label or wh_label not in self._wh_map:
            messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
            return

        try:
            cost = float(self.cost_var.get() or 0)
        except ValueError:
            cost = 0.0

        item_id = self._item_map[item_label]["id"]
        wh_id = self._wh_map[wh_label]

        conn = get_conn()
        cur = conn.cursor()
        try:
            # تحقق من عدم التكرار
            cur.execute("""
                SELECT id FROM item_serials
                WHERE company_id=? AND serial_no=? AND is_deleted=0
                  AND (id != ? OR ? IS NULL)
            """, (self.company_id, serial, self.serial_id or 0, self.serial_id))
            dup = cur.fetchone()
            if dup:
                conn.close()
                messagebox.showerror(
                    "خطأ",
                    f"السيريال '{serial}' موجود بالفعل (ID={dup['id']})",
                    parent=self,
                )
                return

            notes = self.notes_text.get("1.0", "end").strip()

            if self.serial_id:
                cur.execute("""
                    UPDATE item_serials SET
                        serial_no=?, item_id=?, warehouse_id=?, unit_cost=?,
                        status=?, notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    serial, item_id, wh_id, cost, self.status_var.get(),
                    notes or None, self.serial_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO item_serials
                    (company_id, item_id, serial_no, warehouse_id, unit_cost,
                     status, notes)
                    VALUES (?,?,?,?,?,?,?)
                """, (
                    self.company_id, item_id, serial, wh_id, cost,
                    self.status_var.get(), notes or None,
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم حفظ السيريال", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# BULK SERIAL DIALOG
# ============================================================
class BulkSerialDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(self, "إضافة مجموعة سيريالات", 700, 650)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._item_map = {}
        self._wh_map = {}

        self._build(c)
        self._load_lookups()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0

        # الصنف
        tk.Label(f, text="الصنف *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.item_var = tk.StringVar()
        self.item_combo = ttk.Combobox(f, textvariable=self.item_var, state="readonly", width=40)
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=5)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        # المخزن
        tk.Label(f, text="المخزن *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(f, textvariable=self.wh_var, state="readonly", width=40)
        self.wh_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=5)
        r += 1

        # التكلفة
        tk.Label(f, text="التكلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.cost_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        # البادئة
        tk.Label(f, text="البادئة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.prefix_var = tk.StringVar(value="SN-")
        tk.Entry(f, textvariable=self.prefix_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        # من / إلى
        tk.Label(f, text="من رقم *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.from_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.from_var, width=15).grid(row=r, column=1, sticky="w", padx=5, pady=5)

        tk.Label(f, text="إلى رقم *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=5)
        self.to_var = tk.StringVar(value="10")
        tk.Entry(f, textvariable=self.to_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=5)
        r += 1

        # Padding
        tk.Label(f, text="عدد الأصفار:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=5)
        self.padding_var = tk.StringVar(value="3")
        ttk.Combobox(
            f, textvariable=self.padding_var,
            values=["0", "1", "2", "3", "4", "5"], width=5, state="readonly",
        ).grid(row=r, column=1, sticky="w", padx=5, pady=5)
        r += 1

        # معاينة
        tk.Label(f, text="معاينة:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=5)
        self.preview_text = tk.Text(f, width=50, height=6, bg="#f0f0f0", state="disabled")
        self.preview_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=5)
        r += 1

        # تحديث المعاينة عند التغيير
        for var in [self.prefix_var, self.from_var, self.to_var, self.padding_var]:
            var.trace_add("write", lambda *a: self._update_preview())

        # أزرار
        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=4, pady=20)
        make_button(btn, "💾 إنشاء", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name, cost FROM items
            WHERE company_id=? AND is_deleted=0 AND is_active=1
              AND has_serial=1
            ORDER BY code
        """, (self.company_id,))
        self._item_map = {}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self._item_map[label] = {
                "id": r["id"], "cost": float(r["cost"] or 0),
            }
        self.item_combo["values"] = list(self._item_map.keys())

        cur.execute("""
            SELECT id, name FROM warehouses
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            ORDER BY name
        """, (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        self.wh_combo["values"] = list(self._wh_map.keys())
        if self._wh_map:
            self.wh_combo.current(0)

        conn.close()

    def _on_item_change(self):
        item_label = self.item_var.get()
        if item_label in self._item_map:
            item = self._item_map[item_label]
            if not self.cost_var.get() or self.cost_var.get() == "0":
                self.cost_var.set(str(item["cost"]))

            # [Script 102] Auto-Generate Next Serial Pattern
            try:
                conn = get_conn()
                cur = conn.cursor()
                # Get the last serial for this item
                cur.execute("""SELECT serial_no FROM item_serials 
                              WHERE company_id=? AND item_id=? AND is_deleted=0 
                              ORDER BY id DESC LIMIT 1""", (self.company_id, item["id"]))
                last_serial_row = cur.fetchone()
                conn.close()

                prefix = "SN-"
                next_num = 1
                padding = 3

                if last_serial_row:
                    last_serial = last_serial_row["serial_no"]
                    # Extract trailing digits and prefix
                    import re
                    match = re.match(r'^(.*?)(\d+)$', last_serial)
                    if match:
                        prefix = match.group(1)
                        num_str = match.group(2)
                        next_num = int(num_str) + 1
                        padding = len(num_str) # Keep same padding

                self.prefix_var.set(prefix)
                self.from_var.set(str(next_num))
                self.to_var.set(str(next_num + 9)) # Suggest 10 items by default
                self.padding_var.set(str(padding))
                self._update_preview()
            except Exception as e:
                print(f"Auto-serial generation error: {e}")

    def _update_preview(self):
        try:
            prefix = self.prefix_var.get()
            f = int(self.from_var.get() or 1)
            t = int(self.to_var.get() or 1)
            padding = int(self.padding_var.get() or 0)

            if t < f:
                self.preview_text.config(state="normal")
                self.preview_text.delete("1.0", "end")
                self.preview_text.insert("1.0", "⚠️ (إلى رقم < من رقم)")
                self.preview_text.config(state="disabled")
                return

            count = t - f + 1
            if count > 1000:
                self.preview_text.config(state="normal")
                self.preview_text.delete("1.0", "end")
                self.preview_text.insert("1.0", f"⚠️ عدد كبير: {count} سيريال (>1000)")
                self.preview_text.config(state="disabled")
                return

            serials = [f"{prefix}{str(i).zfill(padding)}" for i in range(f, t + 1)]
            display = ", ".join(serials[:10])
            if count > 10:
                display += f"\n... (+{count - 10} آخر)"
            display = f"[{count} سيريال]\n" + display

            self.preview_text.config(state="normal")
            self.preview_text.delete("1.0", "end")
            self.preview_text.insert("1.0", display)
            self.preview_text.config(state="disabled")
        except Exception:
            pass

    def _save(self):
        item_label = self.item_var.get()
        wh_label = self.wh_var.get()

        if not item_label or item_label not in self._item_map:
            messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
            return
        if not wh_label or wh_label not in self._wh_map:
            messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
            return

        try:
            f = int(self.from_var.get() or 1)
            t = int(self.to_var.get() or 1)
            padding = int(self.padding_var.get() or 0)
            cost = float(self.cost_var.get() or 0)
        except ValueError:
            messagebox.showwarning("تنبيه", "أرقام غير صحيحة", parent=self)
            return

        if t < f:
            messagebox.showwarning("تنبيه", "إلى رقم < من رقم", parent=self)
            return

        count = t - f + 1
        if count > 1000:
            messagebox.showwarning("تنبيه", f"الحد الأقصى 1000 سيريال (المطلوب {count})", parent=self)
            return

        prefix = self.prefix_var.get()
        serials = [f"{prefix}{str(i).zfill(padding)}" for i in range(f, t + 1)]

        item_id = self._item_map[item_label]["id"]
        wh_id = self._wh_map[wh_label]

        conn = get_conn()
        cur = conn.cursor()
        try:
            # فحص السيريالات الموجودة
            cur.execute("""
                SELECT serial_no FROM item_serials
                WHERE company_id=? AND is_deleted=0
                  AND serial_no IN ({})
            """.format(",".join("?" * len(serials))),
                [self.company_id] + serials,
            )
            existing = [r["serial_no"] for r in cur.fetchall()]
            if existing:
                conn.close()
                messagebox.showerror(
                    "خطأ",
                    f"يوجد {len(existing)} سيريال موجود بالفعل:\n"
                    + ", ".join(existing[:10])
                    + (f"\n... (+{len(existing) - 10} آخر)" if len(existing) > 10 else ""),
                    parent=self,
                )
                return

            # إدراج
            for sn in serials:
                cur.execute("""
                    INSERT INTO item_serials
                    (company_id, item_id, serial_no, warehouse_id, unit_cost, status)
                    VALUES (?,?,?,?,?,'in_stock')
                """, (self.company_id, item_id, sn, wh_id, cost))

            conn.commit()
            conn.close()
            messagebox.showinfo("تم", f"تم إنشاء {len(serials)} سيريال", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ============================================================
# IMPORT EXCEL DIALOG
# ============================================================
class ImportDialog(tk.Toplevel):
    """استيراد سيريالات من Excel/CSV"""

    def __init__(self, app, company_id, file_path, on_save):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.file_path = file_path
        self.on_save = on_save
        self.rows = []
        self._item_map = {}
        self._wh_map = {}

        c = get_colors()
        setup_dynamic_window(self, "استيراد سيريالات", 900, 750)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._load_lookups()
        self._parse_file()
        self._build(c)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, code, name, cost FROM items
            WHERE company_id=? AND is_deleted=0 AND is_active=1 AND has_serial=1
            ORDER BY code
        """, (self.company_id,))
        self._item_map = {}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self._item_map[label] = {"id": r["id"], "cost": float(r["cost"] or 0)}

        cur.execute("""
            SELECT id, name FROM warehouses
            WHERE company_id=? AND is_deleted=0 AND is_active=1
        """, (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _parse_file(self):
        """يقرأ الملف (XLSX أو CSV)"""
        ext = os.path.splitext(self.file_path)[1].lower()

        if ext in (".xlsx", ".xls"):
            try:
                from openpyxl import load_workbook
            except ImportError:
                messagebox.showerror(
                    "خطأ",
                    "مكتبة openpyxl غير مثبتة.\n\n"
                    "نفّذ:\n"
                    "    pip install openpyxl",
                    parent=self,
                )
                self.destroy()
                return

            wb = load_workbook(self.file_path, data_only=True)
            ws = wb.active

            # افتراض: الصف الأول = Headers، ثم البيانات
            for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if row_idx == 1:
                    continue  # skip header
                if not row or not row[0]:
                    continue
                self.rows.append({
                    "item_code": str(row[0] or "").strip(),
                    "serial_no": str(row[1] or "").strip() if len(row) > 1 else "",
                    "warehouse": str(row[2] or "").strip() if len(row) > 2 else "",
                    "cost": float(row[3] or 0) if len(row) > 3 and row[3] else 0.0,
                    "notes": str(row[4] or "").strip() if len(row) > 4 else "",
                })
        elif ext == ".csv":
            with open(self.file_path, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                for row_idx, row in enumerate(reader, start=1):
                    if row_idx == 1:
                        continue
                    if not row or not row[0]:
                        continue
                    self.rows.append({
                        "item_code": row[0].strip() if len(row) > 0 else "",
                        "serial_no": row[1].strip() if len(row) > 1 else "",
                        "warehouse": row[2].strip() if len(row) > 2 else "",
                        "cost": float(row[3]) if len(row) > 3 and row[3] else 0.0,
                        "notes": row[4].strip() if len(row) > 4 else "",
                    })
        else:
            messagebox.showerror("خطأ", f"امتداد غير مدعوم: {ext}", parent=self)
            self.destroy()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=15, pady=10)

        info = tk.Label(
            f, text=f"📄 {os.path.basename(self.file_path)} — {len(self.rows)} صف",
            bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold"),
        )
        info.pack(anchor="w", pady=5)

        hint = tk.Label(
            f, text="الترتيب المتوقع: [كود الصنف] | [السيريال] | [المخزن] | [التكلفة] | [ملاحظات]",
            bg=c["bg"], fg=c["text_muted"], font=("Arial", 9, "italic"),
        )
        hint.pack(anchor="w", pady=(0, 8))

        tree_frame = tk.Frame(f, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, pady=5)

        cols = ("#", "كود الصنف", "الصنف", "السيريال", "المخزن", "التكلفة", "الحالة")
        widths = [40, 100, 200, 140, 120, 80, 100]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        # رندر
        valid_count = 0
        error_count = 0
        for idx, row in enumerate(self.rows, 1):
            item_label = None
            for label, info in self._item_map.items():
                if info["id"] and label.split(" - ")[0] == row["item_code"]:
                    item_label = label
                    break
            status = "✅"
            if not item_label:
                status = "❌ صنف غير موجود"
                error_count += 1
            elif not row["serial_no"]:
                status = "❌ سيريال فاضي"
                error_count += 1
            else:
                valid_count += 1

            self.tree.insert("", "end", values=(
                idx, row["item_code"],
                item_label or row["item_code"],
                row["serial_no"], row["warehouse"],
                f"{row['cost']:,.2f}", status,
            ))

        self.lbl_info = tk.Label(
            f,
            text=f"✅ صالح: {valid_count} | ❌ خطأ: {error_count}",
            bg=c["bg"], fg=c["primary"], font=("Arial", 11, "bold"),
        )
        self.lbl_info.pack(pady=5)

        btn = tk.Frame(f, bg=c["bg"])
        btn.pack(pady=10)
        make_button(btn, f"💾 استيراد ({valid_count})", self._save, "success", 18).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _save(self):
        conn = get_conn()
        cur = conn.cursor()
        inserted = 0
        skipped = 0
        errors = []

        try:
            for idx, row in enumerate(self.rows, 1):
                # Find item
                item_id = None
                for label, info in self._item_map.items():
                    if label.split(" - ")[0] == row["item_code"]:
                        item_id = info["id"]
                        break
                if not item_id:
                    skipped += 1
                    continue

                if not row["serial_no"]:
                    skipped += 1
                    continue

                # Find wh
                wh_id = self._wh_map.get(row["warehouse"])
                if not wh_id:
                    # fallback: أول مخزن
                    wh_id = list(self._wh_map.values())[0] if self._wh_map else None
                if not wh_id:
                    skipped += 1
                    continue

                # تحقق من التكرار
                cur.execute("""
                    SELECT id FROM item_serials
                    WHERE company_id=? AND serial_no=? AND is_deleted=0
                """, (self.company_id, row["serial_no"]))
                if cur.fetchone():
                    skipped += 1
                    continue

                try:
                    cur.execute("""
                        INSERT INTO item_serials
                        (company_id, item_id, serial_no, warehouse_id, unit_cost, status, notes)
                        VALUES (?,?,?,?,?,'in_stock',?)
                    """, (
                        self.company_id, item_id, row["serial_no"],
                        wh_id, row["cost"] or 0, row["notes"] or None,
                    ))
                    inserted += 1
                except Exception as e:
                    errors.append(f"صف {idx}: {e}")

            conn.commit()
            conn.close()

            msg = f"✅ تم إدخال: {inserted}\n⏭️ تم تخطي: {skipped}"
            if errors:
                msg += f"\n\n❌ أخطاء:\n" + "\n".join(errors[:5])
            messagebox.showinfo("نتيجة الاستيراد", msg, parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)

# [LOCALIZE_v2]
