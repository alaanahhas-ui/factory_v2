# -*- coding: utf-8 -*-
import json
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from core.db import get_conn
from core.ui_helpers import (get_colors, make_button, make_tree, setup_dynamic_window, build_standard_screen, generate_code_safe)
from core.widgets.searchable_combo import SearchableCombobox
from core.accounting_engine import _calculate_line_taxes, _load_taxes

STATE_LABELS = {"draft": "طلب عرض سعر", "sent": "مُرسل", "purchase": "أمر شراء مؤكد", "done": "مكتمل", "cancel": "ملغى"}

class PurchaseOrdersModule:
    def __init__(self, app):
        self.app = app; self.company_id = getattr(app, "current_company_id", 1)
    def show(self, parent=None):
        if parent is None: self.app.clear_content(); parent = self.app.main_frame
        PurchaseOrdersTab(self.app, self.company_id, parent).build()

class PurchaseOrdersTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "📝 أوامر الشراء (RFQs)", self._refresh, self._add, self._edit, self._delete, None, None, self._on_search)
        self.search_var = screen["search_var"]; self.status_label = screen["status_label"]

        cols = ("م", "رقم الأمر", "التاريخ", "المورد", "الإجمالي", "الحالة", "الاستلام", "الفاتورة")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 120, 100, 220, 120, 100, 100, 100], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        
        self.tree.tag_configure("draft", foreground="#7f8c8d")
        self.tree.tag_configure("purchase", foreground="#2ecc71")

        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT po.id, po.order_no, po.order_date, po.total_amount, po.state, po.receipt_status, po.invoice_status, p.name AS partner_name
            FROM purchase_orders po LEFT JOIN partners p ON po.partner_id = p.id
            WHERE po.company_id=? AND po.is_deleted=0 ORDER BY po.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["order_no"], row["order_date"], row["partner_name"] or "-",
                f"{row['total_amount'] or 0:,.2f}", STATE_LABELS.get(row["state"], row["state"]),
                row["receipt_status"], row["invoice_status"]
            ), tags=(row["state"],))
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} أمر شراء")

    def _on_search(self, v):
        if not v: self._refresh(); return
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in self._all_rows:
            if v.lower() in str(row["order_no"]).lower() or v.lower() in str(row["partner_name"] or "").lower():
                self.tree.insert("", "end", iid=row["id"], values=(row["id"], row["order_no"], row["order_date"], row["partner_name"] or "-", f"{row['total_amount'] or 0:,.2f}", STATE_LABELS.get(row["state"]), row["receipt_status"], row["invoice_status"]))

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _get_row(self, iid):
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT * FROM purchase_orders WHERE id=?", (iid,)); r = cur.fetchone(); conn.close(); return dict(r) if r else None

    def _add(self): PurchaseOrderDialog(self.app, self.company_id, self._refresh)
    def _edit(self):
        iid = self._sel()
        if iid: 
            order = self._get_row(iid)
            read_only = order["state"] in ("purchase", "done")
            PurchaseOrderDialog(self.app, self.company_id, self._refresh, order_id=iid, read_only=read_only)
            
    def _delete(self):
        iid = self._sel()
        if iid and self._get_row(iid)["state"] == "draft":
            if messagebox.askyesno("تأكيد", "حذف أمر الشراء؟", parent=self.app):
                conn = get_conn(); cur = conn.cursor(); cur.execute("UPDATE purchase_orders SET is_deleted=1 WHERE id=?", (iid,)); conn.commit(); conn.close(); self._refresh()


class PurchaseOrderDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, order_id=None, read_only=False):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save; self.order_id = order_id
        self.read_only = read_only
        self.lines = []; self._sup_map = {}; self._wh_map = {}; self._item_map = {}; self._uom_map = {}; self._tax_map = {}
        
        c = get_colors(); setup_dynamic_window(self, "أمر شراء" if not order_id else "تعديل أمر شراء", 1200, 850)
        self.configure(bg=c["bg"]); self.grab_set()

        # --- منطقة الأزرار السفلية (نحتفظ بها كـ Attribute عشان نحدثها) ---
        self.btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        self.btn_frame.pack(side="bottom", fill="x", pady=10); self.btn_frame.pack_propagate(False)
        self._render_buttons()

        # --- الواجهة ---
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=10, pady=10)
        
        hf = tk.LabelFrame(f, text=" بيانات أمر الشراء ", bg=c["bg"], fg=c["primary"])
        hf.pack(fill="x", pady=5)
        
        tk.Label(hf, text="المورد *:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5)
        self.sup_combo = SearchableCombobox(hf, width=30); self.sup_combo.grid(row=0, column=1, padx=5, pady=5)
        
        tk.Label(hf, text="رقم الأمر:", bg=c["bg"]).grid(row=0, column=2, sticky="e", padx=5)
        self.order_no_var = tk.StringVar(); tk.Entry(hf, textvariable=self.order_no_var, state="readonly").grid(row=0, column=3, padx=5)
        
        tk.Label(hf, text="التاريخ:", bg=c["bg"]).grid(row=0, column=4, sticky="e", padx=5)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(hf, textvariable=self.date_var).grid(row=0, column=5, padx=5)
        
        tk.Label(hf, text="المخزن:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5)
        self.wh_var = tk.StringVar(); ttk.Combobox(hf, textvariable=self.wh_var, state="readonly", width=28).grid(row=1, column=1, padx=5, pady=5)
        
        tk.Label(hf, text="مرجع المورد:", bg=c["bg"]).grid(row=1, column=2, sticky="e", padx=5)
        self.ref_var = tk.StringVar(); tk.Entry(hf, textvariable=self.ref_var).grid(row=1, column=3, padx=5)
        
        tb = tk.Frame(f, bg=c["bg"]); tb.pack(fill="x", pady=5)
        self.btn_add_line = make_button(tb, "➕ إضافة صنف", self._add_line, "success", 14)
        self.btn_add_line.pack(side="left", padx=5)
        self.btn_del_line = make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12)
        self.btn_del_line.pack(side="left", padx=5)

        self.tree = make_tree(f, ("#", "الصنف", "الكمية", "السعر", "الضرائب", "المجموع"), [40, 250, 80, 100, 150, 100], 10)
        self.tree.pack(fill="both", expand=True, pady=5)

        self.lbl_total = tk.Label(f, text="الإجمالي: 0.00", bg=c["bg"], font=("Arial", 14, "bold"))
        self.lbl_total.pack(side="bottom", anchor="e", pady=10)

        self._load_data()
        if order_id: self._load_order()
        else: self.order_no_var.set(generate_code_safe("purchase_orders", "PO-", self.company_id, 4))

    def _render_buttons(self):
        # تنظيف الأزرار القديمة
        for w in self.btn_frame.winfo_children(): w.destroy()
        
        if not self.read_only:
            make_button(self.btn_frame, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
            make_button(self.btn_frame, "✅ حفظ وتأكيد (Confirm)", lambda: self._save("purchase"), "success", 20).pack(side="left", padx=10)
            self.btn_add_line.config(state="normal") if hasattr(self, "btn_add_line") else None
            self.btn_del_line.config(state="normal") if hasattr(self, "btn_del_line") else None
        else:
            tk.Label(self.btn_frame, text="⚠️ أمر شراء مؤكد (مراجعة فقط)", bg=get_colors()["bg"], fg="red", font=("Arial", 12, "bold")).pack(side="left", padx=10)
            make_button(self.btn_frame, "📦 إنشاء استلام", self._action_create_receipt, "info", 16).pack(side="left", padx=10)
            make_button(self.btn_frame, "🧾 إنشاء فاتورة", self._action_create_invoice, "warning", 16).pack(side="left", padx=10)
            self.btn_add_line.config(state="disabled") if hasattr(self, "btn_add_line") else None
            self.btn_del_line.config(state="disabled") if hasattr(self, "btn_del_line") else None
            
        make_button(self.btn_frame, "❌ إغلاق", self.destroy, "danger", 12).pack(side="right", padx=10)

    def _load_data(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND type IN ('supplier', 'both') AND is_deleted=0", (self.company_id,))
        sup = cur.fetchall(); self._sup_map = {r["name"]: r["id"] for r in sup}; self.sup_combo.set_items([(r["id"], r["name"]) for r in sup])
        
        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}; self.wh_var.set(list(self._wh_map.keys())[0] if self._wh_map else "")
        
        cur.execute("SELECT id, code, name, uom_id, cost, tax_id FROM items WHERE company_id=? AND is_deleted=0", (self.company_id,))
        for r in cur.fetchall(): self._item_map[f"{r['code']} - {r['name']}"] = dict(r)
        
        cur.execute("SELECT id, code, name, rate, tax_type FROM taxes WHERE company_id=? AND is_deleted=0", (self.company_id,))
        self._tax_map = {f"{r['name']} ({r['rate']}%)": dict(r) for r in cur.fetchall()}
        conn.close()

    def _load_order(self):
        conn = get_conn(); cur = conn.cursor(); cur.execute("SELECT * FROM purchase_orders WHERE id=?", (self.order_id,)); o = cur.fetchone()
        if o:
            self.order_no_var.set(o["order_no"]); self.date_var.set(o["order_date"]); self.ref_var.set(o["origin"] or "")
            self.sup_combo.set_selected_id(o["partner_id"])
            for k, v in self._wh_map.items():
                if v == o["warehouse_id"]: self.wh_var.set(k); break
            cur.execute("SELECT pol.*, i.name as item_name FROM purchase_order_lines pol JOIN items i ON pol.item_id=i.id WHERE order_id=?", (self.order_id,))
            for l in cur.fetchall():
                self.lines.append({"item_id": l["item_id"], "item_name": l["item_name"], "qty": l["quantity"], "price": l["unit_price"], "tax_ids": json.loads(l["tax_ids_json"] or "[]")})
        conn.close(); self._render()

    def _add_line(self):
        dlg = tk.Toplevel(self); dlg.geometry("500x400"); dlg.grab_set(); dlg.configure(bg=get_colors()["bg"])
        item_var = tk.StringVar(); price_var = tk.StringVar(); qty_var = tk.StringVar(value="1")
        tk.Label(dlg, text="الصنف:", bg=get_colors()["bg"]).pack(); ttk.Combobox(dlg, textvariable=item_var, values=list(self._item_map.keys()), width=40).pack()
        tk.Label(dlg, text="الكمية:", bg=get_colors()["bg"]).pack(); tk.Entry(dlg, textvariable=qty_var).pack()
        tk.Label(dlg, text="السعر:", bg=get_colors()["bg"]).pack(); tk.Entry(dlg, textvariable=price_var).pack()
        
        def _add():
            lbl = item_var.get()
            if not lbl: return
            itm = self._item_map[lbl]
            tax_ids = [itm["tax_id"]] if itm["tax_id"] else []
            self.lines.append({"item_id": itm["id"], "item_name": lbl, "qty": float(qty_var.get()), "price": float(price_var.get() or itm["cost"]), "tax_ids": tax_ids})
            self._render(); dlg.destroy()
        make_button(dlg, "💾 إضافة", _add, "success").pack(pady=10)

    def _render(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        tot = 0
        conn = get_conn()
        cur = conn.cursor()
        for i, l in enumerate(self.lines, 1):
            taxes = _load_taxes(cur, l["tax_ids"])
            calc = _calculate_line_taxes({"quantity": l["qty"], "unit_price": l["price"]}, taxes)
            tot += calc["gross_amount"]
            self.tree.insert("", "end", values=(i, l["item_name"], l["qty"], f"{l['price']:,.2f}", "VAT", f"{calc['gross_amount']:,.2f}"))
        conn.close()
        self.lbl_total.config(text=f"الإجمالي: {tot:,.2f}")

    def _delete_line(self):
        sel = self.tree.selection()
        if sel:
            del self.lines[int(sel[0])-1]
            self._render()

    def _save(self, target_state):
        sid = self.sup_combo.get_selected_id()
        if not sid: return messagebox.showwarning("تنبيه", "اختر المورد", parent=self)
        if not self.lines: return messagebox.showwarning("تنبيه", "أضف صنف واحد على الأقل", parent=self)
        
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.order_id:
                cur.execute("UPDATE purchase_orders SET partner_id=?, order_date=?, warehouse_id=?, origin=? WHERE id=?", (sid, self.date_var.get(), self._wh_map[self.wh_var.get()], self.ref_var.get(), self.order_id))
                oid = self.order_id; cur.execute("DELETE FROM purchase_order_lines WHERE order_id=?", (oid,))
            else:
                cur.execute("INSERT INTO purchase_orders (company_id, order_no, order_date, partner_id, warehouse_id, origin, state) VALUES (?,?,?,?,?,?,'draft')", (self.company_id, self.order_no_var.get(), self.date_var.get(), sid, self._wh_map[self.wh_var.get()], self.ref_var.get()))
                oid = cur.lastrowid
                self.order_id = oid # تحديث الـ ID عشان لو ضغط تأكيد
                
            for i, l in enumerate(self.lines, 1):
                cur.execute("INSERT INTO purchase_order_lines (order_id, line_no, item_id, quantity, unit_price, tax_ids_json) VALUES (?,?,?,?,?,?)", (oid, i, l["item_id"], l["qty"], l["price"], json.dumps(l["tax_ids"])))
            
            # حساب الإجمالي وتحديثه في أمر الشراء
            tot = 0
            conn2 = get_conn()
            cur2 = conn2.cursor()
            for l in self.lines:
                taxes = _load_taxes(cur2, l["tax_ids"])
                calc = _calculate_line_taxes({"quantity": l["qty"], "unit_price": l["price"]}, taxes)
                tot += calc["gross_amount"]
            conn2.close()
            cur.execute("UPDATE purchase_orders SET total_amount=? WHERE id=?", (tot, oid))
            
            if target_state == "purchase":
                cur.execute("UPDATE purchase_orders SET state='purchase', receipt_status='pending', invoice_status='to invoice' WHERE id=?", (oid,))
                self.read_only = True # نقفل التعديل
                
            conn.commit()
            self.on_save() # تحديث القائمة في الخلف
            
            if target_state == "purchase":
                messagebox.showinfo("تم", "تم تأكيد أمر الشراء بنجاح. يمكنك الآن إنشاء استلام أو فاتورة.", parent=self)
                self._render_buttons() # تحديث الأزرار عشان تظهر أزرار الاستلام والفاتورة
            else:
                messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self)
                self.destroy()
                
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)
        finally: conn.close()

    def _action_create_receipt(self):
        try:
            from modules.purchase_orders_integration import create_receipt_from_po
            rid = create_receipt_from_po(self.order_id, self.company_id)
            messagebox.showinfo("تم", f"تم إنشاء استلام مشتريات (ID: {rid})\nيرجى التوجه لتاب (استلام المشتريات) لمراجعته وترحيله.", parent=self)
            self.destroy(); self.on_save()
        except Exception as e: messagebox.showerror("خطأ", str(e), parent=self)

    def _action_create_invoice(self):
        try:
            from modules.purchase_orders_integration import create_invoice_from_po
            iid = create_invoice_from_po(self.order_id, self.company_id)
            messagebox.showinfo("تم", f"تم إنشاء فاتورة شراء (ID: {iid})\nيرجى التوجه لتاب (فواتير الشراء) لمراجعتها وترحيلها.", parent=self)
            self.destroy(); self.on_save()
        except Exception as e: messagebox.showerror("خطأ", str(e), parent=self)