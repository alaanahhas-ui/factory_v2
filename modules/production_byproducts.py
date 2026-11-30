# -*- coding: utf-8 -*-
"""
Factory v3 - BOM Byproducts (Odoo 17-style)
============================================
Provides:
  - ByproductDialog          : add/edit a byproduct in a BOM
  - ByproductsListDialog     : manage all byproducts for a BOM
  - receive_byproducts()     : called from post_finish_receipt to receive byproducts

Logic:
  - Byproduct unit_cost from bom_byproducts.unit_cost
  - Byproducts receive as separate finish_receipt lines (byproduct_id)
  - Dr Inventory / Cr WIP at byproduct unit_cost * qty
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, setup_dynamic_window


def _safe_float(text, default=0.0):
    try:
        return float(str(text).replace(",", "").strip() or default)
    except Exception:
        return default


def _fmt_num(n):
    try:
        return "{:,.2f}".format(float(n))
    except Exception:
        return "0.00"


# ══════════════════════════════════════════════════════════════════
# receive_byproducts — called from post_finish_receipt
# ══════════════════════════════════════════════════════════════════
def receive_byproducts(receipt_id, company_id=1, conn=None):
    """
    Process byproducts for a finish receipt:
      - Read lines from production_finish_receipt_lines WHERE byproduct_id IS NOT NULL
      - For each: stock_move IN, post_entry Dr Inventory / Cr WIP
      - Update serial state if applicable
    """
    from core.stock_engine import apply_stock_move
    from core.accounting_engine import post_entry, get_mapping

    own_conn = conn is None
    if own_conn:
        conn = get_conn()

    try:
        cur = conn.cursor()
        # Read receipt header for warehouse + order_no + receipt_no
        cur.execute("""
            SELECT fr.*, po.order_no, po.warehouse_id AS po_warehouse_id
            FROM production_finish_receipts fr
            JOIN production_orders po ON fr.order_id = po.id
            WHERE fr.id=?
        """, (receipt_id,))
        rc = cur.fetchone()
        if not rc:
            return 0
        wh_id = rc["warehouse_id"] or rc["po_warehouse_id"]
        if not wh_id:
            return 0

        cur.execute("""
            SELECT id, byproduct_id, quantity, unit_cost, byproduct_lot_serial_id
            FROM production_finish_receipt_lines
            WHERE receipt_id=? AND byproduct_id IS NOT NULL
        """, (receipt_id,))
        bp_lines = cur.fetchall()
        if not bp_lines:
            if own_conn:
                conn.close()
            return 0

        inv_acc = get_mapping("inventory_account", company_id)
        wip_acc = get_mapping("wip_account", company_id)
        if not inv_acc or not wip_acc:
            # Can't post accounting — just do stock moves
            inv_acc = wip_acc = None

        total_cost = 0.0
        for l in bp_lines:
            qty = _safe_float(l["quantity"])
            if qty <= 0:
                continue
            uc = _safe_float(l["unit_cost"])
            apply_stock_move(
                company_id=company_id, item_id=l["byproduct_id"],
                source_warehouse_id=None, dest_warehouse_id=wh_id,
                quantity=qty, unit_cost=uc, move_type="in",
                reference_type="production_byproduct",
                reference_id=receipt_id,
                reference_no=rc["receipt_no"] + "-BP",
                move_date=rc["receipt_date"],
                notes=f"استلام منتج ثانوي - {rc['order_no']}",
                conn=conn, create_je=False,
            )
            total_cost += qty * uc

            # Serial handling
            lsid = l["byproduct_lot_serial_id"]
            if lsid:
                cur.execute("""
                    UPDATE stock_lot_serials
                    SET state='available', remaining_qty=?,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (qty, lsid))

        # Single JE for all byproducts
        if total_cost > 0.01 and inv_acc and wip_acc:
            post_entry(
                company_id=company_id,
                description=f"منتجات ثانوية {rc['order_no']}",
                lines=[
                    {"account_id": inv_acc, "debit": total_cost, "credit": 0,
                     "description": "مخزون منتجات ثانوية"},
                    {"account_id": wip_acc, "debit": 0, "credit": total_cost,
                     "description": "خصم WIP للمنتجات الثانوية"},
                ],
                source_type="production_byproduct",
                source_id=receipt_id,
                entry_date=rc["receipt_date"], conn=conn,
            )

        if own_conn:
            conn.commit(); conn.close()
        return len(bp_lines)
    except Exception:
        if own_conn:
            conn.rollback(); conn.close()
        raise


# ══════════════════════════════════════════════════════════════════
# ByproductDialog
# ══════════════════════════════════════════════════════════════════
class ByproductDialog(tk.Toplevel):
    def __init__(self, parent, company_id, bom_id, on_save=None, bp_id=None):
        super().__init__(parent)
        self.company_id = company_id
        self.bom_id = bom_id
        self.on_save = on_save
        self.bp_id = bp_id

        c = get_colors()
        setup_dynamic_window(self, "تعديل منتج ثانوي" if bp_id else "منتج ثانوي جديد", 650, 480)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        self._build(c)
        if bp_id:
            self._load(bp_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="المنتج *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self._prod_map = self._load_products()
        self.prod_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.prod_var, values=list(self._prod_map.keys()),
                     state="readonly", width=45).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.qty_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self._uom_map = self._load_uoms()
        self.uom_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.uom_var, values=[""] + list(self._uom_map.keys()),
                     state="readonly", width=35).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تكلفة الوحدة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.cost_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التسلسل:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.seq_var = tk.StringVar(value="10")
        tk.Entry(f, textvariable=self.seq_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=50, height=3)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

    def _load_products(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT id, code, name FROM items
                WHERE company_id=? AND is_deleted=0 AND is_active=1
                ORDER BY code
            """, (self.company_id,))
            rows = {f'{r["code"]} - {r["name"]}': r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _load_uoms(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, code, name FROM uoms WHERE company_id=? AND is_deleted=0 ORDER BY id",
                        (self.company_id,))
            rows = {f'{r["code"]} - {r["name"]}': r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _load(self, bpid):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT bp.*, i.code AS item_code, i.name AS item_name
                FROM bom_byproducts bp
                LEFT JOIN items i ON bp.product_id = i.id
                WHERE bp.id=?
            """, (bpid,))
            r = cur.fetchone(); conn.close()
            if not r: return
            for k, v in self._prod_map.items():
                if v == r["product_id"]: self.prod_var.set(k); break
            self.qty_var.set(str(r["quantity"] or 1))
            for k, v in self._uom_map.items():
                if v == r["uom_id"]: self.uom_var.set(k); break
            self.cost_var.set(str(r["unit_cost"] or 0))
            self.seq_var.set(str(r["sequence"] or 10))
            if r["notes"]: self.notes_text.insert("1.0", r["notes"])
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self)

    def _save(self):
        product_id = self._prod_map.get(self.prod_var.get())
        if not product_id:
            messagebox.showwarning("تنبيه", "اختر المنتج", parent=self); return
        qty = _safe_float(self.qty_var.get(), 1.0)
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية > 0", parent=self); return

        uom_id = self._uom_map.get(self.uom_var.get())
        unit_cost = _safe_float(self.cost_var.get(), 0.0)
        sequence = int(_safe_float(self.seq_var.get(), 10))
        notes = self.notes_text.get("1.0", "end").strip() or None

        # Uniqueness check: same product in same BOM
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.bp_id:
                cur.execute("""
                    SELECT id FROM bom_byproducts
                    WHERE bom_id=? AND product_id=? AND id != ?
                """, (self.bom_id, product_id, self.bp_id))
            else:
                cur.execute("""
                    SELECT id FROM bom_byproducts
                    WHERE bom_id=? AND product_id=?
                """, (self.bom_id, product_id))
            if cur.fetchone():
                messagebox.showerror("تنبيه", "هذا المنتج مضاف بالفعل كمنتج ثانوي", parent=self)
                conn.close(); return
        except Exception:
            pass

        try:
            if self.bp_id:
                cur.execute("""
                    UPDATE bom_byproducts SET
                        product_id=?, quantity=?, uom_id=?,
                        unit_cost=?, sequence=?, notes=?
                    WHERE id=?
                """, (product_id, qty, uom_id, unit_cost, sequence, notes, self.bp_id))
            else:
                cur.execute("""
                    INSERT INTO bom_byproducts
                        (bom_id, product_id, quantity, uom_id, unit_cost, sequence, notes)
                    VALUES (?,?,?,?,?,?,?)
                """, (self.bom_id, product_id, qty, uom_id, unit_cost, sequence, notes))
            conn.commit(); conn.close()
        except Exception as e:
            try: conn.rollback(); conn.close()
            except Exception: pass
            messagebox.showerror("خطأ", f"تعذر الحفظ: {e}", parent=self); return

        messagebox.showinfo("تم", "تم الحفظ", parent=self)
        try:
            if self.on_save: self.on_save()
        except Exception: pass
        self.destroy()


# ══════════════════════════════════════════════════════════════════
# ByproductsListDialog
# ══════════════════════════════════════════════════════════════════
class ByproductsListDialog(tk.Toplevel):
    def __init__(self, parent, company_id, bom_id, on_close=None):
        super().__init__(parent)
        self.company_id = company_id
        self.bom_id = bom_id
        self.on_close = on_close

        c = get_colors()
        setup_dynamic_window(self, "المنتجات الثانوية للـ BOM", 800, 500)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        self._build(c)
        self._refresh()

    def _build(self, c):
        top = tk.Frame(self, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        make_button(top, "➕ جديد", self._add, "success", 14).pack(side="right", padx=3)
        make_button(top, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(top, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(top, "🔄 تحديث", self._refresh, "primary", 12).pack(side="right", padx=3)

        cols = ("ID", "المنتج", "الكمية", "الوحدة", "التكلفة", "الإجمالي", "التسلسل")
        widths = [50, 240, 80, 80, 100, 100, 80]
        self.tree = make_tree(self, cols, widths, 16)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self.tree.bind("<Double-1>", lambda e: self._edit())

        self.status_label = tk.Label(self, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT bp.*, i.code AS item_code, i.name AS item_name,
                       u.code AS uom_code
                FROM bom_byproducts bp
                LEFT JOIN items i ON bp.product_id = i.id
                LEFT JOIN uoms u ON bp.uom_id = u.id
                WHERE bp.bom_id=?
                ORDER BY bp.sequence, bp.id
            """, (self.bom_id,))
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self); return
        for r in rows:
            prod_label = f'{r["item_code"] or ""} - {r["item_name"] or ""}'
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], prod_label, _fmt_num(r["quantity"]),
                r["uom_code"] or "-", _fmt_num(r["unit_cost"]),
                _fmt_num(_safe_float(r["quantity"]) * _safe_float(r["unit_cost"])),
                r["sequence"],
            ))
        self.status_label.config(text=f"إجمالي: {len(rows)} منتج ثانوي")

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _add(self):
        ByproductDialog(self, self.company_id, self.bom_id, on_save=self._refresh)

    def _edit(self):
        bpid = self._sel()
        if bpid:
            ByproductDialog(self, self.company_id, self.bom_id, on_save=self._refresh, bp_id=bpid)

    def _delete(self):
        bpid = self._sel()
        if not bpid: return
        if not messagebox.askyesno("تأكيد", "حذف المنتج الثانوي؟", parent=self): return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("DELETE FROM bom_byproducts WHERE id=?", (bpid,))
            conn.commit(); conn.close()
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)


__all__ = [
    "ByproductDialog",
    "ByproductsListDialog",
    "receive_byproducts",
]
