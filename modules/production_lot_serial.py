# -*- coding: utf-8 -*-
"""Factory v3 — Production Lot/Serial Tracking (Odoo 17-style)"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, setup_dynamic_window

STATE_LABELS = {
    "draft": "مسودة", "available": "متاح", "reserved": "محجوز",
    "consumed": "مستهلك", "expired": "منتهي الصلاحية",
}
SOURCE_LABELS = {
    "manual": "يدوي", "purchase": "شراء",
    "production": "إنتاج", "adjustment": "تسوية",
}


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
# HELPERS (called by posting hooks)
# ══════════════════════════════════════════════════════════════════
def record_lot_consumption(company_id, order_id, issue_id, issue_line_id,
                           lot_serial_id, item_id, quantity, notes=None, conn=None):
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO production_lot_consumption
                (company_id, order_id, issue_id, issue_line_id,
                 lot_serial_id, item_id, quantity, notes)
            VALUES (?,?,?,?,?,?,?,?)
        """, (company_id, order_id, issue_id, issue_line_id,
              lot_serial_id, item_id, quantity, notes))
        cur.execute("""
            UPDATE stock_lot_serials
            SET remaining_qty = MAX(COALESCE(remaining_qty,0) - ?, 0),
                updated_at = CURRENT_TIMESTAMP
            WHERE id=?
        """, (quantity, lot_serial_id))
        cur.execute("""
            UPDATE stock_lot_serials SET state='consumed'
            WHERE id=? AND COALESCE(remaining_qty,0) <= 0.001
              AND state != 'consumed'
        """, (lot_serial_id,))
        if own_conn:
            conn.commit()
        return True
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def record_lot_output(company_id, order_id, receipt_id, receipt_line_id,
                      lot_serial_id, item_id, quantity, conn=None):
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO production_lot_output
                (company_id, order_id, receipt_id, receipt_line_id,
                 lot_serial_id, item_id, quantity)
            VALUES (?,?,?,?,?,?,?)
        """, (company_id, order_id, receipt_id, receipt_line_id,
              lot_serial_id, item_id, quantity))
        if own_conn:
            conn.commit()
        return True
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def expire_old_lots(company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        cur.execute("""
            UPDATE stock_lot_serials
            SET state='expired', updated_at=CURRENT_TIMESTAMP
            WHERE company_id=? AND COALESCE(is_deleted,0)=0
              AND expiry_date IS NOT NULL AND expiry_date < ?
              AND state NOT IN ('expired','consumed')
        """, (company_id, today))
        n = cur.rowcount
        conn.commit()
        return n
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_available_lots(item_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT * FROM stock_lot_serials
            WHERE company_id=? AND item_id=?
              AND COALESCE(is_deleted,0)=0
              AND state='available'
              AND COALESCE(remaining_qty,0) > 0.0001
            ORDER BY
              CASE WHEN expiry_date IS NULL THEN 1 ELSE 0 END,
              expiry_date ASC,
              manufacturing_date ASC,
              id ASC
        """, (company_id, item_id))
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return rows
    except Exception:
        conn.close()
        return []


# ══════════════════════════════════════════════════════════════════
# LotSerialDialog
# ══════════════════════════════════════════════════════════════════
class LotSerialDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_id=None, on_save=None, ls_id=None):
        super().__init__(parent)
        self.company_id = company_id
        self.item_id = item_id
        self.on_save = on_save
        self.ls_id = ls_id
        c = get_colors()
        setup_dynamic_window(self, "تعديل Lot/Serial" if ls_id else "Lot/Serial جديد", 700, 560)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass
        self._build(c)
        if ls_id:
            self._load(ls_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0
        tk.Label(f, text="الصنف *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self._item_map = self._load_items()
        self.item_var = tk.StringVar()
        if self.item_id:
            for k, v in self._item_map.items():
                if v == self.item_id: self.item_var.set(k); break
        ttk.Combobox(f, textvariable=self.item_var, values=list(self._item_map.keys()),
                     state="readonly" if self.item_id else "normal", width=45).grid(
            row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1
        tk.Label(f, text="النوع *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.kind_var = tk.StringVar(value="serial")
        kf = tk.Frame(f, bg=c["bg"])
        kf.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        tk.Radiobutton(kf, text="Serial (فريد)", variable=self.kind_var,
                       value="serial", bg=c["bg"], command=self._on_kind_change).pack(side="right", padx=8)
        tk.Radiobutton(kf, text="Lot (كمية)", variable=self.kind_var,
                       value="lot", bg=c["bg"], command=self._on_kind_change).pack(side="right", padx=8)
        r += 1
        tk.Label(f, text="رقم Lot:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.lot_var = tk.StringVar()
        self.lot_entry = tk.Entry(f, textvariable=self.lot_var, width=30)
        self.lot_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1
        tk.Label(f, text="رقم Serial:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.serial_var = tk.StringVar()
        self.serial_entry = tk.Entry(f, textvariable=self.serial_var, width=30)
        self.serial_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1
        tk.Label(f, text="الكمية (Lot):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value="1")
        self.qty_entry = tk.Entry(f, textvariable=self.qty_var, width=20)
        self.qty_entry.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1
        tk.Label(f, text="تاريخ التصنيع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.mfg_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.mfg_date_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1
        tk.Label(f, text="تاريخ الانتهاء:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.expiry_var = tk.StringVar()
        tk.Entry(f, textvariable=self.expiry_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1
        tk.Label(f, text="المصدر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.source_var = tk.StringVar(value="manual")
        ttk.Combobox(f, textvariable=self.source_var, values=list(SOURCE_LABELS.keys()),
                     state="readonly", width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1
        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=50, height=3)
        self.notes_text.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        self._on_kind_change()

    def _load_items(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, code, name FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code", (self.company_id,))
            rows = {f'{r["code"]} - {r["name"]}': r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _on_kind_change(self):
        kind = self.kind_var.get()
        if kind == "serial":
            self.qty_var.set("1"); self.qty_entry.configure(state="disabled")
            self.serial_entry.configure(state="normal")
        else:
            self.qty_entry.configure(state="normal")
            self.serial_entry.configure(state="disabled")

    def _load(self, lsid):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT * FROM stock_lot_serials WHERE id=?", (lsid,))
            r = cur.fetchone(); conn.close()
            if not r: return
            for k, v in self._item_map.items():
                if v == r["item_id"]: self.item_var.set(k); break
            if r["serial_no"]:
                self.kind_var.set("serial"); self.serial_var.set(r["serial_no"] or "")
            else:
                self.kind_var.set("lot"); self.lot_var.set(r["lot_no"] or "")
                self.qty_var.set(str(r["quantity"] or 0))
            self.mfg_date_var.set(r["manufacturing_date"] or "")
            self.expiry_var.set(r["expiry_date"] or "")
            self.source_var.set(r["source"] or "manual")
            if r["notes"]: self.notes_text.insert("1.0", r["notes"])
            self._on_kind_change()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self)

    def _save(self):
        item_id = self._item_map.get(self.item_var.get())
        if not item_id:
            messagebox.showwarning("تنبيه", "اختر الصنف", parent=self); return
        kind = self.kind_var.get()
        lot_no = self.lot_var.get().strip() if kind == "lot" else None
        serial_no = self.serial_var.get().strip() if kind == "serial" else None
        if kind == "serial" and not serial_no:
            messagebox.showwarning("تنبيه", "رقم Serial مطلوب", parent=self); return
        if kind == "lot" and not lot_no:
            messagebox.showwarning("تنبيه", "رقم Lot مطلوب", parent=self); return
        qty = _safe_float(self.qty_var.get(), 1.0) if kind == "lot" else 1.0
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية > 0", parent=self); return
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.ls_id:
                cur.execute("""
                    UPDATE stock_lot_serials SET
                        item_id=?, lot_no=?, serial_no=?, quantity=?,
                        manufacturing_date=?, expiry_date=?,
                        source=?, notes=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (item_id, lot_no, serial_no, qty,
                      self.mfg_date_var.get() or None,
                      self.expiry_var.get() or None,
                      self.source_var.get(),
                      self.notes_text.get("1.0", "end").strip() or None,
                      self.ls_id))
            else:
                cur.execute("""
                    INSERT INTO stock_lot_serials
                        (company_id, item_id, lot_no, serial_no, quantity,
                         remaining_qty, manufacturing_date, expiry_date,
                         state, source, notes)
                    VALUES (?,?,?,?,?,?,?,?,'available',?,?)
                """, (self.company_id, item_id, lot_no, serial_no, qty, qty,
                      self.mfg_date_var.get() or None,
                      self.expiry_var.get() or None,
                      self.source_var.get(),
                      self.notes_text.get("1.0", "end").strip() or None))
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
# SelectLotDialog
# ══════════════════════════════════════════════════════════════════
class SelectLotDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_id, required_qty=0.0):
        super().__init__(parent)
        self.company_id = company_id
        self.item_id = item_id
        self.required_qty = required_qty
        self.result = None
        c = get_colors()
        setup_dynamic_window(self, "اختيار Lot/Serial", 800, 500)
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
        info_text = "المطلوب: {}".format(_fmt_num(self.required_qty)) if self.required_qty > 0 else ""
        tk.Label(top, text=info_text, bg=c["bg"], font=("Arial", 10, "bold")).pack(side="right")
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "✅ اختيار", self._confirm, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)
        make_button(btn, "➕ Lot/Serial جديد", self._add_new, "primary", 16).pack(side="left", padx=10)
        cols = ("ID", "Lot", "Serial", "الكمية", "المتبقي", "الانتهاء", "الحالة")
        widths = [50, 130, 130, 80, 80, 100, 90]
        self.tree = make_tree(self, cols, widths, 16)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self.tree.bind("<Double-1>", lambda e: self._confirm())
        self.status_label = tk.Label(self, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        lots = get_available_lots(self.item_id, self.company_id)
        for l in lots:
            self.tree.insert("", "end", iid=str(l["id"]), values=(
                l["id"], l["lot_no"] or "-", l["serial_no"] or "-",
                _fmt_num(l["quantity"]), _fmt_num(l["remaining_qty"]),
                l["expiry_date"] or "-",
                STATE_LABELS.get(l["state"], l["state"]),
            ))
        self.status_label.config(text=f"متاح: {len(lots)} سجل")

    def _add_new(self):
        LotSerialDialog(self, self.company_id, item_id=self.item_id, on_save=self._refresh)

    def _confirm(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("تنبيه", "اختر Lot/Serial", parent=self); return
        lsid = int(s[0])
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT * FROM stock_lot_serials WHERE id=?", (lsid,))
            r = cur.fetchone(); conn.close()
            if r:
                self.result = dict(r)
                self.destroy()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)


# ══════════════════════════════════════════════════════════════════
# SelectSerialDialog
# ══════════════════════════════════════════════════════════════════
class SelectSerialDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_id, quantity=1.0,
                 allow_new=True, mode="existing"):
        super().__init__(parent)
        self.company_id = company_id
        self.item_id = item_id
        self.quantity = quantity
        self.allow_new = allow_new
        self.mode = mode
        self.result = None
        c = get_colors()
        setup_dynamic_window(self, "اختيار Serial", 820, 560)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass
        self._build(c)
        if self.mode == "existing":
            self._refresh()

    def _build(self, c):
        top = tk.Frame(self, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text=f"الكمية: {_fmt_num(self.quantity)}", bg=c["bg"],
                 font=("Arial", 10, "bold")).pack(side="right")
        mode_frame = tk.Frame(self, bg=c["bg"])
        mode_frame.pack(fill="x", padx=15, pady=5)
        tk.Label(mode_frame, text="الوضع:", bg=c["bg"]).pack(side="right", padx=5)
        self.mode_var = tk.StringVar(value=self.mode)
        tk.Radiobutton(mode_frame, text="اختيار موجود", variable=self.mode_var,
                       value="existing", bg=c["bg"], command=self._on_mode_change).pack(side="right", padx=8)
        if self.allow_new:
            tk.Radiobutton(mode_frame, text="توليد جديد", variable=self.mode_var,
                           value="new", bg=c["bg"], command=self._on_mode_change).pack(side="right", padx=8)
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "✅ اختيار", self._confirm, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)
        make_button(btn, "➕ Serial جديد يدوياً", self._add_new, "primary", 18).pack(side="left", padx=10)
        self.container = tk.Frame(self, bg=c["bg"])
        self.container.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        # Existing frame
        self.existing_frame = tk.Frame(self.container, bg=c["bg"])
        cols = ("ID", "Serial", "الكمية", "المتبقي", "الانتهاء", "الحالة")
        widths = [50, 180, 80, 80, 100, 90]
        self.tree = make_tree(self.existing_frame, cols, widths, 14)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self._confirm())
        self.status_label = tk.Label(self.existing_frame, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", pady=5)
        # New frame
        self.new_frame = tk.Frame(self.container, bg=c["bg"])
        form = tk.Frame(self.new_frame, bg=c["bg"])
        form.pack(fill="x", pady=15)
        tk.Label(form, text="رقم Serial *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=0, column=0, sticky="e", padx=8, pady=8)
        self.new_serial_var = tk.StringVar()
        tk.Entry(form, textvariable=self.new_serial_var, width=40).grid(
            row=0, column=1, sticky="w", padx=8, pady=8)
        make_button(form, "🎲 توليد تلقائي", self._auto_generate, "info", 14).grid(
            row=0, column=2, sticky="w", padx=8, pady=8)
        tk.Label(form, text="تاريخ التصنيع:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=8, pady=8)
        self.new_mfg_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(form, textvariable=self.new_mfg_var, width=20).grid(row=1, column=1, sticky="w", padx=8, pady=8)
        tk.Label(form, text="تاريخ الانتهاء:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=8, pady=8)
        self.new_expiry_var = tk.StringVar()
        tk.Entry(form, textvariable=self.new_expiry_var, width=20).grid(row=2, column=1, sticky="w", padx=8, pady=8)
        tk.Label(form, text="ملاحظات:", bg=c["bg"]).grid(row=3, column=0, sticky="ne", padx=8, pady=8)
        self.new_notes_text = tk.Text(form, width=45, height=3)
        self.new_notes_text.grid(row=3, column=1, columnspan=2, sticky="w", padx=8, pady=8)
        self._on_mode_change()

    def _on_mode_change(self):
        mode = self.mode_var.get()
        if mode == "existing":
            self.new_frame.pack_forget()
            self.existing_frame.pack(fill="both", expand=True)
            self._refresh()
        else:
            self.existing_frame.pack_forget()
            self.new_frame.pack(fill="both", expand=True)
            if not self.new_serial_var.get():
                self._auto_generate()

    def _auto_generate(self):
        import random
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        serial = f"SN-{stamp}-{random.randint(100,999)}"
        self.new_serial_var.set(serial)

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        lots = get_available_lots(self.item_id, self.company_id)
        serials = [l for l in lots if l.get("serial_no")]
        for s in serials:
            self.tree.insert("", "end", iid=str(s["id"]), values=(
                s["id"], s["serial_no"], _fmt_num(s["quantity"]),
                _fmt_num(s["remaining_qty"]), s["expiry_date"] or "-",
                STATE_LABELS.get(s["state"], s["state"]),
            ))
        if self.status_label:
            self.status_label.config(text=f"متاح: {len(serials)} Serial")

    def _add_new(self):
        LotSerialDialog(self, self.company_id, item_id=self.item_id, on_save=self._refresh)
        self.mode_var.set("existing"); self._on_mode_change()

    def _confirm(self):
        mode = self.mode_var.get()
        if mode == "existing":
            s = self.tree.selection()
            if not s:
                messagebox.showwarning("تنبيه", "اختر Serial", parent=self); return
            lsid = int(s[0])
            try:
                conn = get_conn(); cur = conn.cursor()
                cur.execute("SELECT * FROM stock_lot_serials WHERE id=?", (lsid,))
                r = cur.fetchone(); conn.close()
                if r:
                    self.result = {"mode": "existing", "ls_id": lsid, "serial_no": r["serial_no"]}
                    self.destroy()
            except Exception as e:
                messagebox.showerror("خطأ", str(e), parent=self)
        else:
            serial = self.new_serial_var.get().strip()
            if not serial:
                messagebox.showwarning("تنبيه", "رقم Serial مطلوب", parent=self); return
            try:
                conn = get_conn(); cur = conn.cursor()
                cur.execute("""
                    SELECT id FROM stock_lot_serials
                    WHERE company_id=? AND item_id=? AND serial_no=?
                      AND COALESCE(is_deleted,0)=0
                """, (self.company_id, self.item_id, serial))
                if cur.fetchone():
                    conn.close()
                    messagebox.showerror("تنبيه", "الرقم مستخدم بالفعل", parent=self)
                    return
                cur.execute("""
                    INSERT INTO stock_lot_serials
                        (company_id, item_id, serial_no, quantity, remaining_qty,
                         manufacturing_date, expiry_date, state, source, notes)
                    VALUES (?,?,?,1,0,?,?, 'consumed', 'production', ?)
                """, (self.company_id, self.item_id, serial,
                      self.new_mfg_var.get() or None,
                      self.new_expiry_var.get() or None,
                      self.new_notes_text.get("1.0", "end").strip() or None))
                lsid = cur.lastrowid
                conn.commit(); conn.close()
                self.result = {"mode": "new", "ls_id": lsid, "serial_no": serial}
                self.destroy()
            except Exception as e:
                try: conn.rollback(); conn.close()
                except Exception: pass
                messagebox.showerror("خطأ", str(e), parent=self)


# ══════════════════════════════════════════════════════════════════
# LotSerialsListDialog
# ══════════════════════════════════════════════════════════════════
class LotSerialsListDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_id=None, on_close=None):
        super().__init__(parent)
        self.company_id = company_id
        self.item_id = item_id
        self.on_close = on_close
        c = get_colors()
        setup_dynamic_window(self, "Lot/Serial", 1000, 650)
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
        tk.Label(top, text="إدارة Lot/Serial", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).pack(side="right")
        tb = tk.Frame(self, bg=c["bg"])
        tb.pack(fill="x", padx=15, pady=5)
        make_button(tb, "➕ جديد", self._add, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "🔄 تحديث", self._refresh, "primary", 12).pack(side="right", padx=3)
        make_button(tb, "⏰ فحص المنتهية", self._expire, "info", 14).pack(side="left", padx=3)
        filter_frame = tk.Frame(self, bg=c["bg"])
        filter_frame.pack(fill="x", padx=15, pady=5)
        tk.Label(filter_frame, text="الحالة:", bg=c["bg"]).pack(side="right", padx=5)
        self.filter_var = tk.StringVar(value="all")
        for key, label in [("all", "الكل")] + list(STATE_LABELS.items()):
            tk.Radiobutton(filter_frame, text=label, variable=self.filter_var,
                           value=key, bg=c["bg"], command=self._refresh).pack(side="right", padx=4)
        cols = ("ID", "الصنف", "Lot", "Serial", "الكمية", "المتبقي",
                "التصنيع", "الانتهاء", "المصدر", "الحالة")
        widths = [50, 200, 130, 130, 80, 80, 100, 100, 90, 90]
        self.tree = make_tree(self, cols, widths, 18)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self.status_label = tk.Label(self, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            state_filter = self.filter_var.get()
            sql = """
                SELECT ls.*, i.code AS item_code, i.name AS item_name
                FROM stock_lot_serials ls
                LEFT JOIN items i ON ls.item_id = i.id
                WHERE ls.company_id=? AND COALESCE(ls.is_deleted,0)=0
            """
            params = [self.company_id]
            if self.item_id:
                sql += " AND ls.item_id=?"; params.append(self.item_id)
            if state_filter != "all":
                sql += " AND ls.state=?"; params.append(state_filter)
            sql += " ORDER BY ls.id DESC LIMIT 500"
            cur.execute(sql, params)
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self); return
        for r in rows:
            item_label = f'{r["item_code"] or ""} - {r["item_name"] or ""}' if r["item_code"] else "-"
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], item_label, r["lot_no"] or "-", r["serial_no"] or "-",
                _fmt_num(r["quantity"]), _fmt_num(r["remaining_qty"]),
                r["manufacturing_date"] or "-", r["expiry_date"] or "-",
                SOURCE_LABELS.get(r["source"], r["source"] or "-"),
                STATE_LABELS.get(r["state"], r["state"])))
        self.status_label.config(text=f"إجمالي: {len(rows)} سجل")

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _add(self):
        LotSerialDialog(self, self.company_id, item_id=self.item_id, on_save=self._refresh)

    def _edit(self):
        lsid = self._sel()
        if lsid:
            LotSerialDialog(self, self.company_id, on_save=self._refresh, ls_id=lsid)

    def _delete(self):
        lsid = self._sel()
        if not lsid: return
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self): return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE stock_lot_serials SET is_deleted=1 WHERE id=?", (lsid,))
            conn.commit(); conn.close()
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)

    def _expire(self):
        try:
            n = expire_old_lots(self.company_id)
            messagebox.showinfo("تم", f"{n} سجل منتهي", parent=self)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)


# ══════════════════════════════════════════════════════════════════
# LotSerialBrowserTab
# ══════════════════════════════════════════════════════════════════
class LotSerialBrowserTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="🔢 Lot/Serial Tracking", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 13, "bold")).pack(side="right")
        tb = tk.Frame(self.parent, bg=c["bg"])
        tb.pack(fill="x", padx=15, pady=5)
        make_button(tb, "➕ Lot/Serial جديد", self._add, "success", 16).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "🔄 تحديث", self._refresh, "primary", 12).pack(side="right", padx=3)
        make_button(tb, "⏰ فحص المنتهية", self._expire, "info", 14).pack(side="left", padx=3)
        filter_frame = tk.Frame(self.parent, bg=c["bg"])
        filter_frame.pack(fill="x", padx=15, pady=5)
        tk.Label(filter_frame, text="الحالة:", bg=c["bg"]).pack(side="right", padx=5)
        self.filter_var = tk.StringVar(value="all")
        for key, label in [("all", "الكل")] + list(STATE_LABELS.items()):
            tk.Radiobutton(filter_frame, text=label, variable=self.filter_var,
                           value=key, bg=c["bg"], command=self._refresh).pack(side="right", padx=4)
        cols = ("ID", "الصنف", "Lot", "Serial", "الكمية", "المتبقي",
                "التصنيع", "الانتهاء", "المصدر", "الحالة")
        widths = [50, 220, 130, 130, 80, 80, 100, 100, 90, 90]
        self.tree = make_tree(self.parent, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self.status_label = tk.Label(self.parent, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)
        self._refresh()

    def _refresh(self):
        if self.tree is None: return
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            state_filter = self.filter_var.get()
            sql = """
                SELECT ls.*, i.code AS item_code, i.name AS item_name
                FROM stock_lot_serials ls
                LEFT JOIN items i ON ls.item_id = i.id
                WHERE ls.company_id=? AND COALESCE(ls.is_deleted,0)=0
            """
            params = [self.company_id]
            if state_filter != "all":
                sql += " AND ls.state=?"; params.append(state_filter)
            sql += " ORDER BY ls.id DESC LIMIT 500"
            cur.execute(sql, params)
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent); return
        for r in rows:
            item_label = f'{r["item_code"] or ""} - {r["item_name"] or ""}' if r["item_code"] else "-"
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], item_label, r["lot_no"] or "-", r["serial_no"] or "-",
                _fmt_num(r["quantity"]), _fmt_num(r["remaining_qty"]),
                r["manufacturing_date"] or "-", r["expiry_date"] or "-",
                SOURCE_LABELS.get(r["source"], r["source"] or "-"),
                STATE_LABELS.get(r["state"], r["state"])))
        self.status_label.config(text=f"إجمالي: {len(rows)} سجل")

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _add(self):
        LotSerialDialog(self.parent, self.company_id, on_save=self._refresh)

    def _edit(self):
        lsid = self._sel()
        if lsid:
            LotSerialDialog(self.parent, self.company_id, on_save=self._refresh, ls_id=lsid)

    def _delete(self):
        lsid = self._sel()
        if not lsid: return
        if not messagebox.askyesno("تأكيد", "حذف؟", parent=self.parent): return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE stock_lot_serials SET is_deleted=1 WHERE id=?", (lsid,))
            conn.commit(); conn.close()
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)

    def _expire(self):
        try:
            n = expire_old_lots(self.company_id)
            messagebox.showinfo("تم", f"{n} سجل منتهي", parent=self.parent)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent)


__all__ = [
    "LotSerialDialog", "SelectLotDialog", "SelectSerialDialog",
    "LotSerialsListDialog", "LotSerialBrowserTab",
    "record_lot_consumption", "record_lot_output",
    "expire_old_lots", "get_available_lots",
    "STATE_LABELS", "SOURCE_LABELS",
]
