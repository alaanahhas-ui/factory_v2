# -*- coding: utf-8 -*-
"""
Production BOM Excel I/O — Smart Import/Export.
"""
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree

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


class BomExcelTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent

    def build(self):
        c = get_colors()
        frame = tk.Frame(self.parent, bg=c["bg"])
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        toolbar = tk.Frame(frame, bg=c["bg"])
        toolbar.pack(fill="x", pady=5)

        make_button(toolbar, "📤 تصدير BOM", self._export, "success", 15).pack(side="right", padx=5)
        make_button(toolbar, "📥 استيراد BOM", self._import, "primary", 15).pack(side="right", padx=5)

        tk.Label(
            frame, text="هذا التاب يستورد سطور BOM مباشرة.\n"
                        "يجب أن يحتوي الإكسيل على كود المنتج، كود المكون، والكمية.\n"
                        "إذا كان الـ BOM موجوداً سيتم تحديثه، وإذا كان جديداً سيتم إنشاؤه.",
            bg=c["bg"], font=("Arial", 11)
        ).pack(pady=50)

    def _export(self):
        if not OPENPYXL_OK:
            return messagebox.showerror("خطأ", "مكتبة openpyxl غير مثبتة.", parent=self.parent)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT b.code AS bom_code, i.code AS product_code,
                   c.code AS component_code, bc.quantity
            FROM bom_components bc
            JOIN bom b ON bc.bom_id = b.id
            JOIN items i ON b.product_id = i.id
            JOIN items c ON bc.component_id = c.id
            WHERE b.company_id=? AND b.is_deleted=0
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        if not rows:
            return messagebox.showinfo("تنبيه", "لا توجد قوائم مواد للتصدير.", parent=self.parent)

        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialfile=f"BOM_Export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        )
        if not path: return

        wb = Workbook()
        ws = wb.active
        ws.title = "BOM_Data"
        ws.append(["كود BOM", "كود المنتج", "كود المكون", "الكمية"])
        
        for r in rows:
            ws.append([r["bom_code"], r["product_code"], r["component_code"], r["quantity"]])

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

            fields = [
                ("bom_code", "كود BOM (اختياري)", False),
                ("product_code", "كود المنتج", True),
                ("component_code", "كود المكون", True),
                ("quantity", "الكمية", True),
            ]

            dlg_map = ColumnMapperDialog(self.parent, fields, headers)
            self.parent.wait_window(dlg_map)

            if not hasattr(dlg_map, "result"): return
            
            mapping = dlg_map.result
            header_indices = {h: i for i, h in enumerate(headers) if h}

            conn = get_conn()
            cur = conn.cursor()
            
            success = 0
            errors = 0

            for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                if all(v is None or str(v).strip() == "" for v in row):
                    continue

                data = {}
                for key, label, req in fields:
                    excel_col = mapping.get(key)
                    if excel_col and excel_col in header_indices:
                        data[key] = row[header_indices[excel_col]]
                
                if not data.get("product_code") or not data.get("component_code") or not data.get("quantity"):
                    errors += 1
                    continue

                try:
                    qty = float(data["quantity"])
                    
                    # Find product
                    cur.execute("SELECT id FROM items WHERE company_id=? AND code=?", (self.company_id, data["product_code"]))
                    prod = cur.fetchone()
                    if not prod: raise Exception(f"Product not found: {data['product_code']}")
                    
                    # Find component
                    cur.execute("SELECT id FROM items WHERE company_id=? AND code=?", (self.company_id, data["component_code"]))
                    comp = cur.fetchone()
                    if not comp: raise Exception(f"Component not found: {data['component_code']}")

                    # Find or create BOM header
                    bom_code = data.get("bom_code")
                    if bom_code:
                        cur.execute("SELECT id FROM bom WHERE company_id=? AND code=?", (self.company_id, bom_code))
                        bom = cur.fetchone()
                    else:
                        cur.execute("SELECT id FROM bom WHERE company_id=? AND product_id=?", (self.company_id, prod["id"]))
                        bom = cur.fetchone()

                    if not bom:
                        # Create BOM
                        from core.ui_helpers import generate_code_safe
                        new_code = bom_code or generate_code_safe("bom", "BOM-", self.company_id, 4)
                        cur.execute("INSERT INTO bom (company_id, code, product_id, quantity) VALUES (?,?,?,1)", (self.company_id, new_code, prod["id"]))
                        bom_id = cur.lastrowid
                    else:
                        bom_id = bom["id"]

                    # Upsert component
                    cur.execute("SELECT id FROM bom_components WHERE bom_id=? AND component_id=?", (bom_id, comp["id"]))
                    exists = cur.fetchone()
                    
                    if exists:
                        cur.execute("UPDATE bom_components SET quantity=? WHERE id=?", (qty, exists["id"]))
                    else:
                        cur.execute("INSERT INTO bom_components (bom_id, component_id, quantity) VALUES (?,?,?)", (bom_id, comp["id"], qty))
                    
                    success += 1
                except Exception as e:
                    errors += 1
                    print(f"Row {row_idx} error: {e}")

            conn.commit()
            conn.close()

            messagebox.showinfo("اكتمل الاستيراد", f"تم المعالجة:\n✅ نجاح: {success}\n❌ فشل: {errors}", parent=self.parent)

        except Exception as e:
            messagebox.showerror("خطأ", f"فشل الاستيراد:\n{e}", parent=self.parent)




# ============================================================
# IMPORT FROM SIMILAR BOM DIALOG (Added by Script 108)
# ============================================================
class ImportFromSimilarBomDialog(tk.Toplevel):
    def __init__(self, parent, company_id, on_select):
        super().__init__(parent)
        self.parent = parent
        self.company_id = company_id
        self.on_select = on_select
        
        self.title("استيراد من BOM مشابهة")
        self.geometry("800x500")
        self.transient(parent)
        self.grab_set()
        self.configure(bg="#f4f6f9")
        
        # Search bar
        sf = tk.Frame(self, bg="#f4f6f9")
        sf.pack(fill="x", padx=10, pady=5)
        tk.Label(sf, text="🔍 بحث:", bg="#f4f6f9", font=("Arial", 10, "bold")).pack(side="right")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self._load_boms())
        tk.Entry(sf, textvariable=self.search_var, width=30).pack(side="right", padx=5)
        
        # Tree
        self.tree = ttk.Treeview(self, columns=("id", "code", "product", "qty"), show="headings")
        self.tree.heading("id", text="ID")
        self.tree.heading("code", text="الكود")
        self.tree.heading("product", text="المنتج")
        self.tree.heading("qty", text="الكمية")
        self.tree.column("id", width=50, anchor="center")
        self.tree.column("code", width=150, anchor="center")
        self.tree.column("product", width=350, anchor="e")
        self.tree.column("qty", width=100, anchor="center")
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)
        
        btn_frame = tk.Frame(self, bg="#f4f6f9")
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="✅ اختيار واستيراد", command=self._select, bg="#2ecc71", fg="white", font=("Arial", 12, "bold"), padx=20, pady=5).pack()
        
        self._load_boms()
        
    def _load_boms(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        q = self.search_var.get().strip().lower()
        
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT b.id, b.code, b.quantity, i.name as product_name
            FROM bom b
            LEFT JOIN items i ON b.product_id = i.id
            WHERE b.company_id = ? AND b.is_deleted = 0
            ORDER BY b.id DESC
        """, (self.company_id,))
        
        for r in cur.fetchall():
            p_name = r["product_name"] or ""
            if q and q not in r["code"].lower() and q not in p_name.lower():
                continue
            self.tree.insert("", "end", iid=str(r["id"]), values=(r["id"], r["code"], p_name, r["quantity"]))
        conn.close()
        
    def _select(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showwarning("تنبيه", "اختر BOM أولاً", parent=self)
        
        bom_id = int(sel[0])
        conn = get_conn()
        cur = conn.cursor()
        
        cur.execute("SELECT * FROM bom WHERE id=?", (bom_id,))
        b = cur.fetchone()
        
        cur.execute("SELECT * FROM bom_components WHERE bom_id=?", (bom_id,))
        comps = []
        for c in cur.fetchall():
            comps.append({
                "component_id": c["component_id"],
                "quantity": c["quantity"],
                "uom_id": c["uom_id"],
                "unit_cost": c["unit_cost"],
                "scrap_percent": c["scrap_percent"],
                "sequence": c["sequence"],
                "notes": c["notes"]
            })
            
        cur.execute("SELECT * FROM bom_operations WHERE bom_id=?", (bom_id,))
        ops = []
        for o in cur.fetchall():
            ops.append({
                "name": o["name"],
                "workcenter_id": o["workcenter_id"],
                "duration_minutes": o["duration_minutes"],
                "cost_per_hour": o["cost_per_hour"],
                "sequence": o["sequence"],
                "notes": o["notes"]
            })
            
        conn.close()
        
        data = {
            "header": {
                "product_id": b["product_id"],
                "quantity": b["quantity"],
                "bom_type": b["bom_type"],
                "uom_id": b["uom_id"],
                "workcenter_id": b["workcenter_id"],
                "production_floor_id": b["production_floor_id"],
                "warehouse_id": b["warehouse_id"]
            },
            "components": comps,
            "operations": ops
        }
        
        self.on_select(data)
        self.destroy()
