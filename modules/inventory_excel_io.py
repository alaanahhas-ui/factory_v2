# -*- coding: utf-8 -*-
"""
Inventory Excel I/O — Smart Import/Export.
"""
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button

try:
    from openpyxl import Workbook, load_workbook
    OPENPYXL_OK = True
except ImportError:
    OPENPYXL_OK = False


class SheetSelectorDialog(tk.Toplevel):
    def __init__(self, parent, sheet_names):
        super().__init__(parent)
        self.title("اختيار الشيت")
        self.geometry("350x200")
        self.configure(bg=get_colors()["bg"])
        self.transient(parent)
        self.grab_set()

        c = get_colors()
        tk.Label(self, text="الملف يحتوي على عدة شيتات.\nاختر الشيت المطلوب:", 
                 bg=c["bg"], font=("Arial", 11, "bold")).pack(pady=15)

        self.sheet_var = tk.StringVar(value=sheet_names[0])
        cb = ttk.Combobox(self, textvariable=self.sheet_var, values=sheet_names, state="readonly", width=30)
        cb.pack(pady=10)

        def _save():
            self.result = self.sheet_var.get()
            self.destroy()

        make_button(self, "✅ موافق", _save, "success", 15).pack(pady=10)

        self.result = None
        self.wait_window()


class ColumnMapperDialog(tk.Toplevel):
    def __init__(self, parent, db_fields, excel_headers):
        super().__init__(parent)
        self.title("ربط أعمدة الإكسيل")
        self.geometry("650x650")
        self.configure(bg=get_colors()["bg"])
        self.transient(parent)
        self.grab_set()

        self.mapping = {}
        self.db_fields = db_fields
        self.excel_headers = excel_headers

        c = get_colors()
        main_f = tk.Frame(self, bg=c["bg"])
        main_f.pack(fill="both", expand=True, padx=10, pady=10)
        
        canvas = tk.Canvas(main_f, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(main_f, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        f = tk.Frame(canvas, bg=c["bg"])
        canvas.create_window((0, 0), window=f, anchor="nw")
        f.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        tk.Label(f, text="اختر عمود الإكسيل المقابل لكل حقل (فقط الحقول ذات * إجبارية):",
                 bg=c["bg"], font=("Arial", 11, "bold")).grid(
            row=0, column=0, columnspan=2, pady=10, padx=10)

        self.combos = {}
        for i, (key, label, req) in enumerate(self.db_fields, 1):
            req_mark = " *" if req else ""
            tk.Label(f, text=f"{label}{req_mark}:", bg=c["bg"]).grid(
                row=i, column=0, sticky="e", padx=10, pady=5)

            cb = ttk.Combobox(f, values=[""] + self.excel_headers, width=30, state="readonly")
            for h in self.excel_headers:
                h_clean = str(h).strip().lower()
                l_clean = label.strip().lower()
                if l_clean in h_clean or h_clean in l_clean:
                    cb.set(h)
                    break
            cb.grid(row=i, column=1, sticky="w", padx=10, pady=5)
            self.combos[key] = cb

        btn = tk.Frame(self, bg=c["bg"])
        btn.pack(side="bottom", pady=15)
        make_button(btn, "✅ بدء الاستيراد", self._save, "success", 18).pack()

    def _save(self):
        for key, label, req in self.db_fields:
            val = self.combos[key].get()
            if req and not val:
                messagebox.showwarning("تنبيه", f"حقل '{label}' إجباري.", parent=self)
                return
            self.mapping[key] = val
        self.result = self.mapping
        self.destroy()


class GenericExcelTab:
    def __init__(self, parent, title, db_fields, table_name, entity_name, company_id=1, update_key="code"):
        self.parent = parent
        self.title = title
        self.db_fields = db_fields
        self.table_name = table_name
        self.entity_name = entity_name
        self.company_id = company_id
        self.update_key = update_key

    def build(self):
        c = get_colors()
        frame = tk.Frame(self.parent, bg=c["bg"])
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        toolbar = tk.Frame(frame, bg=c["bg"])
        toolbar.pack(fill="x", pady=5)

        make_button(toolbar, "📤 تصدير Excel", self._export, "success", 15).pack(side="right", padx=5)
        make_button(toolbar, "📥 استيراد Excel", self._import, "primary", 15).pack(side="right", padx=5)

        self.status = tk.Label(frame, text="جاهز", bg=c["bg"], fg=c["text_muted"])
        self.status.pack(side="bottom", anchor="w")

        tk.Label(
            frame, text=f"استخدم هذا التاب لاستيراد أو تصدير {self.entity_name}.\n"
                        f"عند الاستيراد، سيتم تحديث السجلات الموجودة (بناءً على '{self.update_key}') أو إضافة سجلات جديدة.",
            bg=c["bg"], font=("Arial", 11)
        ).pack(pady=50)

    def _export(self):
        if not OPENPYXL_OK:
            return messagebox.showerror("خطأ", "مكتبة openpyxl غير مثبتة.", parent=self.parent)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(f"SELECT * FROM {self.table_name} WHERE company_id=? AND is_deleted=0", (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        if not rows:
            return messagebox.showinfo("تنبيه", "لا توجد بيانات للتصدير.", parent=self.parent)

        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialfile=f"{self.table_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        )
        if not path: return

        wb = Workbook()
        ws = wb.active
        ws.title = self.title

        keys = [f[0] for f in self.db_fields]
        headers = [f[1] for f in self.db_fields]
        ws.append(headers)

        for r in rows:
            ws.append([r[k] if k in r.keys() else "" for k in keys])

        try:
            wb.save(path)
            messagebox.showinfo("تم", f"تم التصدير بنجاح إلى:\n{path}", parent=self.parent)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

    def _import(self):
        if not OPENPYXL_OK:
            return messagebox.showerror("خطأ", "مكتبة openpyxl غير مثبتة.", parent=self.parent)

        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if not path: return

        try:
            wb = load_workbook(path, data_only=True)
            
            if len(wb.sheetnames) > 1:
                dlg_sheet = SheetSelectorDialog(self.parent, wb.sheetnames)
                if not dlg_sheet.result: return
                ws = wb[dlg_sheet.result]
            else:
                ws = wb.active

            headers = [str(cell.value) if cell.value else "" for cell in ws[1]]

            dlg_map = ColumnMapperDialog(self.parent, self.db_fields, headers)
            self.parent.wait_window(dlg_map)

            if not hasattr(dlg_map, "result"): return
            
            mapping = dlg_map.result
            header_indices = {h: i for i, h in enumerate(headers) if h}

            conn = get_conn()
            cur = conn.cursor()
            
            cur.execute(f"PRAGMA table_info({self.table_name})")
            col_names = [c["name"] for c in cur.fetchall()]
            has_company_id = "company_id" in col_names
            has_is_deleted = "is_deleted" in col_names
            
            success = 0
            errors = 0
            error_details = []

            for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                if all(v is None or str(v).strip() == "" for v in row):
                    continue

                data = {}
                for key, label, req in self.db_fields:
                    excel_col = mapping.get(key)
                    val = None
                    if excel_col and excel_col in header_indices:
                        val = row[header_indices[excel_col]]
                    
                    if val is not None and str(val).strip() == "":
                        val = None
                    
                    if req and val is None:
                        raise Exception(f"حقل '{label}' إجباري في صف {row_idx}")
                    
                    if val is not None:
                        # Cast types
                        if key in ("price", "cost", "stock", "min_stock", "quantity", "unit_cost", "scrap_percent"):
                            try: val = float(val)
                            except: pass
                        elif key in ("is_active", "sequence", "bom_id", "component_id"):
                            try: val = int(val)
                            except: pass
                        
                        if key not in ("uom_code", "category_code"):
                            data[key] = val

                if has_company_id:
                    data["company_id"] = self.company_id
                
                if self.table_name == "items":
                    uom_code = mapping.get("uom_code")
                    if uom_code and uom_code in header_indices:
                        val = row[header_indices[uom_code]]
                        if val:
                            cur.execute("SELECT id FROM uoms WHERE company_id=? AND (code=? OR name=?)", (self.company_id, val, val))
                            r = cur.fetchone()
                            if r: data["uom_id"] = r["id"]
                    
                    cat_code = mapping.get("category_code")
                    if cat_code and cat_code in header_indices:
                        val = row[header_indices[cat_code]]
                        if val:
                            cur.execute("SELECT id FROM item_categories WHERE company_id=? AND (code=? OR name=?)", (self.company_id, val, val))
                            r = cur.fetchone()
                            if r: data["category_id"] = r["id"]

                update_val = data.get(self.update_key) if self.update_key else None
                existing_id = None
                if update_val:
                    cur.execute(f"SELECT id FROM {self.table_name} WHERE company_id=? AND {self.update_key}=?", (self.company_id, update_val))
                    r = cur.fetchone()
                    if r: existing_id = r["id"]

                try:
                    if existing_id:
                        set_clause = ", ".join([f"{k}=?" for k in data.keys() if k != "id"])
                        vals = [v for k, v in data.items() if k != "id"]
                        sql = f"UPDATE {self.table_name} SET {set_clause} WHERE id=?"
                        vals.append(existing_id)
                        cur.execute(sql, vals)
                    else:
                        if has_is_deleted and "is_deleted" not in data:
                            data["is_deleted"] = 0
                        
                        cols = ", ".join(data.keys())
                        placeholders = ", ".join(["?"] * len(data))
                        sql = f"INSERT INTO {self.table_name} ({cols}) VALUES ({placeholders})"
                        cur.execute(sql, tuple(data.values()))
                    
                    success += 1
                except Exception as e:
                    error_details.append(f"صف {row_idx}: {str(e)[:60]}")
                    errors += 1

            conn.commit()
            conn.close()

            msg = f"تم المعالجة:\n✅ نجاح: {success}\n❌ فشل: {errors}"
            if error_details:
                msg += "\n\nأول 3 أخطاء:\n" + "\n".join(error_details[:3])
            
            messagebox.showinfo("اكتمل الاستيراد", msg, parent=self.parent)

        except Exception as e:
            messagebox.showerror("خطأ", f"فشل الاستيراد:\n{e}", parent=self.parent)


def build_inventory_excel_io(parent, app, company_id):
    c = get_colors()
    nb = ttk.Notebook(parent)
    nb.pack(fill="both", expand=True)

    wh_fields = [
        ("code", "الكود", True),
        ("name", "الاسم", True),
        ("location", "الموقع", False),
        ("phone", "الهاتف", False),
        ("warehouse_type", "النوع (main/returns)", False),
        ("is_active", "نشط (1/0)", False),
    ]
    t1 = tk.Frame(nb, bg=c["bg"])
    nb.add(t1, text="🏬 المخازن")
    GenericExcelTab(t1, "المخازن", wh_fields, "warehouses", "المخازن", company_id=company_id).build()

    item_fields = [
        ("code", "الكود", True),
        ("name", "الاسم", True),
        ("barcode", "الباركود", False),
        ("price", "سعر البيع", False),
        ("cost", "التكلفة", False),
        ("stock", "المخزون", False),
        ("min_stock", "الحد الأدنى", False),
        ("item_type", "النوع (finished/raw)", False),
        ("uom_code", "الوحدة (اسم أو كود)", False),
        ("category_code", "التصنيف (اسم أو كود)", False),
        ("is_active", "نشط (1/0)", False),
    ]
    t2 = tk.Frame(nb, bg=c["bg"])
    nb.add(t2, text="📦 الأصناف")
    GenericExcelTab(t2, "الأصناف", item_fields, "items", "الأصناف", company_id=company_id).build()

    bom_fields = [
        ("bom_id", "معرف الـ BOM (ID)", True),
        ("component_id", "معرف المكون (ID)", True),
        ("quantity", "الكمية", True),
        ("unit_cost", "تكلفة الوحدة", False),
        ("scrap_percent", "نسبة الهالك %", False),
        ("sequence", "التسلسل", False),
    ]
    t3 = tk.Frame(nb, bg=c["bg"])
    nb.add(t3, text="🌳 شجرة المنتج (BOM)")
    bom_note = tk.Label(
        t3, text="ملاحظة: هذا التاب يستورد سطور BOM مباشرة إلى جدول bom_components.\n"
                 "يجب أن يحتوي الإكسيل على (ID) للـ BOM و (ID) للمكون.",
        bg=c["bg"], fg="orange", font=("Arial", 10, "bold")
    )
    bom_note.pack(pady=10)
    GenericExcelTab(t3, "BOM", bom_fields, "bom_components", "سطور BOM", company_id=company_id, update_key=None).build()


def show_all(parent, app, company_id):
    build_inventory_excel_io(parent, app, company_id)
