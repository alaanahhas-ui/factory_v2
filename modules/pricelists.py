# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, build_standard_screen, attach_standard_events

class PricelistsModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        PricelistsTab(self.app, self.company_id, parent).build()

class PricelistsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        screen = build_standard_screen(
            self.parent, "💲 قوائم الأسعار (Pricelists)",
            self._refresh, self._add, self._edit, self._delete
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "اسم القائمة", "العملة", "نشط")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 300, 100, 100], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, refresh_cb=self._refresh, add_cb=self._add)
        
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name, currency, is_active FROM pricelists WHERE company_id=? ORDER BY id DESC", (self.company_id,))
        for row in cur.fetchall():
            self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["name"], row["currency"], "✓" if row["is_active"] else "✗"))
        conn.close()
        if self.status_label: self.status_label.config(text="جاهز")

    def _sel(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self): PricelistDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: PricelistDialog(self.app, self.company_id, self._refresh, pricelist_id=iid)
    def _delete(self):
        iid = self._sel()
        if not iid: return
        if messagebox.askyesno("تأكيد", "حذف القائمة؟", parent=self.app):
            conn = get_conn(); cur = conn.cursor()
            cur.execute("DELETE FROM pricelists WHERE id=?", (iid,))
            conn.commit(); conn.close()
            self._refresh()

class PricelistDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, pricelist_id=None):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.pricelist_id = pricelist_id
        self.items = []
        
        self.title("تعديل قائمة أسعار" if pricelist_id else "قائمة أسعار جديدة")
        self.geometry("900x600"); self.configure(bg=get_colors()["bg"]); self.grab_set()
        
        self._build()
        if pricelist_id: self._load()
        
    def _build(self):
        c = get_colors()
        top = tk.Frame(self, bg=c["bg"]); top.pack(fill="x", padx=20, pady=10)
        tk.Label(top, text="اسم القائمة *:", bg=c["bg"]).pack(side="right", padx=5)
        self.name_var = tk.StringVar(); tk.Entry(top, textvariable=self.name_var, width=40).pack(side="right", padx=5)
        
        tk.Label(top, text="العملة:", bg=c["bg"]).pack(side="right", padx=5)
        self.curr_var = tk.StringVar(value="EGP")
        ttk.Combobox(top, textvariable=self.curr_var, values=["EGP", "USD", "EUR"], width=10, state="readonly").pack(side="right", padx=5)
        
        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(top, text="نشط", variable=self.active_var, bg=c["bg"]).pack(side="right", padx=10)

        tb = tk.Frame(self, bg=c["bg"]); tb.pack(fill="x", padx=20, pady=5)
        make_button(tb, "➕ إضافة صنف", self._add_item, "success", 15).pack(side="right", padx=5)
        make_button(tb, "✏️ تعديل صنف", self._edit_item, "warning", 15).pack(side="right", padx=5)
        make_button(tb, "🗑️ حذف صنف", self._delete_item, "danger", 15).pack(side="right", padx=5)
        make_button(tb, "🖨️ طباعة الأصناف", self._print_items, "info", 15).pack(side="right", padx=5)
                
        tree_frame = tk.Frame(self, bg=c["bg"]); tree_frame.pack(fill="both", expand=True, padx=20, pady=10)
        cols = ("#", "الصنف", "الكمية (من)", "السعر", "خصم %", "خصم قيمة", "من تاريخ", "إلى تاريخ", "بادئة السيريال")
        self.tree = make_tree(tree_frame, cols, [40, 200, 80, 100, 80, 80, 100, 100, 150], 15)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_item())
        
        btn = tk.Frame(self, bg=c["bg"]); btn.pack(fill="x", pady=10)
        make_button(btn, "💾 حفظ القائمة", self._save, "primary", 20).pack(side="right", padx=20)

    def _load(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM pricelists WHERE id=?", (self.pricelist_id,))
        p = cur.fetchone()
        if p:
            self.name_var.set(p["name"]); self.curr_var.set(p["currency"]); self.active_var.set(p["is_active"])
            
        cur.execute("""
            SELECT pi.*, i.name as item_name FROM pricelist_items pi
            JOIN items i ON pi.item_id = i.id WHERE pi.pricelist_id=?
        """, (self.pricelist_id,))
        self.items = []
        for r in cur.fetchall():
            self.items.append({
                "item_id": r["item_id"], "item_name": r["item_name"],
                "min_qty": r["min_qty"], "price": r["price"],
                "discount_pct": r["discount_pct"], "discount_val": r["discount_val"],
                "date_start": r["date_start"] or "", "date_end": r["date_end"] or "",
                "serial_prefix": r["serial_prefix"] or "" if "serial_prefix" in r.keys() else ""
            })
        conn.close()
        self._render()

    def _render(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        for idx, itm in enumerate(self.items, 1):
            self.tree.insert("", "end", iid=str(idx), values=(
                idx, itm["item_name"], f"{itm['min_qty']:,.0f}", f"{itm['price']:,.2f}",
                f"{itm['discount_pct']}%", f"{itm['discount_val']}", itm["date_start"], itm["date_end"],
                itm.get("serial_prefix", "")
            ))

    def _add_item(self):
        PricelistItemDialog(self, self.company_id, self._on_item_saved)
        
    def _edit_item(self):
        sel = self.tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر صنفاً أولاً", parent=self)
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.items):
            PricelistItemDialog(self, self.company_id, self._on_item_saved, edit_index=idx, initial=self.items[idx])
    
    def _on_item_saved(self, data, edit_index=None):
        if edit_index is not None:
            self.items[edit_index] = data
        else:
            self.items.append(data)
        self._render()

    def _delete_item(self):
        sel = self.tree.selection()
        if not sel: return
        if messagebox.askyesno("تأكيد", "حذف هذا السطر؟", parent=self):
            del self.items[int(sel[0]) - 1]
            self._render()

    def _print_items(self):
        if not self.items:
            return messagebox.showinfo("تنبيه", "لا توجد أصناف في القائمة لطباعتها", parent=self)
            
        from printing.pdf_base import build_document, get_company_info
        from core.db import get_conn
        import os
        
        lines_data = []
        for itm in self.items:
            lines_data.append({
                "code": itm.get("item_name", "").split(" - ")[0],
                "name": itm.get("item_name", ""),
                "min_qty": itm.get("min_qty", 0),
                "price": itm.get("price", 0),
                "discount": f"{itm.get('discount_pct', 0)}%",
            })
            
        columns = [
            ("code", "الكود", 15, "CENTER"),
            ("name", "اسم الصنف", 40, "RIGHT"),
            ("min_qty", "أقل كمية", 10, "CENTER"),
            ("price", "السعر", 15, "CENTER"),
            ("discount", "الخصم", 10, "CENTER"),
        ]
        
        conn = get_conn()
        company_info = get_company_info(1, conn)
        conn.close()
        
        pdf_path = build_document(
            company_info=company_info,
            doc_title=f"أصناف قائمة الأسعار: {self.name_var.get()}",
            doc_header_fields=[("عدد الأصناف", str(len(self.items)))],
            lines_data=lines_data,
            lines_columns=columns,
            totals_data=None,
            signatures=["المدير المالي", "مدير المبيعات"],
            qr_data=f"PL|{self.name_var.get()}",
            orientation="portrait"
        )
        if pdf_path: os.startfile(pdf_path)

    def _print_items(self):
        if not self.items:
            return messagebox.showinfo("تنبيه", "لا توجد أصناف في القائمة لطباعتها", parent=self)
            
        from printing.pdf_base import build_document, get_company_info
        from core.db import get_conn
        import os
        
        lines_data = []
        for itm in self.items:
            lines_data.append({
                "code": itm.get("item_name", "").split(" - ")[0],
                "name": itm.get("item_name", ""),
                "min_qty": itm.get("min_qty", 0),
                "price": itm.get("price", 0),
                "discount": f"{itm.get('discount_pct', 0)}%",
            })
            
        columns = [
            ("code", "الكود", 15, "CENTER"),
            ("name", "اسم الصنف", 40, "RIGHT"),
            ("min_qty", "أقل كمية", 10, "CENTER"),
            ("price", "السعر", 15, "CENTER"),
            ("discount", "الخصم", 10, "CENTER"),
        ]
        
        conn = get_conn()
        company_info = get_company_info(1, conn)
        conn.close()
        
        pdf_path = build_document(
            company_info=company_info,
            doc_title=f"أصناف قائمة الأسعار: {self.name_var.get()}",
            doc_header_fields=[("عدد الأصناف", str(len(self.items)))],
            lines_data=lines_data,
            lines_columns=columns,
            totals_data=None,
            signatures=["المدير المالي", "مدير المبيعات"],
            qr_data=f"PL|{self.name_var.get()}",
            orientation="portrait"
        )
        if pdf_path: os.startfile(pdf_path)

    def _save(self):
        name = self.name_var.get().strip()
        if not name: return messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
        
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.pricelist_id:
                cur.execute("UPDATE pricelists SET name=?, currency=?, is_active=? WHERE id=?", (name, self.curr_var.get(), self.active_var.get(), self.pricelist_id))
                pid = self.pricelist_id
                cur.execute("DELETE FROM pricelist_items WHERE pricelist_id=?", (pid,))
            else:
                cur.execute("INSERT INTO pricelists (company_id, name, currency, is_active) VALUES (?,?,?,?)", (self.company_id, name, self.curr_var.get(), self.active_var.get()))
                pid = cur.lastrowid
            
            for itm in self.items:
                cur.execute("""
                    INSERT INTO pricelist_items (pricelist_id, item_id, min_qty, price, discount_pct, discount_val, date_start, date_end, serial_prefix)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (pid, itm["item_id"], itm["min_qty"], itm["price"], itm["discount_pct"], itm["discount_val"], itm["date_start"] or None, itm["date_end"] or None, itm.get("serial_prefix")))
            conn.commit(); conn.close()
            self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)


class PricelistItemDialog(tk.Toplevel):
    def __init__(self, parent, company_id, on_save, edit_index=None, initial=None):
        super().__init__(parent)
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}
        self.selected_item_id = self.initial.get("item_id")  # Track ID directly
        
        self.title("تعديل صنف" if edit_index is not None else "إضافة صنف للقائمة")
        self.geometry("550x650")
        self.configure(bg=get_colors()["bg"])
        self.grab_set()
        self.transient(parent)

        # Fetch all items with their types
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id, code, name, item_type FROM items WHERE company_id=? AND is_deleted=0 ORDER BY code", (company_id,))
        self.all_items = []
        self.label_to_id = {}
        for r in cur.fetchall():
            label = f"{r['code']} - {r['name']}"
            self.all_items.append({
                "id": r["id"],
                "label": label,
                "type": r["item_type"]
            })
            self.label_to_id[label] = r["id"]
        conn.close()

        f = tk.Frame(self, bg=get_colors()["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)

        r = 0
        # 1. Filter by Type
        tk.Label(f, text="تصفية حسب النوع:", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.filter_var = tk.StringVar(value="الكل")
        self.filter_combo = ttk.Combobox(f, textvariable=self.filter_var, values=["الكل", "منتج تام", "مادة خام", "خدمة", "مستهلك"], width=32, state="readonly")
        self.filter_combo.grid(row=r, column=1, pady=5, sticky="w")
        self.filter_combo.bind("<<ComboboxSelected>>", self._on_filter_change)
        r += 1

        # 2. Item Selection
        tk.Label(f, text="الصنف *:", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.item_var = tk.StringVar()
        self.item_combo = ttk.Combobox(f, textvariable=self.item_var, values=[], width=32, state="readonly")
        self.item_combo.grid(row=r, column=1, pady=5, sticky="w")
        self.item_combo.bind("<<ComboboxSelected>>", self._on_item_select)
        r += 1

        # 3. Min Qty
        tk.Label(f, text="أقل كمية (Min Qty):", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.qty_var = tk.StringVar(value=str(self.initial.get("min_qty", 1)))
        tk.Entry(f, textvariable=self.qty_var).grid(row=r, column=1, pady=5, sticky="w")
        r += 1

        # 4. Price
        tk.Label(f, text="السعر المحدد (0 = تجاهل):", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.price_var = tk.StringVar(value=str(self.initial.get("price", 0)))
        tk.Entry(f, textvariable=self.price_var).grid(row=r, column=1, pady=5, sticky="w")
        r += 1

        # 5. Discount Percent
        tk.Label(f, text="خصم نسبة %:", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.disc_pct_var = tk.StringVar(value=str(self.initial.get("discount_pct", 0)))
        tk.Entry(f, textvariable=self.disc_pct_var).grid(row=r, column=1, pady=5, sticky="w")
        r += 1

        # 6. Discount Value
        tk.Label(f, text="خصم قيمة (مبلغ):", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.disc_val_var = tk.StringVar(value=str(self.initial.get("discount_val", 0)))
        tk.Entry(f, textvariable=self.disc_val_var).grid(row=r, column=1, pady=5, sticky="w")
        r += 1

        # 7. Date Start
        tk.Label(f, text="من تاريخ (YYYY-MM-DD):", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.start_var = tk.StringVar(value=self.initial.get("date_start", ""))
        tk.Entry(f, textvariable=self.start_var).grid(row=r, column=1, pady=5, sticky="w")
        r += 1

        # 8. Date End
        tk.Label(f, text="إلى تاريخ (YYYY-MM-DD):", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.end_var = tk.StringVar(value=self.initial.get("date_end", ""))
        tk.Entry(f, textvariable=self.end_var).grid(row=r, column=1, pady=5, sticky="w")
        r += 1

        # 9. Serial Prefix
        tk.Label(f, text="بادئة السيريال (مثال: PEN-ES350L):", bg=get_colors()["bg"]).grid(row=r, column=0, sticky="e", pady=5)
        self.serial_prefix_var = tk.StringVar(value=self.initial.get("serial_prefix", ""))
        tk.Entry(f, textvariable=self.serial_prefix_var).grid(row=r, column=1, pady=5, sticky="w")
        r += 1

        make_button(f, "💾 حفظ", self._save, "success", 15).grid(row=r, column=0, columnspan=2, pady=15)

        # Initial load
        self._on_filter_change()
        if self.initial.get("item_name"):
            self.item_combo.set(self.initial["item_name"])

    def _safe_float(self, val, default=0.0):
        try:
            if val is None or str(val).strip() == "": return default
            return float(str(val).replace(',', '').strip())
        except Exception:
            return default

    def _on_item_select(self, event=None):
        label = self.item_var.get()
        self.selected_item_id = self.label_to_id.get(label)

    def _on_filter_change(self, event=None):
        filter_val = self.filter_var.get()
        type_map = {
            "الكل": None,
            "منتج تام": "finished",
            "مادة خام": "raw",
            "خدمة": "service",
            "مستهلك": "consumable"
        }
        target_type = type_map.get(filter_val)
        
        filtered_labels = []
        for item in self.all_items:
            if target_type is None or item["type"] == target_type:
                filtered_labels.append(item["label"])
        
        self.item_combo["values"] = filtered_labels
        
        # Re-select based on the tracked ID
        if self.selected_item_id:
            for item in self.all_items:
                if item["id"] == self.selected_item_id and item["label"] in filtered_labels:
                    self.item_combo.set(item["label"])
                    break
        elif filtered_labels:
            self.item_combo.set(filtered_labels[0])
            self.selected_item_id = self.label_to_id[filtered_labels[0]]

    def _save(self):
        try:
            label = self.item_var.get()
            
            # Double check ID in case user typed something invalid
            if not self.selected_item_id:
                self.selected_item_id = self.label_to_id.get(label)
                
            if not self.selected_item_id:
                return messagebox.showwarning("تنبيه", "لم يتم العثور على الصنف. يرجى إعادة اختياره من القائمة.", parent=self)
            
            data = {
                "item_id": self.selected_item_id, 
                "item_name": label,
                "min_qty": self._safe_float(self.qty_var.get(), 1),
                "price": self._safe_float(self.price_var.get(), 0),
                "discount_pct": self._safe_float(self.disc_pct_var.get(), 0),
                "discount_val": self._safe_float(self.disc_val_var.get(), 0),
                "date_start": self.start_var.get().strip(),
                "date_end": self.end_var.get().strip(),
                "serial_prefix": self.serial_prefix_var.get().strip()
            }
            
            self.on_save(data, self.edit_index)
            self.destroy()
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطأ", f"حدث خطأ غير متوقع:\n{e}", parent=self)
