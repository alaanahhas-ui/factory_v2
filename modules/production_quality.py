# -*- coding: utf-8 -*-
"""
Factory v3 — Production Quality Module v2 (Odoo 17-style with QCP)
====================================================================
Provides:
  - QualityCheckDialog           : create/edit a quality check
  - QualityChecksListDialog      : list + manage checks for an order
  - QualityControlPointDialog    : create/edit a QCP
  - QualityControlPointsTab      : manage QCPs
  - QualityChecksBrowserTab      : browse all checks (used in QC tab)
  - generate_checks_for_order()  : auto-create checks from QCPs on order confirm
  - Helper functions:
        get_qc_status_for_order, get_qc_summary, recompute_order_quality_status

Schema:
  quality_control_points: id, company_id, name, bom_id, product_id,
      operation_id, workcenter_id, check_type, trigger_stage,
      control_frequency, instructions, is_active, is_deleted,
      created_at, updated_at
  production_quality_checks: id, company_id, order_id, check_date,
      check_type, result, checked_by, notes, is_deleted, created_at,
      quantity, qty_passed, qty_failed, receipt_id, inspector_name,
      status, qcp_id

Author: Factory v3 Team
Version: 2.0
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, setup_dynamic_window


# ══════════════════════════════════════════════════════════════════
# CONSTANTS
# ══════════════════════════════════════════════════════════════════
CHECK_TYPE_OPTIONS = [
    "فحص بصري (Visual)",
    "فحص وظيفي (Functional)",
    "قياس (Measurement)",
    "أبعاد (Dimensional)",
    "كهربائي (Electrical)",
    "سلامة (Safety)",
    "تغليف (Packaging)",
    "نهائي (Final)",
]

RESULT_OPTIONS = {
    "pass":    "ناجح",
    "fail":    "فاشل",
    "partial": "جزئي",
}

QUALITY_STATUS_LABELS = {
    "pending": "قيد المراجعة",
    "passed":  "مقبول",
    "failed":  "مرفوض",
    "waived":  "مُعفى",
}

TRIGGER_STAGE_OPTIONS = {
    "order_confirm":  "عند تأكيد أمر الإنتاج",
    "order_start":    "عند بدء التنفيذ",
    "order_complete": "عند الإنهاء",
    "receipt_post":   "عند ترحيل إيصال الاستلام",
}

FREQUENCY_OPTIONS = {
    "all":      "كل أمر",
    "random":   "عشوائي",
    "periodic": "دوري",
}


# ══════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════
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


def get_qc_status_for_order(order_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT result, COUNT(*) AS n
            FROM production_quality_checks
            WHERE order_id=? AND company_id=? AND COALESCE(is_deleted,0)=0
            GROUP BY result
        """, (order_id, company_id))
        rows = cur.fetchall(); conn.close()
        if not rows:
            return "none"
        results = {r["result"]: r["n"] for r in rows}
        if "fail" in results: return "failed"
        if "partial" in results: return "pending"
        if "pass" in results: return "passed"
        return "pending"
    except Exception:
        try: conn.close()
        except Exception: pass
        return "none"


def get_qc_summary(order_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT result, COUNT(*) AS n,
                   COALESCE(SUM(qty_passed),0) AS qp,
                   COALESCE(SUM(qty_failed),0) AS qf
            FROM production_quality_checks
            WHERE order_id=? AND company_id=? AND COALESCE(is_deleted,0)=0
            GROUP BY result
        """, (order_id, company_id))
        rows = cur.fetchall(); conn.close()
        s = {"total": 0, "pass": 0, "fail": 0, "partial": 0,
             "qty_passed": 0.0, "qty_failed": 0.0}
        for r in rows:
            s["total"] += r["n"]
            s[r["result"]] = r["n"]
            s["qty_passed"] += float(r["qp"] or 0)
            s["qty_failed"] += float(r["qf"] or 0)
        return s
    except Exception:
        try: conn.close()
        except Exception: pass
        return {"total": 0, "pass": 0, "fail": 0, "partial": 0,
                "qty_passed": 0.0, "qty_failed": 0.0}


def recompute_order_quality_status(order_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("PRAGMA table_info(production_orders)")
        cols = {r["name"] for r in cur.fetchall()}
        if "quality_status" not in cols:
            conn.close(); return
        status = get_qc_status_for_order(order_id, company_id)
        new_status = "pending"
        if status == "failed":
            new_status = "failed"
        elif status == "passed":
            new_status = "passed"
        cur.execute("""
            UPDATE production_orders SET quality_status=?
            WHERE id=? AND COALESCE(quality_status,'pending') != ?
        """, (new_status, order_id, new_status))
        conn.commit(); conn.close()
    except Exception:
        try: conn.rollback(); conn.close()
        except Exception: pass


def generate_checks_for_order(order_id, company_id=1, stage="order_confirm"):
    """
    Auto-creates pending checks for all active QCPs matching the order.
    Called from production.py at _confirm (order confirmed).
    Returns count of created checks.
    """
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("""
            SELECT po.id, po.bom_id, po.product_id, po.order_no
            FROM production_orders po
            WHERE po.id=? AND po.company_id=?
        """, (order_id, company_id))
        po = cur.fetchone()
        if not po:
            conn.close(); return 0
        bom_id = po["bom_id"]
        product_id = po["product_id"]

        # Find matching QCPs:
        #   (bom_id matches) OR (bom_id is null AND product_id matches) OR
        #   (bom_id is null AND product_id is null)
        cur.execute("""
            SELECT qcp.id, qcp.name, qcp.check_type
            FROM quality_control_points qcp
            WHERE qcp.company_id=?
              AND qcp.is_active=1 AND COALESCE(qcp.is_deleted,0)=0
              AND qcp.trigger_stage=?
              AND (
                (qcp.bom_id IS NOT NULL AND qcp.bom_id=?)
                OR (qcp.bom_id IS NULL AND qcp.product_id IS NOT NULL AND qcp.product_id=?)
                OR (qcp.bom_id IS NULL AND qcp.product_id IS NULL)
              )
        """, (company_id, stage, bom_id, product_id))
        qcps = cur.fetchall()
        if not qcps:
            conn.close(); return 0

        created = 0
        today = datetime.now().strftime("%Y-%m-%d")
        for q in qcps:
            # Idempotent: skip if already created for this order+qcp
            cur.execute("""
                SELECT id FROM production_quality_checks
                WHERE order_id=? AND qcp_id=? AND COALESCE(is_deleted,0)=0
            """, (order_id, q["id"]))
            if cur.fetchone():
                continue
            cur.execute("""
                INSERT INTO production_quality_checks
                    (company_id, order_id, check_date, check_type, result,
                     checked_by, notes, is_deleted, quantity,
                     qty_passed, qty_failed, qcp_id, status)
                VALUES (?,?,?,?,?,?,?,0,?,?,?,?,?)
            """, (company_id, order_id, today, q["check_type"], "",
                  None, f"تلقائي من QCP: {q['name']}", 0, 0, 0,
                  q["id"], "pending"))
            created += 1
        conn.commit(); conn.close()
        return created
    except Exception:
        try: conn.rollback(); conn.close()
        except Exception: pass
        return 0


# ══════════════════════════════════════════════════════════════════
# QualityCheckDialog
# ══════════════════════════════════════════════════════════════════
class QualityCheckDialog(tk.Toplevel):
    def __init__(self, parent, company_id, order_id=None, on_save=None,
                 check_id=None, receipt_id=None):
        super().__init__(parent)
        self.company_id = company_id
        self.order_id = order_id
        self.check_id = check_id
        self.receipt_id = receipt_id
        self.on_save = on_save

        c = get_colors()
        setup_dynamic_window(
            self,
            "تعديل فحص جودة" if check_id else "فحص جودة جديد",
            720, 640,
        )
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        self._build(c)
        if check_id:
            self._load(check_id)
        elif order_id:
            self._prefill_from_order(order_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="أمر الإنتاج *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.order_display_var = tk.StringVar()
        tk.Entry(f, textvariable=self.order_display_var, width=45, state="readonly").grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تاريخ الفحص *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="نوع الفحص *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.check_type_var = tk.StringVar(value=CHECK_TYPE_OPTIONS[0])
        ttk.Combobox(f, textvariable=self.check_type_var, values=CHECK_TYPE_OPTIONS,
                     state="readonly", width=35).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="النتيجة *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.result_var = tk.StringVar(value="pass")
        rf = tk.Frame(f, bg=c["bg"])
        rf.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        for key, label in RESULT_OPTIONS.items():
            tk.Radiobutton(rf, text=label, variable=self.result_var, value=key,
                           bg=c["bg"], command=self._on_result_change).pack(side="right", padx=8)
        r += 1

        tk.Label(f, text="الكمية المفحوصة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value="1")
        e = tk.Entry(f, textvariable=self.qty_var, width=20)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        e.bind("<FocusOut>", lambda ev: self._recalc_failed())
        r += 1

        tk.Label(f, text="الكمية الناجحة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_passed_var = tk.StringVar(value="1")
        e = tk.Entry(f, textvariable=self.qty_passed_var, width=20)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        e.bind("<FocusOut>", lambda ev: self._recalc_failed())
        r += 1

        tk.Label(f, text="الكمية الفاشلة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_failed_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.qty_failed_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الفاحص (موظف):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.checked_by_var = tk.StringVar()
        self._emp_map = self._load_employees()
        ttk.Combobox(f, textvariable=self.checked_by_var,
                     values=[""] + list(self._emp_map.keys()),
                     state="readonly", width=35).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="اسم الفاحص (نص):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.inspector_name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.inspector_name_var, width=45).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.status_var = tk.StringVar(value="completed")
        ttk.Combobox(f, textvariable=self.status_var,
                     values=["pending", "completed", "cancelled"],
                     state="readonly", width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=55, height=3)
        self.notes_text.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

    def _load_employees(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, name FROM employees WHERE company_id=? AND COALESCE(is_deleted,0)=0 ORDER BY name", (self.company_id,))
            rows = {r["name"]: r["id"] for r in cur.fetchall()}
            conn.close(); return rows
        except Exception:
            return {}

    def _prefill_from_order(self, order_id):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT po.order_no, i.name AS product_name
                FROM production_orders po LEFT JOIN items i ON po.product_id=i.id
                WHERE po.id=?
            """, (order_id,))
            r = cur.fetchone(); conn.close()
            if r:
                self.order_display_var.set(f'{r["order_no"] or ""} - {r["product_name"] or ""}')
        except Exception: pass

    def _load(self, check_id):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT qc.*, po.order_no, i.name AS product_name
                FROM production_quality_checks qc
                LEFT JOIN production_orders po ON qc.order_id=po.id
                LEFT JOIN items i ON po.product_id=i.id
                WHERE qc.id=?
            """, (check_id,))
            r = cur.fetchone(); conn.close()
            if not r: return
            self.order_id = r["order_id"]
            self.order_display_var.set(f'{r["order_no"] or ""} - {r["product_name"] or ""}')
            self.date_var.set(r["check_date"] or "")
            self.check_type_var.set(r["check_type"] or CHECK_TYPE_OPTIONS[0])
            self.result_var.set(r["result"] or "pass")
            self.qty_var.set(str(r["quantity"] or 1))
            self.qty_passed_var.set(str(r["qty_passed"] or 0))
            self.qty_failed_var.set(str(r["qty_failed"] or 0))
            if r["checked_by"]:
                for name, eid in self._emp_map.items():
                    if eid == r["checked_by"]:
                        self.checked_by_var.set(name); break
            if r["inspector_name"]: self.inspector_name_var.set(r["inspector_name"])
            if r["status"]: self.status_var.set(r["status"])
            if r["notes"]: self.notes_text.insert("1.0", r["notes"])
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر تحميل الفحص: {e}", parent=self)

    def _on_result_change(self):
        if self.result_var.get() == "fail":
            self.qty_passed_var.set("0")
        self._recalc_failed()

    def _recalc_failed(self):
        q = _safe_float(self.qty_var.get(), 1.0)
        p = _safe_float(self.qty_passed_var.get(), 0.0)
        self.qty_failed_var.set("{:.2f}".format(max(q - p, 0.0)))

    def _save(self):
        if not self.order_id:
            messagebox.showwarning("تنبيه", "أمر الإنتاج مطلوب", parent=self); return
        cd = self.date_var.get().strip()
        if not cd:
            messagebox.showwarning("تنبيه", "تاريخ الفحص مطلوب", parent=self); return
        ct = self.check_type_var.get().strip()
        rs = self.result_var.get().strip()
        q = _safe_float(self.qty_var.get(), 1.0)
        qp = _safe_float(self.qty_passed_var.get(), 0.0)
        qf = max(q - qp, 0.0)
        cb = self._emp_map.get(self.checked_by_var.get())
        ins = self.inspector_name_var.get().strip() or None
        st = self.status_var.get().strip() or "completed"
        nt = self.notes_text.get("1.0", "end").strip()

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.check_id:
                cur.execute("""
                    UPDATE production_quality_checks SET
                        check_date=?, check_type=?, result=?, checked_by=?,
                        notes=?, quantity=?, qty_passed=?, qty_failed=?,
                        receipt_id=?, inspector_name=?, status=?
                    WHERE id=?
                """, (cd, ct, rs, cb, nt or None, q, qp, qf,
                      self.receipt_id, ins, st, self.check_id))
            else:
                cur.execute("""
                    INSERT INTO production_quality_checks
                        (company_id, order_id, check_date, check_type, result,
                         checked_by, notes, is_deleted, quantity,
                         qty_passed, qty_failed, receipt_id, inspector_name, status)
                    VALUES (?,?,?,?,?,?,?,0,?,?,?,?,?,?)
                """, (self.company_id, self.order_id, cd, ct, rs, cb,
                      nt or None, q, qp, qf, self.receipt_id, ins, st))
            conn.commit(); conn.close()
        except Exception as e:
            try: conn.rollback(); conn.close()
            except Exception: pass
            messagebox.showerror("خطأ", f"تعذر الحفظ: {e}", parent=self); return

        try: recompute_order_quality_status(self.order_id, self.company_id)
        except Exception: pass

        messagebox.showinfo("تم", "تم حفظ الفحص بنجاح", parent=self)
        try:
            if self.on_save: self.on_save()
        except Exception: pass
        self.destroy()


# ══════════════════════════════════════════════════════════════════
# QualityChecksListDialog
# ══════════════════════════════════════════════════════════════════
class QualityChecksListDialog(tk.Toplevel):
    def __init__(self, parent, company_id, order_id, on_close=None):
        super().__init__(parent)
        self.company_id = company_id
        self.order_id = order_id
        self.on_close = on_close

        c = get_colors()
        setup_dynamic_window(self, "فحوصات الجودة", 950, 600)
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
        self.title_var = tk.StringVar()
        tk.Label(top, textvariable=self.title_var, bg=c["bg"], font=("Arial", 12, "bold"), fg=c["primary"]).pack(side="right")

        tb = tk.Frame(self, bg=c["bg"])
        tb.pack(fill="x", padx=15, pady=5)
        make_button(tb, "➕ فحص جديد", self._add, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "🔄 تحديث", self._refresh, "primary", 12).pack(side="right", padx=3)

        cols = ("ID", "التاريخ", "نوع الفحص", "النتيجة", "الكمية", "الناجح", "الفاشل", "الفاحص", "QCP", "ملاحظات")
        widths = [50, 100, 180, 80, 70, 70, 70, 150, 60, 200]
        self.tree = make_tree(self, cols, widths, 18)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))
        self.tree.bind("<Double-1>", lambda e: self._edit())

        self.status_label = tk.Label(self, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)

    def _load_title(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT po.order_no, i.name AS pname FROM production_orders po LEFT JOIN items i ON po.product_id=i.id WHERE po.id=?", (self.order_id,))
            r = cur.fetchone(); conn.close()
            if r:
                self.title_var.set(f'أمر: {r["order_no"] or ""} — {r["pname"] or ""}')
        except Exception: pass

    def _refresh(self):
        self._load_title()
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT qc.id, qc.check_date, qc.check_type, qc.result,
                       qc.quantity, qc.qty_passed, qc.qty_failed,
                       qc.inspector_name, qc.notes, qc.qcp_id
                FROM production_quality_checks qc
                WHERE qc.order_id=? AND qc.company_id=? AND COALESCE(qc.is_deleted,0)=0
                ORDER BY qc.check_date DESC, qc.id DESC
            """, (self.order_id, self.company_id))
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self); return
        for r in rows:
            rl = RESULT_OPTIONS.get(r["result"], r["result"] or "")
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], r["check_date"] or "", r["check_type"] or "", rl,
                _fmt_num(r["quantity"] or 0), _fmt_num(r["qty_passed"] or 0),
                _fmt_num(r["qty_failed"] or 0), r["inspector_name"] or "-",
                r["qcp_id"] or "-", r["notes"] or "",
            ))
        s = get_qc_summary(self.order_id, self.company_id)
        self.status_label.config(
            text=f'إجمالي: {s["total"]} | ناجح: {s["pass"]} | فاشل: {s["fail"]} | جزئي: {s["partial"]} | الناجحة: {_fmt_num(s["qty_passed"])} | الفاشلة: {_fmt_num(s["qty_failed"])}')

    def _sel_id(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _add(self):
        QualityCheckDialog(self, self.company_id, order_id=self.order_id, on_save=self._refresh)

    def _edit(self):
        cid = self._sel_id()
        if cid:
            QualityCheckDialog(self, self.company_id, order_id=self.order_id, on_save=self._refresh, check_id=cid)

    def _delete(self):
        cid = self._sel_id()
        if not cid: return
        if not messagebox.askyesno("تأكيد", "حذف الفحص؟ (حذف منطقي)", parent=self): return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE production_quality_checks SET is_deleted=1 WHERE id=?", (cid,))
            conn.commit(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self); return
        try: recompute_order_quality_status(self.order_id, self.company_id)
        except Exception: pass
        self._refresh()


# ══════════════════════════════════════════════════════════════════
# QualityControlPointDialog
# ══════════════════════════════════════════════════════════════════
class QualityControlPointDialog(tk.Toplevel):
    def __init__(self, parent, company_id, on_save, qcp_id=None):
        super().__init__(parent)
        self.company_id = company_id
        self.on_save = on_save
        self.qcp_id = qcp_id

        c = get_colors()
        setup_dynamic_window(self, "تعديل QCP" if qcp_id else "QCP جديد", 720, 620)
        self.configure(bg=c["bg"])
        try: self.transient(parent)
        except Exception: pass
        try: self.grab_set()
        except Exception: pass

        self._build(c)
        if qcp_id: self._load(qcp_id)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_var, width=50).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="نوع الفحص *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.check_type_var = tk.StringVar(value=CHECK_TYPE_OPTIONS[0])
        ttk.Combobox(f, textvariable=self.check_type_var, values=CHECK_TYPE_OPTIONS,
                     state="readonly", width=35).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        # Lookups
        self._bom_map = {"": None}
        self._prod_map = {"": None}
        self._wc_map = {"": None}
        self._load_lookups()

        tk.Label(f, text="BOM (اختياري):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.bom_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.bom_var, values=list(self._bom_map.keys()),
                     state="readonly", width=50).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المنتج (اختياري):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.prod_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.prod_var, values=list(self._prod_map.keys()),
                     state="readonly", width=50).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="خط الإنتاج:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.wc_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.wc_var, values=list(self._wc_map.keys()),
                     state="readonly", width=35).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="توقيت الإنشاء:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.trigger_var = tk.StringVar(value="order_confirm")
        ttk.Combobox(f, textvariable=self.trigger_var,
                     values=[f"{k} - {v}" for k, v in TRIGGER_STAGE_OPTIONS.items()],
                     state="readonly", width=35).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        self.trigger_var.set(f"order_confirm - {TRIGGER_STAGE_OPTIONS['order_confirm']}")
        r += 1

        tk.Label(f, text="التكرار:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.freq_var = tk.StringVar(value="all")
        ttk.Combobox(f, textvariable=self.freq_var,
                     values=[f"{k} - {v}" for k, v in FREQUENCY_OPTIONS.items()],
                     state="readonly", width=35).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        self.freq_var.set(f"all - {FREQUENCY_OPTIONS['all']}")
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تعليمات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.instructions_text = tk.Text(f, width=55, height=4)
        self.instructions_text.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=6)
        r += 1

    def _load_lookups(self):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT id, code, name FROM bom WHERE company_id=? AND is_deleted=0 ORDER BY code", (self.company_id,))
            for r in cur.fetchall():
                self._bom_map[f'{r["code"]} - {r["name"] or ""}'] = r["id"]
            cur.execute("SELECT id, code, name FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code", (self.company_id,))
            for r in cur.fetchall():
                self._prod_map[f'{r["code"]} - {r["name"]}'] = r["id"]
            cur.execute("SELECT id, code, name FROM workcenters WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code", (self.company_id,))
            for r in cur.fetchall():
                self._wc_map[f'{r["code"]} - {r["name"]}'] = r["id"]
            conn.close()
        except Exception: pass

    def _load(self, qid):
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT * FROM quality_control_points WHERE id=?", (qid,))
            r = cur.fetchone(); conn.close()
            if not r: return
            self.name_var.set(r["name"] or "")
            self.check_type_var.set(r["check_type"] or CHECK_TYPE_OPTIONS[0])
            for k, v in self._bom_map.items():
                if v == r["bom_id"]: self.bom_var.set(k); break
            for k, v in self._prod_map.items():
                if v == r["product_id"]: self.prod_var.set(k); break
            for k, v in self._wc_map.items():
                if v == r["workcenter_id"]: self.wc_var.set(k); break
            for k, v in TRIGGER_STAGE_OPTIONS.items():
                if k == r["trigger_stage"]:
                    self.trigger_var.set(f"{k} - {v}"); break
            for k, v in FREQUENCY_OPTIONS.items():
                if k == r["control_frequency"]:
                    self.freq_var.set(f"{k} - {v}"); break
            self.active_var.set(int(r["is_active"] or 1))
            if r["instructions"]:
                self.instructions_text.insert("1.0", r["instructions"])
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self)

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self); return
        check_type = self.check_type_var.get().strip()
        bom_id = self._bom_map.get(self.bom_var.get())
        prod_id = self._prod_map.get(self.prod_var.get())
        wc_id = self._wc_map.get(self.wc_var.get())
        trigger = (self.trigger_var.get().split(" - ")[0] or "order_confirm").strip()
        freq = (self.freq_var.get().split(" - ")[0] or "all").strip()
        active = self.active_var.get()
        instr = self.instructions_text.get("1.0", "end").strip() or None

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.qcp_id:
                cur.execute("""
                    UPDATE quality_control_points SET
                        name=?, bom_id=?, product_id=?, workcenter_id=?,
                        check_type=?, trigger_stage=?, control_frequency=?,
                        instructions=?, is_active=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (name, bom_id, prod_id, wc_id, check_type, trigger, freq,
                      instr, active, self.qcp_id))
            else:
                cur.execute("""
                    INSERT INTO quality_control_points
                        (company_id, name, bom_id, product_id, workcenter_id,
                         check_type, trigger_stage, control_frequency,
                         instructions, is_active)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                """, (self.company_id, name, bom_id, prod_id, wc_id,
                      check_type, trigger, freq, instr, active))
            conn.commit(); conn.close()
        except Exception as e:
            try: conn.rollback(); conn.close()
            except Exception: pass
            messagebox.showerror("خطأ", f"تعذر الحفظ: {e}", parent=self); return
        messagebox.showinfo("تم", "تم حفظ QCP", parent=self)
        try:
            if self.on_save: self.on_save()
        except Exception: pass
        self.destroy()


# ══════════════════════════════════════════════════════════════════
# QualityControlPointsTab
# ══════════════════════════════════════════════════════════════════
class QualityControlPointsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="🎯 نقاط مراقبة الجودة (QCP)",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold")).pack(side="right")

        tb = tk.Frame(self.parent, bg=c["bg"])
        tb.pack(fill="x", padx=15, pady=5)
        make_button(tb, "➕ QCP جديد", self._add, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "🔄 تحديث", self._refresh, "primary", 12).pack(side="right", padx=3)

        cols = ("ID", "الاسم", "نوع الفحص", "BOM", "المنتج", "خط الإنتاج",
                "التوقيت", "التكرار", "نشط")
        widths = [50, 220, 180, 150, 180, 150, 160, 100, 50]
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
            cur.execute("""
                SELECT qcp.*, b.code AS bom_code,
                       i.name AS prod_name,
                       wc.code AS wc_code
                FROM quality_control_points qcp
                LEFT JOIN bom b ON qcp.bom_id=b.id
                LEFT JOIN items i ON qcp.product_id=i.id
                LEFT JOIN workcenters wc ON qcp.workcenter_id=wc.id
                WHERE qcp.company_id=? AND COALESCE(qcp.is_deleted,0)=0
                ORDER BY qcp.id DESC
            """, (self.company_id,))
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self.parent); return
        for r in rows:
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], r["name"] or "",
                r["check_type"] or "",
                r["bom_code"] or "-",
                r["prod_name"] or "-",
                r["wc_code"] or "-",
                TRIGGER_STAGE_OPTIONS.get(r["trigger_stage"], r["trigger_stage"]),
                FREQUENCY_OPTIONS.get(r["control_frequency"], r["control_frequency"]),
                "✓" if r["is_active"] else "✗",
            ))
        self.status_label.config(text=f"إجمالي: {len(rows)} QCP")

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _add(self):
        QualityControlPointDialog(self.parent, self.company_id, self._refresh)

    def _edit(self):
        qid = self._sel()
        if qid:
            QualityControlPointDialog(self.parent, self.company_id, self._refresh, qcp_id=qid)

    def _delete(self):
        qid = self._sel()
        if not qid: return
        if not messagebox.askyesno("تأكيد", "حذف QCP؟ (حذف منطقي)", parent=self.parent): return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE quality_control_points SET is_deleted=1, is_active=0 WHERE id=?", (qid,))
            conn.commit(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.parent); return
        self._refresh()


# ══════════════════════════════════════════════════════════════════
# QualityChecksBrowserTab (was QualityControlPointsTab placeholder)
# ══════════════════════════════════════════════════════════════════
class QualityChecksBrowserTab:
    """Browse all quality checks across all orders."""
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        top = tk.Frame(self.parent, bg=c["bg"])
        top.pack(fill="x", padx=15, pady=(15, 5))
        tk.Label(top, text="📋 جميع فحوصات الجودة",
                 bg=c["bg"], fg=c["primary"], font=("Arial", 13, "bold")).pack(side="right")
        make_button(top, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=3)

        cols = ("ID", "أمر الإنتاج", "المنتج", "التاريخ", "النوع",
                "النتيجة", "الكمية", "الناجح", "الفاشل", "QCP", "الفاحص")
        widths = [50, 100, 180, 100, 160, 80, 70, 70, 70, 60, 150]
        self.tree = make_tree(self.parent, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, padx=15, pady=(5, 15))

        self.status_label = tk.Label(self.parent, text="", bg=c["bg"])
        self.status_label.pack(side="bottom", fill="x", padx=15, pady=5)
        self._refresh()

    def _refresh(self):
        if self.tree is None: return
        for r in self.tree.get_children(): self.tree.delete(r)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT qc.id, qc.check_date, qc.check_type, qc.result,
                       qc.quantity, qc.qty_passed, qc.qty_failed,
                       qc.inspector_name, qc.qcp_id,
                       po.order_no, i.name AS product_name
                FROM production_quality_checks qc
                LEFT JOIN production_orders po ON qc.order_id=po.id
                LEFT JOIN items i ON po.product_id=i.id
                WHERE qc.company_id=? AND COALESCE(qc.is_deleted,0)=0
                ORDER BY qc.check_date DESC, qc.id DESC LIMIT 500
            """, (self.company_id,))
            rows = cur.fetchall(); conn.close()
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر التحميل: {e}", parent=self.parent); return
        for r in rows:
            rl = RESULT_OPTIONS.get(r["result"], r["result"] or "")
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["id"], r["order_no"] or "-", r["product_name"] or "-",
                r["check_date"] or "", r["check_type"] or "", rl,
                _fmt_num(r["quantity"] or 0), _fmt_num(r["qty_passed"] or 0),
                _fmt_num(r["qty_failed"] or 0), r["qcp_id"] or "-",
                r["inspector_name"] or "-",
            ))
        self.status_label.config(text=f"إجمالي: {len(rows)} فحص")


__all__ = [
    "QualityCheckDialog",
    "QualityChecksListDialog",
    "QualityControlPointDialog",
    "QualityControlPointsTab",
    "QualityChecksBrowserTab",
    "get_qc_status_for_order",
    "get_qc_summary",
    "recompute_order_quality_status",
    "generate_checks_for_order",
    "CHECK_TYPE_OPTIONS",
    "RESULT_OPTIONS",
    "QUALITY_STATUS_LABELS",
    "TRIGGER_STAGE_OPTIONS",
    "FREQUENCY_OPTIONS",
]
