# -*- coding: utf-8 -*-
"""
MRP Planning (Odoo 17 aligned) — v3.1
======================================
A) Fallback stock lookup — الأصناف اللي ملهاش warehouse_stock بتقرأ items.stock
B) MRP Analysis Tab + Export to Excel + Traceability + Create MO from Shortage
"""
import os
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from datetime import datetime
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, generate_code_safe

# openpyxl optional
try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    HAS_EXCEL = True
except ImportError:
    HAS_EXCEL = False


# ============================================================
# HELPERS
# ============================================================
def _d(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0


def _default_warehouse(cur, company_id):
    cur.execute("""
        SELECT id FROM warehouses
        WHERE company_id=? AND is_deleted=0 AND is_active=1
        ORDER BY CASE WHEN warehouse_type='main' THEN 0 ELSE 1 END, id
        LIMIT 1
    """, (company_id,))
    r = cur.fetchone()
    return r["id"] if r else None


def _free_qty(cur, company_id, item_id, warehouse_id=None):
    """
    free_qty — Odoo-style:
      1) يقرأ من warehouse_stock.available_qty
      2) Fallback: items.stock لو مفيش سجل
    """
    if warehouse_id:
        cur.execute("""
            SELECT COALESCE(quantity,0) AS q, COALESCE(reserved_qty,0) AS r,
                   COALESCE(available_qty,0) AS av
            FROM warehouse_stock
            WHERE company_id=? AND warehouse_id=? AND item_id=?
        """, (company_id, warehouse_id, item_id))
        r = cur.fetchone()
        if r:
            return _d(r["av"]), _d(r["q"]), _d(r["r"])
        # fallback
        cur.execute("SELECT stock FROM items WHERE id=?", (item_id,))
        rr = cur.fetchone()
        s = _d(rr["stock"]) if rr else 0.0
        return s, s, 0.0
    # sum across warehouses
    cur.execute("""
        SELECT COALESCE(SUM(quantity),0) AS q,
               COALESCE(SUM(reserved_qty),0) AS r,
               COALESCE(SUM(available_qty),0) AS av
        FROM warehouse_stock
        WHERE company_id=? AND item_id=?
    """, (company_id, item_id))
    r = cur.fetchone()
    if r and (_d(r["q"]) > 0 or _d(r["av"]) > 0):
        return _d(r["av"]), _d(r["q"]), _d(r["r"])
    # fallback
    cur.execute("SELECT stock FROM items WHERE id=?", (item_id,))
    rr = cur.fetchone()
    s = _d(rr["stock"]) if rr else 0.0
    return s, s, 0.0


def _incoming_qty(cur, company_id, item_id):
    total = 0.0
    try:
        cur.execute("""
            SELECT COALESCE(SUM(pol.quantity - COALESCE(pol.qty_received,0)),0) AS qty
            FROM purchase_order_lines pol
            JOIN purchase_orders po ON pol.order_id = po.id
            WHERE po.company_id=? AND pol.item_id=? AND po.is_deleted=0
              AND po.state IN ('draft','sent','confirmed','purchase')
        """, (company_id, item_id))
        total += _d(cur.fetchone()["qty"])
    except Exception:
        pass
    try:
        cur.execute("""
            SELECT COALESCE(SUM(prl.quantity),0) AS qty
            FROM purchase_receipt_lines prl
            JOIN purchase_receipts pr ON prl.receipt_id = pr.id
            WHERE pr.company_id=? AND prl.item_id=? AND pr.is_deleted=0
              AND pr.status IN ('draft','assigned','ready')
        """, (company_id, item_id))
        total += _d(cur.fetchone()["qty"])
    except Exception:
        pass
    return total


def _outgoing_qty(cur, company_id, item_id):
    try:
        cur.execute("""
            SELECT COALESCE(SUM(sol.quantity - COALESCE(sol.qty_delivered,0)),0) AS qty
            FROM sales_order_lines sol
            JOIN sales_orders so ON sol.order_id = so.id
            WHERE so.company_id=? AND sol.item_id=? AND so.is_deleted=0
              AND so.state IN ('draft','sent','sale')
        """, (company_id, item_id))
        return _d(cur.fetchone()["qty"])
    except Exception:
        return 0.0


def _forecast_demand(cur, company_id, item_id):
    so_qty = 0.0
    try:
        cur.execute("""
            SELECT COALESCE(SUM(sol.quantity),0) AS qty
            FROM sales_order_lines sol
            JOIN sales_orders so ON sol.order_id = so.id
            WHERE so.company_id=? AND sol.item_id=? AND so.is_deleted=0
              AND so.state IN ('sale','done')
        """, (company_id, item_id))
        so_qty = _d(cur.fetchone()["qty"])
    except Exception:
        pass
    inv_qty = 0.0
    try:
        cur.execute("""
            SELECT COALESCE(SUM(sil.quantity),0) AS qty
            FROM sales_invoice_lines sil
            JOIN sales_invoices si ON sil.invoice_id = si.id
            WHERE si.company_id=? AND sil.item_id=? AND si.is_deleted=0
              AND si.status='posted'
              AND si.invoice_date >= date('now','start of month')
        """, (company_id, item_id))
        inv_qty = _d(cur.fetchone()["qty"])
    except Exception:
        pass
    return max(so_qty, inv_qty)


def _planned_mo_qty(cur, company_id, item_id):
    try:
        cur.execute("""
            SELECT COALESCE(SUM(quantity - COALESCE(qty_produced,0)),0) AS qty
            FROM production_orders
            WHERE company_id=? AND product_id=? AND is_deleted=0
              AND status IN ('draft','confirmed','in_progress')
        """, (company_id, item_id))
        return _d(cur.fetchone()["qty"])
    except Exception:
        return 0.0


def _valuation_cost(cur, company_id, item_id):
    try:
        cur.execute("""
            SELECT COALESCE(SUM(remaining_value),0) AS rv,
                   COALESCE(SUM(remaining_qty),0) AS rq
            FROM stock_valuation_layer
            WHERE company_id=? AND item_id=?
        """, (company_id, item_id))
        r = cur.fetchone()
        if r and _d(r["rq"]) > 0:
            return _d(r["rv"]) / _d(r["rq"])
    except Exception:
        pass
    cur.execute("SELECT cost FROM items WHERE id=?", (item_id,))
    r = cur.fetchone()
    return _d(r["cost"]) if r else 0.0


# ============================================================
# EXCEL EXPORT HELPER
# ============================================================
def _export_tree_to_excel(tree, filename, sheet_name="Report", title="MRP Report"):
    """يصدّر محتوى ttk.Treeview إلى Excel."""
    if not HAS_EXCEL:
        messagebox.showerror("openpyxl مطلوب",
                             "install: pip install openpyxl")
        return False
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.sheet_view.rightToLeft = True  # RTL للعربية

    # Title
    ws.merge_cells(start_row=1, start_column=1,
                   end_row=1, end_column=len(tree["columns"]))
    tcell = ws.cell(row=1, column=1, value=title)
    tcell.font = Font(bold=True, size=14)
    tcell.alignment = Alignment(horizontal="center")

    # Date
    ws.merge_cells(start_row=2, start_column=1,
                   end_row=2, end_column=len(tree["columns"]))
    dcell = ws.cell(row=2, column=1,
                    value=f"Generated: {datetime.now():%Y-%m-%d %H:%M}")
    dcell.font = Font(italic=True, size=10)

    # Headers
    header_row = 4
    for idx, col in enumerate(tree["columns"], start=1):
        c = ws.cell(row=header_row, column=idx, value=col)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(horizontal="center")

    # Rows
    for ridx, item_id in enumerate(tree.get_children(), start=header_row+1):
        vals = tree.item(item_id, "values")
        for cidx, v in enumerate(vals, start=1):
            cell = ws.cell(row=ridx, column=cidx, value=v)
            cell.alignment = Alignment(horizontal="center")

    # Auto-width
    for idx, col in enumerate(tree["columns"], start=1):
        max_len = len(str(col))
        for item_id in tree.get_children():
            v = tree.item(item_id, "values")[idx-1]
            max_len = max(max_len, len(str(v)))
        ws.column_dimensions[ws.cell(row=header_row, column=idx).column_letter].width = min(max_len + 3, 40)

    try:
        wb.save(filename)
        return True
    except Exception as e:
        messagebox.showerror("خطأ", f"فشل الحفظ: {e}")
        return False


def _export_btn(tree, sheet_name, title, parent):
    """يضيف زر Excel ويطلب المسار."""
    def _do():
        fn = filedialog.asksaveasfilename(
            parent=parent,
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialfile=f"{sheet_name}_{datetime.now():%Y%m%d_%H%M}.xlsx")
        if not fn:
            return
        if _export_tree_to_excel(tree, fn, sheet_name, title):
            messagebox.showinfo("تم", f"✅ تم الحفظ في:\n{fn}", parent=parent)
    return _do


# ============================================================
# MODULE ROOT
# ============================================================
class MRPPlanningModule:
    def __init__(self, app):
        self.app = app
        self.company_id = getattr(app, "current_company_id", 1)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content
        c = get_colors()
        h = tk.Frame(parent, bg=c["primary"], height=50)
        h.pack(fill="x"); h.pack_propagate(False)
        tk.Label(h, text="📅 التخطيط الإنتاجي (MPS — Odoo 17)",
                 bg=c["primary"], fg="white",
                 font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        nb = ttk.Notebook(parent)
        nb.pack(fill="both", expand=True, padx=10, pady=10)

        t1 = tk.Frame(nb, bg=c["bg"]); nb.add(t1, text="📅 خطة الإنتاج (MPS)")
        MPSTab(self.app, self.company_id, t1).build()

        t2 = tk.Frame(nb, bg=c["bg"]); nb.add(t2, text="🧩 احتياجات الخامات")
        RequirementsTab(self.app, self.company_id, t2).build()

        t3 = tk.Frame(nb, bg=c["bg"]); nb.add(t3, text="💰 تكلفة الخامات")
        CostPlanningTab(self.app, self.company_id, t3).build()

        t4 = tk.Frame(nb, bg=c["bg"]); nb.add(t4, text="🏭 الإنتاج الفعلي")
        ActualProductionTab(self.app, self.company_id, t4).build()

        t5 = tk.Frame(nb, bg=c["bg"]); nb.add(t5, text="📊 تحليل MRP")
        MRPAnalysisTab(self.app, self.company_id, t5).build()


# ============================================================
# MPS TAB
# ============================================================
class MPSTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent; self.tree = None

    def build(self):
        c = get_colors()
        bar = tk.Frame(self.parent, bg=c["bg"]); bar.pack(fill="x", padx=10, pady=5)

        tk.Label(bar, text="المخزن:", bg=c["bg"],
                 font=("Arial", 10, "bold")).pack(side="right", padx=5)
        self.wh_var = tk.StringVar(value="— كل المخازن —")
        self.wh_map = {}
        self._load_wh()
        ttk.Combobox(bar, textvariable=self.wh_var,
                     values=["— كل المخازن —"] + list(self.wh_map.keys()),
                     state="readonly", width=20).pack(side="right", padx=5)

        make_button(bar, "➕ إضافة خطة", self._add_manual, "success", 16).pack(side="left", padx=5)
        make_button(bar, "⚙️ Scheduler", self._scheduler, "warning", 18).pack(side="left", padx=5)
        make_button(bar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=5)
        make_button(bar, "📥 Excel", self._export_excel, "info", 10).pack(side="left", padx=5)

        s = tk.Frame(self.parent, bg=c["bg"]); s.pack(fill="x", padx=10, pady=(0,5))
        self.lbl_count = tk.Label(s, text="المنتجات: 0", bg=c["bg"],
                                  fg=c["primary"], font=("Arial", 11, "bold"))
        self.lbl_count.pack(side="right", padx=20)
        self.lbl_short = tk.Label(s, text="تحتاج إنتاج: 0", bg=c["bg"],
                                  fg=c["danger"], font=("Arial", 11, "bold"))
        self.lbl_short.pack(side="right", padx=20)
        self.lbl_sug = tk.Label(s, text="إجمالي مقترح: 0.00", bg=c["bg"],
                                fg=c["success"], font=("Arial", 11, "bold"))
        self.lbl_sug.pack(side="right", padx=20)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("كود", "المنتج", "المخزون", "المحجوز", "المتاح",
                "الوارد", "الصادر", "الطلب", "المخطط", "المتوقع",
                "الحد الأدنى", "الحد الأقصى", "المقترح", "أيام التوريد")
        widths = [80, 200, 80, 80, 80, 80, 80, 80, 80, 90, 90, 90, 90, 90]
        self.tree = make_tree(tf, cols, widths, 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._gen_mo())
        self._refresh()

    def _load_wh(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM warehouses "
                    "WHERE company_id=? AND is_deleted=0 AND is_active=1",
                    (self.company_id,))
        for r in cur.fetchall():
            self.wh_map[r["name"]] = r["id"]
        conn.close()

    def _sel_wh(self):
        n = self.wh_var.get()
        return self.wh_map.get(n) if n != "— كل المخازن —" else None

    def _export_excel(self):
        _export_btn(self.tree, "MPS", "خطة الإنتاج (MPS)", self.app)()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        wh_id = self._sel_wh()
        cur.execute("""
            SELECT id, code, name, stock, min_stock, max_stock,
                   COALESCE(reorder_level,0) AS reorder_level,
                   COALESCE(lead_time_days,0) AS lead_time_days
            FROM items
            WHERE company_id=? AND is_deleted=0 AND is_active=1
              AND is_manufactured=1
            ORDER BY code
        """, (self.company_id,))
        products = cur.fetchall()
        total_sug = 0.0; short = 0
        for p in products:
            free, stock_q, reserved = _free_qty(cur, self.company_id, p["id"], wh_id)
            incoming = _incoming_qty(cur, self.company_id, p["id"])
            outgoing = _outgoing_qty(cur, self.company_id, p["id"])
            demand = _forecast_demand(cur, self.company_id, p["id"])
            planned = _planned_mo_qty(cur, self.company_id, p["id"])
            forecast = stock_q + planned + incoming - demand - outgoing
            min_s = _d(p["min_stock"]); max_s = _d(p["max_stock"])
            if forecast < min_s:
                suggested = (max_s - forecast) if max_s > min_s else (min_s - forecast)
                if suggested < 0: suggested = 0
            else:
                suggested = 0
            if suggested > 0:
                total_sug += suggested; short += 1
            self.tree.insert("", "end", iid=p["id"], values=(
                p["code"], p["name"],
                f"{stock_q:,.2f}", f"{reserved:,.2f}", f"{free:,.2f}",
                f"{incoming:,.2f}", f"{outgoing:,.2f}", f"{demand:,.2f}",
                f"{planned:,.2f}", f"{forecast:,.2f}",
                f"{min_s:,.2f}", f"{max_s:,.2f}",
                f"{suggested:,.2f}", f"{_d(p['lead_time_days']):,.0f}",
            ))
        self.lbl_count.config(text=f"المنتجات: {len(products)}")
        self.lbl_short.config(text=f"تحتاج إنتاج: {short}")
        self.lbl_sug.config(text=f"إجمالي مقترح: {total_sug:,.2f}")
        conn.close()

    def _scheduler(self):
        if not messagebox.askyesno(
            "تأكيد",
            "تشغيل Scheduler بناءً على stock_warehouse_orderpoints?",
            parent=self.app):
            return
        conn = get_conn(); cur = conn.cursor()
        wh_id = self._sel_wh() or _default_warehouse(cur, self.company_id)
        if not wh_id:
            messagebox.showerror("خطأ", "لا يوجد مخزن", parent=self.app)
            conn.close(); return
        cur.execute("""
            SELECT op.*, i.code, i.name AS item_name,
                   i.is_manufactured, i.default_supplier_id, i.cost
            FROM stock_warehouse_orderpoints op
            JOIN items i ON op.item_id = i.id
            WHERE op.company_id=? AND op.is_active=1 AND op.is_deleted=0
              AND (op.warehouse_id IS NULL OR op.warehouse_id=?)
              AND i.is_deleted=0 AND i.is_active=1
        """, (self.company_id, wh_id))
        rules = cur.fetchall()
        if not rules:
            messagebox.showwarning("لا Reorder Rules",
                                   "لا توجد Reorder Rules.",
                                   parent=self.app)
            conn.close(); return
        mos = pos = skipped = 0
        try:
            for r in rules:
                item_id = r["item_id"]
                free, _, _ = _free_qty(cur, self.company_id, item_id, wh_id)
                min_q = _d(r["product_min_qty"]); max_q = _d(r["product_max_qty"])
                if free > min_q: continue
                qty_needed = (max_q - free) if max_q > min_q else (min_q - free)
                if qty_needed <= 0: continue
                qm = _d(r["qty_multiple"]) or 1.0
                if qm > 1:
                    qty_needed = ((qty_needed + qm - 1) // qm) * qm
                route = (r["route_type"] or "buy").lower()
                if r["is_manufactured"]: route = "manufacture"
                if route == "manufacture":
                    pending = _planned_mo_qty(cur, self.company_id, item_id)
                    if pending < qty_needed:
                        to_prod = qty_needed - pending
                        code = generate_code_safe("production_orders", "MO-",
                                                   self.company_id, 4)
                        cur.execute("SELECT id FROM bom "
                                    "WHERE product_id=? AND is_deleted=0 LIMIT 1",
                                    (item_id,))
                        b = cur.fetchone()
                        bom_id = b["id"] if b else None
                        today = datetime.now().strftime("%Y-%m-%d")
                        cur.execute("""
                            INSERT INTO production_orders
                            (company_id, order_no, order_date, product_id, bom_id,
                             quantity, status, warehouse_id, planned_start_date,
                             origin, qty_produced)
                            VALUES (?,?,?,?,?,?, 'draft', ?,?,?, 0)
                        """, (self.company_id, code, today, item_id, bom_id,
                              to_prod, wh_id, today,
                              f"Reorder Rule #{r['id']}"))
                        mos += 1
                else:
                    supplier = r["default_supplier_id"]
                    if not supplier:
                        cur.execute("""
                            SELECT partner_id FROM product_supplierinfo
                            WHERE company_id=? AND item_id=? AND is_active=1
                              AND is_deleted=0 ORDER BY price ASC LIMIT 1
                        """, (self.company_id, item_id))
                        ps = cur.fetchone()
                        if ps: supplier = ps["partner_id"]
                    if not supplier:
                        skipped += 1; continue
                    cur.execute("""
                        SELECT COUNT(*) FROM purchase_order_lines pol
                        JOIN purchase_orders po ON pol.order_id=po.id
                        WHERE pol.item_id=? AND po.state IN ('draft','sent')
                          AND po.is_deleted=0
                    """, (item_id,))
                    if cur.fetchone()[0] == 0:
                        code = generate_code_safe("purchase_orders", "PO-",
                                                   self.company_id, 4)
                        today = datetime.now().strftime("%Y-%m-%d")
                        cur.execute("""
                            INSERT INTO purchase_orders
                            (company_id, order_no, order_date, partner_id,
                             state, warehouse_id, origin)
                            VALUES (?,?,?,?, 'draft', ?, ?)
                        """, (self.company_id, code, today, supplier,
                              wh_id, f"Reorder Rule #{r['id']}"))
                        po_id = cur.lastrowid
                        cur.execute("""
                            INSERT INTO purchase_order_lines
                            (order_id, line_no, item_id, quantity, unit_price)
                            VALUES (?,1,?,?,?)
                        """, (po_id, item_id, qty_needed, _d(r["cost"])))
                        pos += 1
            cur.execute("""
                INSERT INTO mrp_scheduler_log
                (company_id, items_scanned, mos_created, pos_created,
                 skipped_no_supplier, notes)
                VALUES (?,?,?,?,?,?)
            """, (self.company_id, len(rules), mos, pos, skipped,
                  "Auto scheduler"))
            conn.commit()
            msg = f"✅ MOs: {mos}  |  POs: {pos}"
            if skipped: msg += f"\n⚠️ تخطي {skipped} (لا مورد)"
            messagebox.showinfo("Scheduler", msg, parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()

    def _gen_mo(self):
        sel = self.tree.selection()
        if not sel: return
        pid = int(sel[0])
        vals = self.tree.item(sel[0], "values")
        prod = vals[1]
        sug = _d(vals[12].replace(",", ""))
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("SELECT id FROM bom WHERE product_id=? AND is_deleted=0 LIMIT 1", (pid,))
            b = cur.fetchone()
            if not b:
                messagebox.showwarning("تنبيه", "لا BOM", parent=self.app); return
            bom_id = b["id"]
            if sug <= 0:
                if not messagebox.askyesno("تنبيه", "الكمية 0. إدخال يدوي؟", parent=self.app):
                    return
                sug = 1.0
            qty = simpledialog.askfloat("توليد MO",
                f"الكمية ({prod}):\n(المقترح: {sug:,.2f})",
                initialvalue=sug, parent=self.app)
            if not qty or qty <= 0: return
            wh_id = self._sel_wh() or _default_warehouse(cur, self.company_id)
            code = generate_code_safe("production_orders", "MO-", self.company_id, 4)
            today = datetime.now().strftime("%Y-%m-%d")
            cur.execute("""
                INSERT INTO production_orders
                (company_id, order_no, order_date, product_id, bom_id,
                 quantity, status, warehouse_id, planned_start_date,
                 origin, qty_produced)
                VALUES (?,?,?,?,?,?, 'draft', ?,?, 'MPS Manual', 0)
            """, (self.company_id, code, today, pid, bom_id, qty, wh_id, today))
            conn.commit()
            messagebox.showinfo("تم", f"✅ MO {code} — {qty:,.2f}", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()

    def _add_manual(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM items WHERE company_id=? "
                    "AND is_manufactured=1 AND is_deleted=0", (self.company_id,))
        prods = cur.fetchall(); conn.close()
        if not prods:
            return messagebox.showinfo("تنبيه", "لا منتجات", parent=self.app)
        top = tk.Toplevel(self.app); top.title("إضافة خطة")
        top.geometry("440x320"); top.transient(self.app); top.grab_set()
        c = get_colors(); top.configure(bg=c["bg"])
        tk.Label(top, text="المنتج:", bg=c["bg"]).pack(pady=5)
        pm = {p["name"]: p["id"] for p in prods}
        pv = tk.StringVar()
        ttk.Combobox(top, textvariable=pv, values=list(pm.keys()),
                     state="readonly", width=35).pack(pady=5)
        tk.Label(top, text="الكمية:", bg=c["bg"]).pack(pady=5)
        qv = tk.StringVar(value="10")
        tk.Entry(top, textvariable=qv, width=15).pack(pady=5)
        tk.Label(top, text="تاريخ البدء (YYYY-MM-DD):", bg=c["bg"]).pack(pady=5)
        dv = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(top, textvariable=dv, width=15).pack(pady=5)
        def _save():
            name = pv.get()
            if not name: return messagebox.showwarning("تنبيه", "اختر المنتج", parent=top)
            try: qty = float(qv.get())
            except: return messagebox.showwarning("تنبيه", "كمية غير صحيحة", parent=top)
            pid = pm[name]
            conn = get_conn(); cur = conn.cursor()
            try:
                cur.execute("SELECT id FROM bom WHERE product_id=? AND is_deleted=0 LIMIT 1", (pid,))
                b = cur.fetchone()
                if not b:
                    messagebox.showwarning("تنبيه", "لا BOM", parent=top); return
                bom_id = b["id"]
                wh_id = _default_warehouse(cur, self.company_id)
                code = generate_code_safe("production_orders", "MO-", self.company_id, 4)
                today = datetime.now().strftime("%Y-%m-%d")
                cur.execute("""
                    INSERT INTO production_orders
                    (company_id, order_no, order_date, product_id, bom_id,
                     quantity, status, warehouse_id, planned_start_date,
                     origin, qty_produced)
                    VALUES (?,?,?,?,?,?, 'draft', ?,?, 'Manual Plan', 0)
                """, (self.company_id, code, today, pid, bom_id, qty, wh_id, dv.get()))
                conn.commit()
                messagebox.showinfo("تم", "✅ تمت الإضافة", parent=top)
                top.destroy(); self._refresh()
            except Exception as e:
                conn.rollback(); messagebox.showerror("خطأ", str(e), parent=top)
            finally: conn.close()
        make_button(top, "💾 حفظ", _save, "success", 15).pack(pady=15)


# ============================================================
# REQUIREMENTS TAB
# ============================================================
class RequirementsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent; self.tree = None

    def build(self):
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 حساب الاحتياجات", self._refresh, "primary", 18).pack(side="right", padx=5)
        make_button(tb, "➕ تحويل العجز لأوامر", self._create_from_shortage, "success", 22).pack(side="right", padx=5)
        make_button(tb, "📥 Excel", self._export_excel, "info", 10).pack(side="right", padx=5)
        tk.Label(tb, text="💡 Multi-level BOM + scrap + yield",
                 bg=c["bg"], fg=c["text_muted"],
                 font=("Arial", 9, "italic")).pack(side="right", padx=20)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("كود", "اسم الخامة", "المطلوب", "المتاح", "الوارد", "العجز", "الاقتراح")
        self.tree = make_tree(tf, cols, [100, 240, 110, 110, 110, 110, 130], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        self._refresh()

    def _explode(self, cur, product_id, qty, acc, visited, level=1):
        if level > 10 or product_id in visited: return
        visited.add(product_id)
        cur.execute("SELECT id, COALESCE(yield_percent,100) AS yp "
                    "FROM bom WHERE product_id=? AND is_deleted=0 LIMIT 1",
                    (product_id,))
        bom = cur.fetchone()
        if not bom: return
        yp = _d(bom["yp"]) / 100.0 or 1.0
        cur.execute("SELECT component_id, quantity, COALESCE(scrap_percent,0) AS sp "
                    "FROM bom_components WHERE bom_id=?", (bom["id"],))
        for comp in cur.fetchall():
            cid = comp["component_id"]
            cq = (_d(comp["quantity"]) * qty / yp) * (1 + _d(comp["sp"]) / 100.0)
            acc[cid] = acc.get(cid, 0.0) + cq
            cur.execute("SELECT id FROM bom WHERE product_id=? AND is_deleted=0 LIMIT 1", (cid,))
            if cur.fetchone():
                self._explode(cur, cid, cq, acc, visited, level + 1)

    def _export_excel(self):
        _export_btn(self.tree, "Requirements", "احتياجات الخامات", self.app)()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, product_id, quantity FROM production_orders "
                    "WHERE company_id=? AND status IN ('draft','confirmed','in_progress') "
                    "AND is_deleted=0", (self.company_id,))
        orders = cur.fetchall()
        reqs = {}
        for o in orders:
            self._explode(cur, o["product_id"], _d(o["quantity"]), reqs, set())
        for cid, rq in reqs.items():
            cur.execute("SELECT code, name FROM items WHERE id=?", (cid,))
            item = cur.fetchone()
            if not item: continue
            free, _, _ = _free_qty(cur, self.company_id, cid)
            incoming = _incoming_qty(cur, self.company_id, cid)
            net = free + incoming
            shortage = max(0, rq - net)
            sug = "شراء" if shortage > 0 else "—"
            self.tree.insert("", "end", iid=str(cid), values=(
                item["code"], item["name"],
                f"{rq:,.2f}", f"{free:,.2f}", f"{incoming:,.2f}",
                f"{shortage:,.2f}", sug))
        conn.close()

    def _create_from_shortage(self):
        """يحوّل كل صفوف العجز (>0) إلى POs أو MOs حسب is_manufactured."""
        shortages = []
        for iid in self.tree.get_children():
            vals = self.tree.item(iid, "values")
            shortage = _d(vals[5].replace(",", ""))
            if shortage > 0.01:
                shortages.append((int(iid), vals[0], vals[1], shortage))
        if not shortages:
            return messagebox.showinfo("تنبيه", "لا يوجد عجز لتحويله.", parent=self.app)
        if not messagebox.askyesno(
            "تأكيد",
            f"سيتم إنشاء أوامر لـ {len(shortages)} صنف بعجز.\n"
            "MOs للمصنعة، POs للمشتراة. هل تريد المتابعة؟",
            parent=self.app):
            return
        conn = get_conn(); cur = conn.cursor()
        mos = pos = 0; skipped = 0
        try:
            wh_id = _default_warehouse(cur, self.company_id)
            for item_id, code, name, qty in shortages:
                cur.execute("SELECT is_manufactured, default_supplier_id, cost "
                            "FROM items WHERE id=?", (item_id,))
                it = cur.fetchone()
                if not it: continue
                if it["is_manufactured"]:
                    cur.execute("SELECT id FROM bom WHERE product_id=? "
                                "AND is_deleted=0 LIMIT 1", (item_id,))
                    b = cur.fetchone()
                    if not b: skipped += 1; continue
                    mo_code = generate_code_safe("production_orders", "MO-",
                                                  self.company_id, 4)
                    today = datetime.now().strftime("%Y-%m-%d")
                    cur.execute("""
                        INSERT INTO production_orders
                        (company_id, order_no, order_date, product_id, bom_id,
                         quantity, status, warehouse_id, planned_start_date,
                         origin, qty_produced)
                        VALUES (?,?,?,?,?,?, 'draft', ?,?,?, 0)
                    """, (self.company_id, mo_code, today, item_id, b["id"],
                          qty, wh_id, today, "From Requirements Shortage"))
                    mos += 1
                else:
                    if not it["default_supplier_id"]:
                        cur.execute("SELECT partner_id FROM product_supplierinfo "
                                    "WHERE company_id=? AND item_id=? AND is_active=1 "
                                    "AND is_deleted=0 ORDER BY price ASC LIMIT 1",
                                    (self.company_id, item_id))
                        ps = cur.fetchone()
                        if not ps: skipped += 1; continue
                        sup = ps["partner_id"]
                    else:
                        sup = it["default_supplier_id"]
                    po_code = generate_code_safe("purchase_orders", "PO-",
                                                  self.company_id, 4)
                    today = datetime.now().strftime("%Y-%m-%d")
                    cur.execute("""
                        INSERT INTO purchase_orders
                        (company_id, order_no, order_date, partner_id,
                         state, warehouse_id, origin)
                        VALUES (?,?,?,?, 'draft', ?, 'From Requirements Shortage')
                    """, (self.company_id, po_code, today, sup, wh_id))
                    po_id = cur.lastrowid
                    cur.execute("""
                        INSERT INTO purchase_order_lines
                        (order_id, line_no, item_id, quantity, unit_price)
                        VALUES (?,1,?,?,?)
                    """, (po_id, item_id, qty, _d(it["cost"])))
                    pos += 1
            conn.commit()
            msg = f"✅ MOs: {mos}  |  POs: {pos}"
            if skipped: msg += f"\n⚠️ تخطي {skipped} (بدون BOM/مورد)"
            messagebox.showinfo("تم", msg, parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()


# ============================================================
# COST PLANNING TAB
# ============================================================
class CostPlanningTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent; self.tree = None

    def build(self):
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        make_button(tb, "🔄 حساب التكاليف", self._refresh, "primary", 18).pack(side="right", padx=5)
        make_button(tb, "📥 Excel", self._export_excel, "info", 10).pack(side="right", padx=5)

        s = tk.Frame(self.parent, bg=c["bg"]); s.pack(fill="x", padx=10, pady=(0,5))
        self.lbl_total = tk.Label(s, text="إجمالي: 0.00", bg=c["bg"],
                                  fg=c["primary"], font=("Arial", 12, "bold"))
        self.lbl_total.pack(side="right", padx=20)
        self.lbl_unit = tk.Label(s, text="للوحدة: 0.00", bg=c["bg"],
                                 fg=c["success"], font=("Arial", 12, "bold"))
        self.lbl_unit.pack(side="right", padx=20)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("كود", "اسم الخامة", "المطلوب", "متوسط التكلفة", "إجمالي")
        self.tree = make_tree(tf, cols, [100, 240, 110, 120, 120], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        self._refresh()

    def _export_excel(self):
        _export_btn(self.tree, "CostPlanning", "تكلفة الخامات", self.app)()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, product_id, quantity FROM production_orders "
                    "WHERE company_id=? AND status IN ('draft','confirmed','in_progress') "
                    "AND is_deleted=0", (self.company_id,))
        orders = cur.fetchall()
        reqs = {}
        rt = RequirementsTab(self.app, self.company_id, self.parent)
        for o in orders:
            rt._explode(cur, o["product_id"], _d(o["quantity"]), reqs, set())
        grand = 0.0
        for cid, rq in reqs.items():
            cur.execute("SELECT code, name FROM items WHERE id=?", (cid,))
            item = cur.fetchone()
            if not item: continue
            avg = _valuation_cost(cur, self.company_id, cid)
            total = rq * avg
            grand += total
            self.tree.insert("", "end", values=(
                item["code"], item["name"], f"{rq:,.2f}",
                f"{avg:,.2f}", f"{total:,.2f}"))
        total_prod = sum(_d(o["quantity"]) for o in orders)
        unit = grand / total_prod if total_prod > 0 else 0.0
        self.lbl_total.config(text=f"إجمالي: {grand:,.2f}")
        self.lbl_unit.config(text=f"للوحدة: {unit:,.2f}")
        conn.close()


# ============================================================
# ACTUAL PRODUCTION TAB
# ============================================================
class ActualProductionTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent; self.tree = None

    def build(self):
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        tk.Label(tb, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.fd = tk.StringVar(value=datetime.now().replace(day=1).strftime("%Y-%m-%d"))
        tk.Entry(tb, textvariable=self.fd, width=12).pack(side="right", padx=5)
        tk.Label(tb, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.td = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(tb, textvariable=self.td, width=12).pack(side="right", padx=5)
        make_button(tb, "🔄 عرض", self._refresh, "primary", 12).pack(side="right", padx=5)
        make_button(tb, "📥 Excel", self._export_excel, "info", 10).pack(side="right", padx=5)
        tk.Label(tb, text="💡 نقرة مزدوجة = تفاصيل التتبع",
                 bg=c["bg"], fg=c["text_muted"],
                 font=("Arial", 9, "italic")).pack(side="right", padx=20)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("كود", "المنتج", "المخطط", "المنتج فعلاً", "نسبة الإنجاز",
                "تكلفة المواد", "تكلفة الوحدة")
        self.tree = make_tree(tf, cols, [100, 220, 100, 110, 100, 110, 110], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._trace())
        self._refresh()

    def _export_excel(self):
        _export_btn(self.tree, "ActualProduction", "الإنتاج الفعلي", self.app)()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("""
                SELECT i.id AS item_id, i.code, i.name,
                       SUM(po.quantity) AS planned,
                       SUM(COALESCE(po.qty_produced,0)) AS produced,
                       SUM(COALESCE(po.material_cost,0)) AS mat_cost
                FROM production_orders po
                JOIN items i ON po.product_id = i.id
                WHERE po.company_id=? AND po.is_deleted=0
                  AND po.order_date BETWEEN ? AND ?
                  AND po.status IN ('in_progress','done')
                GROUP BY po.product_id
            """, (self.company_id, self.fd.get(), self.td.get()))
            for r in cur.fetchall():
                planned = _d(r["planned"]); produced = _d(r["produced"])
                mat_cost = _d(r["mat_cost"])
                pct = (produced / planned * 100.0) if planned > 0 else 0.0
                unit_str = f"{mat_cost / produced:,.2f}" if produced > 0.01 else "—"
                self.tree.insert("", "end", iid=r["item_id"], values=(
                    r["code"], r["name"], f"{planned:,.2f}", f"{produced:,.2f}",
                    f"{pct:,.1f}%", f"{mat_cost:,.2f}", unit_str))
        except Exception as e:
            print(f"[ActualProduction] {e}")
        conn.close()

    def _trace(self):
        """Traceability: يفتح نافذة تفاصيل MOs + Stock Moves + JEs."""
        sel = self.tree.selection()
        if not sel: return
        item_id = int(sel[0])
        vals = self.tree.item(sel[0], "values")
        code, name = vals[0], vals[1]

        top = tk.Toplevel(self.app); top.title(f"تتبع: {code} — {name}")
        top.geometry("900x600"); top.transient(self.app)

        nb = ttk.Notebook(top); nb.pack(fill="both", expand=True, padx=10, pady=10)

        # --- MOs ---
        f1 = tk.Frame(nb); nb.add(f1, text="📋 أوامر الإنتاج")
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT id, order_no, order_date, quantity, qty_produced, status,
                   planned_start_date, planned_end_date, origin, total_cost
            FROM production_orders
            WHERE company_id=? AND product_id=? AND is_deleted=0
            ORDER BY order_date DESC
        """, (self.company_id, item_id))
        mos = cur.fetchall()

        cols = ("MO#", "التاريخ", "المخطط", "المنتج", "الحالة",
                "بدء مخطط", "نهاية مخطط", "المصدر", "التكلفة")
        t1 = make_tree(f1, cols, [110, 100, 80, 80, 90, 100, 100, 130, 100], 15)
        t1.pack(fill="both", expand=True, side="right")
        for m in mos:
            t1.insert("", "end", values=(
                m["order_no"], m["order_date"],
                f"{_d(m['quantity']):,.2f}", f"{_d(m['qty_produced']):,.2f}",
                m["status"], m["planned_start_date"] or "",
                m["planned_end_date"] or "", m["origin"] or "",
                f"{_d(m['total_cost']):,.2f}"))

        # --- Stock Moves ---
        f2 = tk.Frame(nb); nb.add(f2, text="📦 حركات المخزون")
        cur.execute("""
            SELECT sm.id, sm.move_date, sm.move_type, sm.reference_type,
                   sm.reference_no, sm.quantity, sm.unit_cost, sm.total_cost,
                   w.name AS wh_name
            FROM stock_moves sm
            LEFT JOIN warehouses w ON sm.warehouse_id = w.id
            WHERE sm.company_id=? AND sm.item_id=? AND sm.is_deleted=0
            ORDER BY sm.move_date DESC LIMIT 500
        """, (self.company_id, item_id))
        moves = cur.fetchall()
        cols2 = ("التاريخ", "النوع", "المرجع", "رقم المرجع",
                 "الكمية", "سعر الوحدة", "الإجمالي", "المخزن")
        t2 = make_tree(f2, cols2, [100, 80, 100, 120, 90, 90, 100, 130], 15)
        t2.pack(fill="both", expand=True, side="right")
        for m in moves:
            t2.insert("", "end", values=(
                m["move_date"], m["move_type"], m["reference_type"] or "",
                m["reference_no"] or "",
                f"{_d(m['quantity']):,.2f}", f"{_d(m['unit_cost']):,.2f}",
                f"{_d(m['total_cost']):,.2f}", m["wh_name"] or ""))

        # --- Journal Entries ---
        f3 = tk.Frame(nb); nb.add(f3, text="📒 القيود المحاسبية")
        cur.execute("""
            SELECT je.id, je.entry_no, je.entry_date, je.description,
                   je.total_debit, je.status, je.source_type
            FROM journal_entries je
            WHERE je.company_id=? AND je.is_deleted=0
              AND (
                (je.source_type='production_issue' AND je.source_id IN
                  (SELECT id FROM production_component_issues
                   WHERE order_id IN (SELECT id FROM production_orders WHERE product_id=?)))
                OR
                (je.source_type IN ('production','production_finish') AND je.source_id IN
                  (SELECT id FROM production_finish_receipts WHERE product_id=?))
              )
            ORDER BY je.entry_date DESC LIMIT 200
        """, (self.company_id, item_id, item_id))
        jes = cur.fetchall()
        cols3 = ("رقم القيد", "التاريخ", "الوصف", "المدين", "الحالة", "المصدر")
        t3 = make_tree(f3, cols3, [110, 100, 260, 100, 90, 120], 15)
        t3.pack(fill="both", expand=True, side="right")
        for j in jes:
            t3.insert("", "end", values=(
                j["entry_no"], j["entry_date"], j["description"] or "",
                f"{_d(j['total_debit']):,.2f}", j["status"], j["source_type"]))

        conn.close()
        make_button(top, "إغلاق", top.destroy, "primary", 10).pack(pady=10)


# ============================================================
# MRP ANALYSIS TAB (NEW — B1)
# ============================================================
class MRPAnalysisTab:
    """
    Odoo: mrp.report_mrp — يجمع Planned vs Actual vs Cost Variance
    + WIP Cost + On-Time Delivery % + Cycle Time
    """
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent; self.tree = None

    def build(self):
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=8)
        tk.Label(tb, text="من:", bg=c["bg"]).pack(side="right", padx=5)
        self.fd = tk.StringVar(value=datetime.now().replace(day=1).strftime("%Y-%m-%d"))
        tk.Entry(tb, textvariable=self.fd, width=12).pack(side="right", padx=5)
        tk.Label(tb, text="إلى:", bg=c["bg"]).pack(side="right", padx=5)
        self.td = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(tb, textvariable=self.td, width=12).pack(side="right", padx=5)
        make_button(tb, "🔄 تحديث", self._refresh, "primary", 12).pack(side="right", padx=5)
        make_button(tb, "📥 Excel", self._export_excel, "info", 10).pack(side="right", padx=5)

        # KPI summary
        s = tk.Frame(self.parent, bg=c["bg"]); s.pack(fill="x", padx=10, pady=(0,5))
        self.lbl_mos = tk.Label(s, text="MOs: 0", bg=c["bg"],
                                fg=c["primary"], font=("Arial", 11, "bold"))
        self.lbl_mos.pack(side="right", padx=15)
        self.lbl_done = tk.Label(s, text="مكتمل: 0", bg=c["bg"],
                                 fg=c["success"], font=("Arial", 11, "bold"))
        self.lbl_done.pack(side="right", padx=15)
        self.lbl_wip = tk.Label(s, text="WIP Cost: 0.00", bg=c["bg"],
                                fg=c["warning"], font=("Arial", 11, "bold"))
        self.lbl_wip.pack(side="right", padx=15)
        self.lbl_var = tk.Label(s, text="انحراف: 0.00", bg=c["bg"],
                                fg=c["danger"], font=("Arial", 11, "bold"))
        self.lbl_var.pack(side="right", padx=15)
        self.lbl_ontime = tk.Label(s, text="في الموعد: 0%", bg=c["bg"],
                                   fg=c["primary"], font=("Arial", 11, "bold"))
        self.lbl_ontime.pack(side="right", padx=15)

        tf = tk.Frame(self.parent, bg=c["bg"]); tf.pack(fill="both", expand=True, padx=10, pady=10)
        cols = ("كود المنتج", "المنتج", "عدد MOs", "المخطط",
                "المنتج", "نسبة الإنجاز", "WIP Cost",
                "التكلفة الفعلية", "متوسط الأيام", "التسليم في الموعد")
        self.tree = make_tree(tf, cols, [100, 180, 70, 90, 90, 90, 100, 110, 90, 110], 18)
        self.tree.pack(fill="both", expand=True, side="right")
        self._refresh()

    def _export_excel(self):
        _export_btn(self.tree, "MRPAnalysis", "تحليل MRP الشامل", self.app)()

    def _refresh(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("""
                SELECT i.id AS item_id, i.code, i.name,
                       COUNT(po.id) AS mo_count,
                       SUM(po.quantity) AS planned,
                       SUM(COALESCE(po.qty_produced,0)) AS produced,
                       SUM(COALESCE(po.material_cost,0)) AS mat_cost,
                       AVG(CASE WHEN po.actual_end_date IS NOT NULL
                                AND po.actual_start_date IS NOT NULL
                           THEN julianday(po.actual_end_date) - julianday(po.actual_start_date)
                           END) AS avg_days,
                       SUM(CASE WHEN po.status IN ('done','completed')
                                AND po.actual_end_date IS NOT NULL
                                AND po.planned_end_date IS NOT NULL
                                AND po.actual_end_date <= po.planned_end_date
                           THEN 1 ELSE 0 END) AS ontime_count,
                       SUM(CASE WHEN po.status IN ('done','completed') THEN 1 ELSE 0 END) AS done_count
                FROM production_orders po
                JOIN items i ON po.product_id = i.id
                WHERE po.company_id=? AND po.is_deleted=0
                  AND po.order_date BETWEEN ? AND ?
                GROUP BY po.product_id
            """, (self.company_id, self.fd.get(), self.td.get()))
            rows = cur.fetchall()

            tot_mos = tot_done = 0
            tot_wip = 0.0
            tot_var = 0.0
            tot_ontime = 0

            for r in rows:
                mos = int(r["mo_count"] or 0)
                planned = _d(r["planned"])
                produced = _d(r["produced"])
                mat_cost = _d(r["mat_cost"])
                pct = (produced / planned * 100) if planned > 0 else 0
                # WIP = planned cost - produced cost (تقريبي)
                cur.execute("SELECT cost FROM items WHERE id=?", (r["item_id"],))
                ic = cur.fetchone()
                unit_cost = _d(ic["cost"]) if ic else 0
                expected_cost = planned * unit_cost
                wip = max(0, expected_cost - mat_cost)
                variance = mat_cost - expected_cost
                avg_days = _d(r["avg_days"])
                done_cnt = int(r["done_count"] or 0)
                ontime_cnt = int(r["ontime_count"] or 0)
                ontime_pct = (ontime_cnt / done_cnt * 100) if done_cnt > 0 else 0
                self.tree.insert("", "end", values=(
                    r["code"], r["name"], mos,
                    f"{planned:,.2f}", f"{produced:,.2f}", f"{pct:,.1f}%",
                    f"{wip:,.2f}", f"{mat_cost:,.2f}",
                    (f"{avg_days:,.1f}" if avg_days > 0 else "—"),
                    f"{ontime_pct:,.1f}%"))
                tot_mos += mos
                tot_done += done_cnt
                tot_wip += wip
                tot_var += variance
                tot_ontime += ontime_cnt

            total_ontime_pct = (tot_ontime / tot_done * 100) if tot_done > 0 else 0
            self.lbl_mos.config(text=f"MOs: {tot_mos}")
            self.lbl_done.config(text=f"مكتمل: {tot_done}/{tot_mos}")
            self.lbl_wip.config(text=f"WIP Cost: {tot_wip:,.2f}")
            if tot_var < -0.01:
                self.lbl_var.config(text=f"وفر: {abs(tot_var):,.2f}",
                                    fg=c["success"])
            elif tot_var > 0.01:
                self.lbl_var.config(text=f"زيادة: {tot_var:,.2f}",
                                    fg=c["danger"])
            else:
                self.lbl_var.config(text="انحراف: 0.00",
                                    fg=c["primary"])
            self.lbl_ontime.config(text=f"في الموعد: {total_ontime_pct:,.1f}%")
        except Exception as e:
            print(f"[MRPAnalysis] {e}")
        conn.close()
