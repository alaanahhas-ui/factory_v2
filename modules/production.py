
WAREHOUSE_TYPE_LABELS = {
    'main': 'رئيسي',
    'returns': 'مرتجعات',
    'under_inspection': 'تحت الفحص',
    'branch': 'فرع',
    'production_floor': 'أرضية إنتاج',
    'finished_goods': 'منتج تام',
}

# -*- coding: utf-8 -*-
"""
Factory v3 — Production Module (v4.3 — Odoo 17 FULL)
======================================================
v4.3 = v4.2 + 9 أسطر update_idletasks() في ProductionModule.show()
       (يجبر Notebook على حساب عرض Tab Frame قبل build → الأزرار تظهر).

Author: Factory v3 Team
Date:   2026-10-29
Version: 4.3
"""

import os
import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, setup_dynamic_window,
    bind_windows_shortcuts, attach_standard_events, generate_code_safe,
    build_standard_screen, enable_tab_drag_drop,
    make_scrollable_notebook,
    add_h_scrollbar_to_tree,
)
from modules.production_byproducts import ByproductDialog
from core.widgets.searchable_combo import SearchableCombobox
from core.production_posting import (
    post_component_issue as post_production_component_issue,
    post_finish_receipt as post_production_finish_receipt,
)


# ══════════════════════════════════════════════════════════════
# CONSTANTS
# ══════════════════════════════════════════════════════════════
ORDER_STATUS_LABELS = {
    "draft": "مسودة",
    "confirmed": "مؤكّد",
    "in_progress": "قيد التنفيذ",
    "completed": "مكتمل",
    "cancelled": "ملغى",
}
ISSUE_STATUS_LABELS = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى"}
RECEIPT_STATUS_LABELS = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى"}
OPERATION_STATUS_LABELS = {
    "pending": "معلّقة",
    "in_progress": "قيد التنفيذ",
    "done": "منتهية",
    "cancelled": "ملغاة",
}
BOM_TYPE_LABELS = {"normal": "عادي", "phantom": "وهمي (Phantom)"}
WORKCENTER_TYPE_LABELS = {"manual": "يدوي", "automatic": "تلقائي"}


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════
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


def _get_company_id(app):
    return getattr(app, "current_company_id", 1)


def _get_warehouses(company_id, exclude_floor=False):
    conn = get_conn()
    cur = conn.cursor()
    sql = ("SELECT id, name FROM warehouses "
           "WHERE company_id=? AND is_deleted=0 AND is_active=1")
    if exclude_floor:
        sql += " AND (warehouse_type IS NULL OR warehouse_type != 'production_floor')"
    sql += " ORDER BY name"
    cur.execute(sql, (company_id,))
    rows = {r["name"]: r["id"] for r in cur.fetchall()}
    conn.close()
    return rows


def _get_production_floors(company_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, name FROM warehouses "
        "WHERE company_id=? AND is_deleted=0 AND is_active=1 "
        "AND warehouse_type='production_floor' ORDER BY name",
        (company_id,),
    )
    rows = {r["name"]: r["id"] for r in cur.fetchall()}
    conn.close()
    return rows


def _get_workcenters(company_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, code, name FROM workcenters "
        "WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code",
        (company_id,),
    )
    rows = {"{} - {}".format(r["code"], r["name"]): r["id"] for r in cur.fetchall()}
    conn.close()
    return rows


def _get_manufactured_items(company_id, only_manufactured=False):
    conn = get_conn()
    cur = conn.cursor()
    sql = (
        "SELECT id, code, name, uom_id, cost, price, has_serial, stock "
        "FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1"
    )
    if only_manufactured:
        sql += " AND is_manufactured=1"
    sql += " ORDER BY code"
    cur.execute(sql, (company_id,))
    result = {"{} - {}".format(r["code"], r["name"]): dict(r) for r in cur.fetchall()}
    conn.close()
    return result


def _get_all_items(company_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, code, name, uom_id, cost, price, has_serial, stock, is_manufactured "
        "FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code",
        (company_id,),
    )
    result = {"{} - {}".format(r["code"], r["name"]): dict(r) for r in cur.fetchall()}
    conn.close()
    return result



def _get_bom_components_items(company_id):
    """
    [Added by fix_bom_components_filter.py]
    يرجع فقط الأصناف الصالحة كمكونات BOM (متوافق مع Odoo 17).

    استبعاد:
    - is_manufactured = 1 (المنتجات النهائية — لها BOM خاص بها)
    
    يشمل:
    - raw / semi / consumable / service
    - أي صنف آخر بدون علامة is_manufactured
    """
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, code, name, uom_id, cost, price, has_serial, stock, "
        "is_manufactured, item_type "
        "FROM items "
        "WHERE company_id=? AND is_deleted=0 AND is_active=1 "
        "  AND (is_manufactured IS NULL OR is_manufactured = 0) "
        "ORDER BY code",
        (company_id,),
    )
    result = {"{} - {}".format(r["code"], r["name"]): dict(r) for r in cur.fetchall()}
    conn.close()
    return result


def _get_uoms(company_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, code, name FROM uoms "
        "WHERE company_id=? AND is_deleted=0 ORDER BY id",
        (company_id,),
    )
    rows = {"{} - {}".format(r["code"], r["name"]): r["id"] for r in cur.fetchall()}
    conn.close()
    return rows


def _split_serials(text):
    if not text:
        return []
    for sep in [",", ";", " "]:
        text = text.replace(sep, "\n")
    return [s.strip() for s in text.split("\n") if s.strip()]


# ══════════════════════════════════════════════════════════════
# MAIN MODULE (v4.3 — update_idletasks fix)
# ══════════════════════════════════════════════════════════════
class ProductionModule:
    def __init__(self, app):
        self.app = app
        self.company_id = _get_company_id(app)

    def show(self, parent=None):
        if parent is None:
            self.app.clear_content()
            parent = self.app.content

        c = get_colors()
        self.notebook = ttk.Notebook(parent)
        toolbar = tk.Frame(parent, bg=c["bg"], height=35)
        toolbar.pack(side="top", fill="x", padx=10, pady=(0, 5))
        make_button(toolbar, "🔧 أدوات إضافية (13)", self._open_extended_tools, "primary", 18).pack(side="right", padx=5)

        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # ─── 7 ESSENTIAL TABS ───
        t1 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t1, text="📝 أوامر الإنتاج")
        self.notebook.update_idletasks()
        self._po_tab = ProductionOrdersTab(self.app, self.company_id, t1)
        self._po_tab.build()

        t2 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t2, text="📋 قوائم المواد (BOM)")
        self.notebook.update_idletasks()
        BomTab(self.app, self.company_id, t2).build()

        t3 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t3, text="⚙️ خطوط الإنتاج")
        self.notebook.update_idletasks()
        WorkcentersTab(self.app, self.company_id, t3).build()

        t4 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t4, text="📤 صرف المكونات")
        self.notebook.update_idletasks()
        ComponentIssuesTab(self.app, self.company_id, t4).build()

        t5 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t5, text="📥 استلام المنتج التام")
        self.notebook.update_idletasks()
        FinishReceiptsTab(self.app, self.company_id, t5).build()

        t6 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t6, text="📊 لوحة المعلومات")
        self.notebook.update_idletasks()
        try:
            from modules.production_dashboard import ProductionDashboardTab
            self._dash_tab = ProductionDashboardTab(self.app, self.company_id, t6)
            self._dash_tab.build()
        except Exception:
            import traceback; traceback.print_exc()

        t7 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(t7, text="🎯 مراقبة الجودة")
        self.notebook.update_idletasks()
        try:
            from modules.production_quality import QualityChecksBrowserTab
            self._qc_tab = QualityChecksBrowserTab(self.app, self.company_id, t7)
            self._qc_tab.build()
        except Exception:
            import traceback; traceback.print_exc()

        # ─── "More" button — opens Toplevel with remaining 13 tabs ───
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _open_extended_tools(self):
        """Open a Toplevel with 13 additional tabs."""
        c = get_colors()
        dlg = tk.Toplevel(self.app)
        dlg.title("أدوات إنتاج إضافية — Factory v3")
        dlg.geometry("1200x800")
        dlg.transient(self.app)
        dlg.configure(bg=c["bg"])
        try:
            dlg.grab_set()
        except Exception:
            pass

        ext_nb = ttk.Notebook(dlg)
        ext_nb.pack(fill="both", expand=True, padx=10, pady=10)

        def _add_tab(title, build_fn):
            try:
                t = tk.Frame(ext_nb, bg=c["bg"])
                ext_nb.add(t, text=title)
                build_fn(t)
            except Exception:
                import traceback; traceback.print_exc()

        # 13 additional tabs
        _add_tab("🌳 شجرة المنتج", lambda t: BomTreeTab(self.app, self.company_id, t).build())
        _add_tab("💰 تحليل التكلفة", lambda t: CostAnalysisTab(self.app, self.company_id, t).build())
        _add_tab("📊 التقارير", lambda t: ReportsTab(self.app, self.company_id, t).build())

        def _bom_excel(t):
            from modules.production_bom_excel import BomExcelTab
            BomExcelTab(self.app, self.company_id, t).build()
        _add_tab("📤📥 استيراد/تصدير BOM", _bom_excel)

        def _items_excel(t):
            from modules.production_items_excel import ItemsExcelTab
            ItemsExcelTab(self.app, self.company_id, t).build()
        _add_tab("📤📥 استيراد/تصدير الأصناف", _items_excel)

        def _qcp(t):
            from modules.production_quality import QualityControlPointsTab
            QualityControlPointsTab(self.app, self.company_id, t).build()
        _add_tab("🎯 نقاط الفحص (QCP)", _qcp)

        def _scrap(t):
            from modules.production_scrap import ProductionScrapTab
            ProductionScrapTab(self.app, self.company_id, t).build()
        _add_tab("🗑️ الهالك", _scrap)

        def _lot(t):
            from modules.production_lot_serial import LotSerialBrowserTab
            LotSerialBrowserTab(self.app, self.company_id, t).build()
        _add_tab("🔢 Lot/Serial", _lot)

        def _bo(t):
            from modules.production_backorder import BackordersTab
            BackordersTab(self.app, self.company_id, t).build()
        _add_tab("🔄 Backorders", _bo)

        def _gantt(t):
            from modules.production_dashboard import ProductionGanttTab
            ProductionGanttTab(self.app, self.company_id, t).build()
        _add_tab("📅 جانت", _gantt)

        def _wo(t):
            from modules.production_workorders import WorkOrdersTab
            WorkOrdersTab(self.app, self.company_id, t).build()
        _add_tab("🛠️ Work Orders", _wo)

        def _oee(t):
            from modules.production_oee import ProductionOEETab
            ProductionOEETab(self.app, self.company_id, t).build()
        _add_tab("📈 OEE", _oee)

        def _oee_rep(t):
            from modules.production_oee import OEEReportTab
            OEEReportTab(self.app, self.company_id, t).build()
        _add_tab("📊 OEE Report", _oee_rep)

        make_button(dlg, "❌ إغلاق", dlg.destroy, "danger", 14).pack(pady=10)
    def _on_tab_changed(self, event):
        """v4.7+fix03: refresh current tab on switch"""
        try:
            idx = self.notebook.index(self.notebook.select())
        except Exception:
            return
        # Production Orders tab (index 2) — refresh its tree
        if idx == 2:
            try:
                po_tab = getattr(self, "_po_tab", None)
                if po_tab is not None and hasattr(po_tab, "_refresh"):
                    po_tab._refresh()
            except Exception:
                pass
        # QC tab (if present) — refresh
        qc_idx = getattr(self, "_qc_tab_idx", -1)
        if qc_idx >= 0 and idx == qc_idx:
            try:
                qc_tab = getattr(self, "_qc_tab", None)
                if qc_tab is not None and hasattr(qc_tab, "_refresh"):
                    qc_tab._refresh()
            except Exception:
                pass
class WorkcentersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "⚙️ خطوط الإنتاج",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الكود", "الاسم", "النوع",
            "تكلفة/ساعة", "طاقة/ساعة", "طاقة/يوم",
            "كفاءة %", "كفاءة وقت %", "Overhead %",
            "الإدارة", "المخزن", "نشط",
        )
        widths = [50, 90, 200, 80, 100, 100, 100, 80, 100, 100, 120, 120, 50]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT w.id, w.code, w.name, w.workcenter_type,
                   w.cost_per_hour, w.capacity_per_hour, w.capacity_per_day,
                   w.efficiency_percent, w.time_efficiency_percent,
                   w.overhead_percent, w.is_active, w.sequence,
                   d.name AS dept_name, wh.name AS wh_name
            FROM workcenters w
            LEFT JOIN departments d ON w.department_id = d.id
            LEFT JOIN warehouses wh ON w.warehouse_id = wh.id
            WHERE w.company_id=? AND w.is_deleted=0
            ORDER BY w.sequence, w.code
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            wtype = row.get("workcenter_type") or "manual"
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", row["name"] or "",
                WORKCENTER_TYPE_LABELS.get(wtype, wtype),
                _fmt_num(row["cost_per_hour"]),
                _fmt_num(row["capacity_per_hour"]),
                _fmt_num(row["capacity_per_day"]),
                _fmt_num(row["efficiency_percent"]),
                _fmt_num(row["time_efficiency_percent"]),
                _fmt_num(row["overhead_percent"]),
                row["dept_name"] or "-",
                row["wh_name"] or "-",
                "✓" if row["is_active"] else "✗",
            ))

        if self.status_label:
            self.status_label.config(text="إجمالي: {} خط إنتاج".format(len(self._all_rows)))

    def _sel(self):
        if not self.tree:
            return None
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        WorkcenterDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if iid:
            WorkcenterDialog(self.app, self.company_id, self._refresh, wc_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno("تأكيد", "حذف خط الإنتاج؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE workcenters SET is_deleted=1, is_active=0,
                    deleted_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


class WorkcenterDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, wc_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.wc_id = wc_id

        c = get_colors()
        setup_dynamic_window(
            self,
            "تعديل خط إنتاج" if wc_id else "خط إنتاج جديد",
            750, 650,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._dept_map = {}
        self._wh_map = {}
        self._load_lookups()
        self._build(c)
        if wc_id:
            self._load(wc_id)
        else:
            try:
                self.code_var.set(
                    generate_code_safe("workcenters", "WC-", self.company_id, pad=3)
                )
            except Exception:
                self.code_var.set("WC-{}".format(datetime.now().strftime("%H%M%S")))

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT id, name FROM departments "
            "WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name",
            (self.company_id,),
        )
        self._dept_map = {"": None}
        for r in cur.fetchall():
            self._dept_map[r["name"]] = r["id"]

        cur.execute(
            "SELECT id, name FROM warehouses "
            "WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name",
            (self.company_id,),
        )
        self._wh_map = {"": None}
        for r in cur.fetchall():
            self._wh_map[r["name"]] = r["id"]
        conn.close()


    def _disable_inputs(self):
        def _rec(w):
            try:
                cls = w.winfo_class()
                if cls in ("Entry", "TEntry", "Text"):
                    w.configure(state="disabled", bg="#f0f0f0")
                elif cls == "TCombobox":
                    w.configure(state="disabled")
                elif cls == "Button":
                    txt = str(w.cget("text"))
                    if any(k in txt for k in ["حفظ", "ترحيل", "إضافة", "تعديل", "حذف", "💾", "✅", "➕", "✏️", "🗑️"]):
                        w.configure(state="disabled", bg="#CCCCCC", fg="#666666")
            except Exception:
                pass
            for ch in w.winfo_children():
                _rec(ch)
        _rec(self)



    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10)
        btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        canvas_frame = tk.Frame(self, bg=c["bg"])
        canvas_frame.pack(fill="both", expand=True)
        canvas = tk.Canvas(canvas_frame, bg=c["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=c["bg"])
        inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        f = inner
        r = 0

        tk.Label(f, text="📋 بيانات أساسية", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=10, pady=(10, 6))
        r += 1

        tk.Label(f, text="الكود *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.code_var = tk.StringVar()
        tk.Entry(f, textvariable=self.code_var, width=20, state="readonly").grid(
            row=r, column=1, sticky="w", padx=5, pady=4)

        tk.Label(f, text="التسلسل:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.sequence_var = tk.StringVar(value="10")
        tk.Entry(f, textvariable=self.sequence_var, width=10).grid(
            row=r, column=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="الاسم *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        self.name_var = tk.StringVar()
        e = tk.Entry(f, textvariable=self.name_var, width=60)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(e)
        r += 1

        tk.Label(f, text="الاسم (EN):", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.name_en_var = tk.StringVar()
        tk.Entry(f, textvariable=self.name_en_var, width=60).grid(
            row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="النوع:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.type_var = tk.StringVar(value="manual")
        ttk.Combobox(f, textvariable=self.type_var,
                     values=list(WORKCENTER_TYPE_LABELS.keys()),
                     state="readonly", width=18).grid(
            row=r, column=1, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="💰 التكلفة والطاقة", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=10, pady=(12, 6))
        r += 1

        tk.Label(f, text="تكلفة/ساعة *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.cost_var = tk.StringVar(value="0")
        e = tk.Entry(f, textvariable=self.cost_var, width=20)
        e.grid(row=r, column=1, sticky="w", padx=5, pady=4)
        bind_windows_shortcuts(e)

        tk.Label(f, text="طاقة/ساعة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.capacity_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.capacity_var, width=15).grid(
            row=r, column=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="طاقة/يوم:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.capacity_day_var = tk.StringVar(value="1")
        tk.Entry(f, textvariable=self.capacity_day_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=4)

        tk.Label(f, text="Overhead %:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.overhead_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.overhead_var, width=15).grid(
            row=r, column=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="كفاءة % (كمية):", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        self.eff_var = tk.StringVar(value="100")
        tk.Entry(f, textvariable=self.eff_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=4)

        tk.Label(f, text="كفاءة وقت %:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.time_eff_var = tk.StringVar(value="100")
        tk.Entry(f, textvariable=self.time_eff_var, width=15).grid(
            row=r, column=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="🏢 المواقع والربط", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=10, pady=(12, 6))
        r += 1

        tk.Label(f, text="الإدارة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.dept_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.dept_var,
                     values=list(self._dept_map.keys()),
                     state="readonly", width=28).grid(
            row=r, column=1, sticky="w", padx=5, pady=4)

        tk.Label(f, text="المخزن:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.wh_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.wh_var,
                     values=list(self._wh_map.keys()),
                     state="readonly", width=25).grid(
            row=r, column=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="📝 الوصف والملاحظات", bg=c["bg"], fg=c["primary"],
                 font=("Arial", 12, "bold")).grid(
            row=r, column=0, columnspan=4, sticky="w", padx=10, pady=(12, 6))
        r += 1

        tk.Label(f, text="الوصف:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=4)
        self.desc_text = tk.Text(f, width=60, height=2)
        self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=4)
        self.notes_text = tk.Text(f, width=60, height=2)
        self.notes_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        r += 1

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(f, text="نشط", variable=self.active_var, bg=c["bg"]).grid(
            row=r, column=1, sticky="w", padx=5, pady=10)
        r += 1

    def _load(self, wid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM workcenters WHERE id=?", (wid,))
        w = cur.fetchone()
        conn.close()
        if not w:
            self.destroy()
            return

        self.code_var.set(w["code"] or "")
        self.name_var.set(w["name"] or "")
        self.name_en_var.set(w["name_en"] or "")
        self.type_var.set(w["workcenter_type"] or "manual")
        self.cost_var.set(str(w["cost_per_hour"] or 0))
        self.capacity_var.set(str(w["capacity_per_hour"] or 1))
        self.capacity_day_var.set(str(w["capacity_per_day"] or 1))
        self.eff_var.set(str(w["efficiency_percent"] or 100))
        self.time_eff_var.set(str(w["time_efficiency_percent"] or 100))
        self.overhead_var.set(str(w["overhead_percent"] or 0))
        self.sequence_var.set(str(w["sequence"] or 10))
        self.active_var.set(int(w["is_active"] or 1))

        if w["description"]:
            self.desc_text.insert("1.0", w["description"])
        if w["notes"]:
            self.notes_text.insert("1.0", w["notes"])

        for k, v in self._dept_map.items():
            if v == w["department_id"]:
                self.dept_var.set(k)
                break
        for k, v in self._wh_map.items():
            if v == w["warehouse_id"]:
                self.wh_var.set(k)
                break

    def _save(self):
        # ─── VALIDATION (fix06) ───
        _code_v = (self.code_var.get() or "").strip()
        _name_v = (self.name_var.get() or "").strip()
        _cost_v = _safe_float(self.cost_var.get(), 0.0)
        _cap_v = _safe_float(self.capacity_var.get(), 1.0)
        if not _name_v:
            messagebox.showerror("تنبيه", "اسم خط الإنتاج مطلوب", parent=self)
            return
        if _cost_v < 0:
            messagebox.showerror("تنبيه", "التكلفة/ساعة لا يمكن أن تكون سالبة", parent=self)
            return
        if _cap_v <= 0:
            messagebox.showerror("تنبيه", "الطاقة/ساعة يجب أن تكون > 0", parent=self)
            return
        _conn_v = get_conn(); _cur_v = _conn_v.cursor()
        try:
            if self.wc_id:
                _cur_v.execute("SELECT id FROM workcenters WHERE company_id=? AND code=? AND id != ? AND is_deleted=0",
                               (self.company_id, _code_v, self.wc_id))
            else:
                _cur_v.execute("SELECT id FROM workcenters WHERE company_id=? AND code=? AND is_deleted=0",
                               (self.company_id, _code_v))
            _dup_v = _cur_v.fetchone()
            if _dup_v:
                messagebox.showerror("تنبيه",
                    "كود خط الإنتاج \"" + _code_v + "\" مستخدم بالفعل (ID=" + str(_dup_v["id"]) + ")",
                    parent=self)
                return
        finally:
            _conn_v.close()
        # ─── END VALIDATION ───
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "الاسم مطلوب", parent=self)
            return

        cost = _safe_float(self.cost_var.get())
        capacity = _safe_float(self.capacity_var.get(), 1.0) or 1.0
        capacity_day = _safe_float(self.capacity_day_var.get(), 1.0) or 1.0
        eff = _safe_float(self.eff_var.get(), 100.0)
        time_eff = _safe_float(self.time_eff_var.get(), 100.0)
        overhead = _safe_float(self.overhead_var.get())
        sequence = int(_safe_float(self.sequence_var.get(), 10))

        dept_id = self._dept_map.get(self.dept_var.get())
        wh_id = self._wh_map.get(self.wh_var.get())
        desc = self.desc_text.get("1.0", "end").strip()
        notes = self.notes_text.get("1.0", "end").strip()

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.wc_id:
                cur.execute("""
                    UPDATE workcenters SET
                        name=?, name_en=?, workcenter_type=?,
                        cost_per_hour=?, capacity_per_hour=?, capacity_per_day=?,
                        efficiency_percent=?, time_efficiency_percent=?, overhead_percent=?,
                        department_id=?, warehouse_id=?, description=?, sequence=?,
                        notes=?, is_active=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    name, self.name_en_var.get() or None,
                    self.type_var.get(),
                    cost, capacity, capacity_day,
                    eff, time_eff, overhead,
                    dept_id, wh_id, desc or None, sequence,
                    notes or None, self.active_var.get(),
                    self.wc_id,
                ))
            else:
                cur.execute("""
                    INSERT INTO workcenters
                    (company_id, code, name, name_en, workcenter_type,
                     cost_per_hour, capacity_per_hour, capacity_per_day,
                     efficiency_percent, time_efficiency_percent, overhead_percent,
                     department_id, warehouse_id, description, sequence,
                     notes, is_active)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, self.code_var.get(),
                    name, self.name_en_var.get() or None,
                    self.type_var.get(),
                    cost, capacity, capacity_day,
                    eff, time_eff, overhead,
                    dept_id, wh_id, desc or None, sequence,
                    notes or None, self.active_var.get(),
                ))
            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم الحفظ", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


# ══════════════════════════════════════════════════════════════
# TAB 2: BOM
# ══════════════════════════════════════════════════════════════
class BomTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📋 قوائم المواد (BOM)",
            self._refresh, self._add, self._edit, self._delete,
            None, None, None,
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID", "الكود", "المنتج", "الكمية", "الوحدة",
            "النوع", "خط الإنتاج", "صالة الإنتاج", "المخزن", "نشط",
        )
        widths = [50, 100, 250, 80, 80, 90, 150, 150, 150, 50]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT b.id, b.code, b.name, b.quantity, b.bom_type, b.is_active,
                   i.name AS product_name, i.code AS product_code,
                   u.code AS uom_code,
                   wc.name AS wc_name, wh.name AS floor_name,
                   w.name AS wh_name
            FROM bom b
            LEFT JOIN items i ON b.product_id = i.id
            LEFT JOIN uoms u ON b.uom_id = u.id
            LEFT JOIN workcenters wc ON b.workcenter_id = wc.id
            LEFT JOIN warehouses wh ON b.production_floor_id = wh.id
            LEFT JOIN warehouses w ON b.warehouse_id = w.id
            WHERE b.company_id=? AND b.is_deleted=0
            ORDER BY b.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            product_label = "{} - {}".format(
                row["product_code"] or "", row["product_name"] or "")
            # [Script 109] Show BOM Name alongside Product
            bom_name = row.get("name") or ""
            display_product = f"{product_label} [{bom_name}]" if bom_name else product_label
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"] or "", display_product,
                _fmt_num(row["quantity"]),
                row["uom_code"] or "-",
                BOM_TYPE_LABELS.get(row["bom_type"], row["bom_type"] or ""),
                row["wc_name"] or "-",
                row["floor_name"] or "-",
                row["wh_name"] or "-",
                "✓" if row["is_active"] else "✗",
            ))

        if self.status_label:
            self.status_label.config(text="إجمالي: {} BOM".format(len(self._all_rows)))

    def _sel(self):
        if not self.tree:
            return None
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        BomDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if iid:
            BomDialog(self.app, self.company_id, self._refresh, bom_id=iid)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno("تأكيد", "حذف BOM؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE bom SET is_deleted=1, is_active=0 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()


class BomDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, bom_id=None):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.bom_id = bom_id
        self.components = []
        self.byproducts = []
        self.operations = []

        self._prod_map = {}
        self._uom_map = {}
        self._wc_map = {}
        self._wh_map = {}
        self._floor_map = {}
        self._item_map = {}

        self._load_lookups()

        c = get_colors()
        setup_dynamic_window(
            self,
            "تعديل BOM" if bom_id else "BOM جديد",
            1200, 850,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        if bom_id:
            self._load(bom_id)
        else:
            try:
                self.code_var.set(
                    generate_code_safe("bom", "BOM-", self.company_id, pad=4))
            except Exception:
                self.code_var.set("BOM-{}".format(datetime.now().strftime("%H%M%S")))

    def _load_lookups(self):
        self._prod_map = _get_manufactured_items(self.company_id, only_manufactured=True)
        self._uom_map = _get_uoms(self.company_id)
        self._wc_map = _get_workcenters(self.company_id)
        self._wh_map = _get_warehouses(self.company_id, exclude_floor=True)
        self._floor_map = _get_production_floors(self.company_id)
        self._item_map = _get_bom_components_items(self.company_id)  # [fix] filter out manufactured

    def _build(self, c):
        # 1. أزرار الحفظ في الأسفل
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10)
        btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)
        make_button(btn, "📥 استيراد من BOM مشابهة", self._on_import_from_similar, "info", 22).pack(side="right", padx=10)
        make_button(btn, "🖨️ طباعة BOM", self._print_bom, "primary", 18).pack(side="right", padx=10)

        # 2. الحقول (header) في الأعلى
        header = tk.Frame(self, bg=c["bg"])
        header.pack(fill="x", padx=15, pady=(15, 5))
        r = 0

        tk.Label(header, text="الكود:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        self.code_var = tk.StringVar()
        tk.Entry(header, textvariable=self.code_var, width=20,
                 state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=4)

        tk.Label(header, text="النوع:", bg=c["bg"]).grid(
            row=r, column=2, sticky="e", padx=5, pady=4)
        self.type_var = tk.StringVar(value="normal")
        ttk.Combobox(header, textvariable=self.type_var,
                     values=list(BOM_TYPE_LABELS.keys()),
                     state="readonly", width=18).grid(
            row=r, column=3, sticky="w", padx=5, pady=4)

        self.active_var = tk.IntVar(value=1)
        tk.Checkbutton(header, text="نشط", variable=self.active_var,
                       bg=c["bg"]).grid(row=r, column=4, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(header, text="المنتج *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        self.product_combo = SearchableCombobox(header, width=45)
        self.product_combo.set_items([
            (info["id"], label) for label, info in self._prod_map.items()
        ])
        self.product_combo.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        self.product_combo.bind("<<ComboboxSelected>>",
                                lambda e: self._on_product_change())

        tk.Label(header, text="الكمية *:", bg=c["bg"]).grid(
            row=r, column=3, sticky="e", padx=5, pady=4)
        self.qty_var = tk.StringVar(value="1")
        tk.Entry(header, textvariable=self.qty_var, width=15).grid(
            row=r, column=4, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(header, text="الاسم:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        self.name_var = tk.StringVar()
        e = tk.Entry(header, textvariable=self.name_var, width=60)
        e.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(header, text="الوحدة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        self.uom_var = tk.StringVar()
        self.uom_combo = ttk.Combobox(header, textvariable=self.uom_var,
                                       values=list(self._uom_map.keys()),
                                       state="readonly", width=22)
        self.uom_combo.grid(row=r, column=1, sticky="w", padx=5, pady=4)

        tk.Label(header, text="خط الإنتاج:", bg=c["bg"]).grid(
            row=r, column=2, sticky="e", padx=5, pady=4)
        self.wc_var = tk.StringVar()
        ttk.Combobox(header, textvariable=self.wc_var,
                     values=[""] + list(self._wc_map.keys()),
                     state="readonly", width=35).grid(
            row=r, column=3, columnspan=2, sticky="w", padx=5, pady=4)
        r += 1

        tk.Label(header, text="صالة الإنتاج:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=4)
        self.floor_var = tk.StringVar()
        ttk.Combobox(header, textvariable=self.floor_var,
                     values=[""] + list(self._floor_map.keys()),
                     state="readonly", width=35).grid(
            row=r, column=1, columnspan=2, sticky="w", padx=5, pady=4)

        tk.Label(header, text="مخزن المكونات:", bg=c["bg"]).grid(
            row=r, column=3, sticky="e", padx=5, pady=4)
        self.wh_var = tk.StringVar()
        ttk.Combobox(header, textvariable=self.wh_var,
                     values=[""] + list(self._wh_map.keys()),
                     state="readonly", width=22).grid(
            row=r, column=4, sticky="w", padx=5, pady=4)
        r += 1

        # 3. notebook للمكونات والعمليات
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=15, pady=10)

        tab_comp = tk.Frame(nb, bg=c["bg"])
        nb.add(tab_comp, text="🧩 المكونات")
        self._build_components_tab(tab_comp, c)

        tab_ops = tk.Frame(nb, bg=c["bg"])
        nb.add(tab_ops, text="⚙️ العمليات")
        self._build_operations_tab(tab_ops, c)
        
        tab_bp = tk.Frame(nb, bg=c["bg"])
        nb.add(tab_bp, text="♻️ المنتجات الثانوية")
        self._build_byproducts_tab(tab_bp, c)

    def _print_bom(self):
        # [P05] Print BOM details
        try:
            from printing.pdf_base import build_document, get_company_info
            from core.ui_helpers import show_preview
            from core.db import get_conn
            import os
            comp_lines = [{"#": i, "name": c.get("component_label", ""), "qty": c.get("quantity", 0), "cost": c.get("unit_cost", 0), "total": float(c.get("quantity", 0)) * float(c.get("unit_cost", 0))} for i, c in enumerate(self.components, 1)]
            conn = get_conn(); info = get_company_info(self.company_id, conn); conn.close()
            pdf = build_document(
                company_info=info, doc_title=f"BOM - {self.name_var.get()}",
                doc_header_fields=[("الكود", self.code_var.get()), ("المنتج", self.product_combo.get()), ("الكمية", self.qty_var.get())],
                lines_data=comp_lines,
                lines_columns=[("#", "#", 6, "CENTER"), ("name", "المكون", 50, "RIGHT"), ("qty", "الكمية", 15, "CENTER"), ("cost", "التكلفة", 15, "CENTER"), ("total", "الإجمالي", 15, "CENTER")],
                totals_data=None, signatures=["مدير الإنتاج", "المدير الفني"], qr_data=f"BOM:{self.code_var.get()}", orientation="landscape"
            )
            if pdf: show_preview(None, pdf, "تفاصيل BOM")
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("خطأ", str(e), parent=self)

    def _on_import_from_similar(self):
        """يفتح نافذة اختيار BOM مشابهة وينسخ بياناتها."""
        from modules.production_bom_excel import ImportFromSimilarBomDialog

        def _apply(data):
            try:
                h = data["header"]
                for label, info in self._prod_map.items():
                    if info["id"] == h.get("product_id"):
                        self.product_combo.set(label)
                        break
                qty_val = str(h.get("quantity") or 1)
                if hasattr(self, "qty_var"):
                    self.qty_var.set(qty_val)
                if hasattr(self, "type_var"):
                    self.type_var.set(h.get("bom_type") or "normal")
                if h.get("uom_id") and hasattr(self, "uom_var"):
                    for k, v in self._uom_map.items():
                        if v == h["uom_id"]:
                            self.uom_var.set(k)
                            break
                if h.get("workcenter_id") and hasattr(self, "wc_var"):
                    for k, v in self._wc_map.items():
                        if v == h["workcenter_id"]:
                            self.wc_var.set(k)
                            break
                if h.get("production_floor_id") and hasattr(self, "floor_var"):
                    for k, v in self._floor_map.items():
                        if v == h["production_floor_id"]:
                            self.floor_var.set(k)
                            break
                if h.get("warehouse_id") and hasattr(self, "wh_var"):
                    for k, v in self._wh_map.items():
                        if v == h["warehouse_id"]:
                            self.wh_var.set(k)
                            break
                if hasattr(self, "components"):
                    self.components = []
                    for c_ in data.get("components", []):
                        comp_label = ""
                        for label, info in self._item_map.items():
                            if info["id"] == c_["component_id"]:
                                comp_label = label
                                break
                        self.components.append({
                            "component_id": c_["component_id"],
                            "component_label": comp_label,
                            "quantity": float(c_.get("quantity") or 0),
                            "uom_id": c_.get("uom_id"),
                            "unit_cost": float(c_.get("unit_cost") or 0),
                            "scrap_percent": float(c_.get("scrap_percent") or 0),
                            "sequence": int(c_.get("sequence") or 10),
                            "notes": c_.get("notes") or "",
                        })
                if hasattr(self, "operations"):
                    self.operations = []
                    for o_ in data.get("operations", []):
                        wc_label = ""
                        if o_.get("workcenter_id"):
                            for k, v in self._wc_map.items():
                                if v == o_["workcenter_id"]:
                                    wc_label = k
                                    break
                        self.operations.append({
                            "name": o_.get("name") or "",
                            "workcenter_id": o_.get("workcenter_id"),
                            "workcenter_label": wc_label,
                            "duration_minutes": float(o_.get("duration_minutes") or 0),
                            "cost_per_hour": float(o_.get("cost_per_hour") or 0),
                            "sequence": int(o_.get("sequence") or 10),
                            "notes": o_.get("notes") or "",
                        })
                if hasattr(self, "_render_components"):
                    self._render_components()
                if hasattr(self, "_render_operations"):
                    self._render_operations()
                messagebox.showinfo(
                    "تم",
                    "تم استيراد:\n"
                    f"  • {len(getattr(self, 'components', []))} مكون\n"
                    f"  • {len(getattr(self, 'operations', []))} عملية\n\n"
                    "راجع البيانات ثم اضغط 💾 حفظ.",
                    parent=self,
                )
            except Exception as e:
                import traceback
                traceback.print_exc()
                messagebox.showerror("خطأ", f"فشل التطبيق:\n{e}", parent=self)

        ImportFromSimilarBomDialog(self, self.company_id, on_select=_apply)

    def _build_components_tab(self, parent, c):
        tb = tk.Frame(parent, bg=c["bg"])
        tb.pack(fill="x", pady=5, padx=5)
        make_button(tb, "➕ إضافة مكون", self._add_component,
                    "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_component,
                    "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_component,
                    "danger", 12).pack(side="right", padx=3)

        cols = ("#", "المكون", "الكمية", "الوحدة",
                "تكلفة الوحدة", "الإجمالي", "هالك %")
        widths = [35, 260, 80, 80, 100, 100, 80]
        self.comp_tree = make_tree(parent, cols, widths, 12)
        self.comp_tree.pack(fill="both", expand=True, padx=5, pady=5, side="right")
        self.comp_tree.bind("<Double-1>", lambda e: self._edit_component())

    def _build_operations_tab(self, parent, c):
        tb = tk.Frame(parent, bg=c["bg"])
        tb.pack(fill="x", pady=5, padx=5)
        make_button(tb, "➕ إضافة عملية", self._add_operation,
                    "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_operation,
                    "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_operation,
                    "danger", 12).pack(side="right", padx=3)

        cols = ("#", "العملية", "خط الإنتاج",
                "المدة (دقيقة)", "تكلفة/ساعة", "الإجمالي")
        widths = [35, 250, 200, 120, 120, 120]
        self.op_tree = make_tree(parent, cols, widths, 12)
        self.op_tree.pack(fill="both", expand=True, padx=5, pady=5, side="right")
        self.op_tree.bind("<Double-1>", lambda e: self._edit_operation())


    def _build_byproducts_tab(self, parent, c):
        tb = tk.Frame(parent, bg=c["bg"])
        tb.pack(fill="x", pady=5, padx=5)
        make_button(tb, "➕ إضافة منتج ثانوي", self._add_byproduct,
                    "success", 18).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_byproduct,
                    "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_byproduct,
                    "danger", 12).pack(side="right", padx=3)

        cols = ("#", "المنتج", "الكمية", "الوحدة", "تكلفة الوحدة", "الإجمالي")
        widths = [35, 260, 80, 80, 100, 100]
        self.bp_tree = make_tree(parent, cols, widths, 12)
        self.bp_tree.pack(fill="both", expand=True, padx=5, pady=5, side="right")
        self.bp_tree.bind("<Double-1>", lambda e: self._edit_byproduct())

    def _render_byproducts(self):
        if not hasattr(self, "bp_tree") or self.bp_tree is None:
            return
        for r in self.bp_tree.get_children():
            self.bp_tree.delete(r)
        for idx, bp in enumerate(self.byproducts, 1):
            total = bp.get("quantity", 0) * bp.get("unit_cost", 0)
            uom_name = "-"
            for k, v in self._uom_map.items():
                if v == bp.get("uom_id"):
                    uom_name = k.split(" - ")[0]
                    break
            self.bp_tree.insert("", "end", iid=str(idx), values=(
                idx,
                bp.get("product_label", ""),
                _fmt_num(bp.get("quantity", 0)),
                uom_name,
                _fmt_num(bp.get("unit_cost", 0)),
                _fmt_num(total),
            ))

    def _add_byproduct(self):
        if not self.bom_id:
            messagebox.showinfo("تنبيه",
                "احفظ BOM أولاً قبل إضافة منتجات ثانوية",
                parent=self)
            return
        ByproductDialog(self, self.company_id, self.bom_id,
                        on_save=self._reload_byproducts)

    def _edit_byproduct(self):
        sel = self.bp_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.byproducts):
            bp = self.byproducts[idx]
            ByproductDialog(self, self.company_id, self.bom_id,
                            on_save=self._reload_byproducts,
                            bp_id=bp["id"])

    def _delete_byproduct(self):
        sel = self.bp_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if not (0 <= idx < len(self.byproducts)):
            return
        bp = self.byproducts[idx]
        if not messagebox.askyesno("تأكيد", "حذف المنتج الثانوي؟", parent=self):
            return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("DELETE FROM bom_byproducts WHERE id=?", (bp["id"],))
            conn.commit(); conn.close()
            self._reload_byproducts()
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self)

    def _reload_byproducts(self):
        if not self.bom_id:
            self.byproducts = []
            self._render_byproducts()
            return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT bp.*, i.code AS item_code, i.name AS item_name
                FROM bom_byproducts bp
                LEFT JOIN items i ON bp.product_id = i.id
                WHERE bp.bom_id=?
                ORDER BY bp.sequence, bp.id
            """, (self.bom_id,))
            self.byproducts = []
            for row in cur.fetchall():
                self.byproducts.append({
                    "id": row["id"],
                    "product_id": row["product_id"],
                    "product_label": "{} - {}".format(
                        row["item_code"] or "", row["item_name"] or ""),
                    "quantity": float(row["quantity"] or 0),
                    "uom_id": row["uom_id"],
                    "unit_cost": float(row["unit_cost"] or 0),
                    "sequence": row["sequence"] or 10,
                    "notes": row["notes"] or "",
                })
            conn.close()
            self._render_byproducts()
        except Exception as e:
            messagebox.showerror("خطأ", "تعذر تحميل Byproducts: " + str(e), parent=self)
    def _on_product_change(self):
        pid = self.product_combo.get_selected_id()
        if not pid:
            return
        for label, info in self._prod_map.items():
            if info["id"] == pid:
                if not self.name_var.get():
                    self.name_var.set("BOM - {}".format(info["name"]))
                if info.get("uom_id"):
                    for k, v in self._uom_map.items():
                        if v == info["uom_id"]:
                            self.uom_var.set(k)
                            break
                break

    def _load(self, bid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM bom WHERE id=?", (bid,))
        b = cur.fetchone()
        if not b:
            self.destroy()
            return

        self.code_var.set(b["code"] or "")
        self.name_var.set(b["name"] or "")
        self.qty_var.set(str(b["quantity"] or 1))
        self.type_var.set(b["bom_type"] or "normal")
        self.active_var.set(int(b["is_active"] or 1))

        for label, info in self._prod_map.items():
            if info["id"] == b["product_id"]:
                self.product_combo.set(label)
                break
        for k, v in self._uom_map.items():
            if v == b["uom_id"]:
                self.uom_var.set(k)
                break
        for k, v in self._wc_map.items():
            if v == b["workcenter_id"]:
                self.wc_var.set(k)
                break
        for k, v in self._floor_map.items():
            if v == b["production_floor_id"]:
                self.floor_var.set(k)
                break
        for k, v in self._wh_map.items():
            if v == b["warehouse_id"]:
                self.wh_var.set(k)
                break

        cur.execute("""
            SELECT bc.*, i.code AS item_code, i.name AS item_name
            FROM bom_components bc
            JOIN items i ON bc.component_id = i.id
            WHERE bc.bom_id=? ORDER BY bc.sequence
        """, (bid,))
        self.components = []
        for row in cur.fetchall():
            self.components.append({
                "component_id": row["component_id"],
                "component_label": "{} - {}".format(row["item_code"], row["item_name"]),
                "quantity": float(row["quantity"] or 0),
                "uom_id": row["uom_id"],
                "unit_cost": float(row["unit_cost"] or 0),
                "scrap_percent": float(row["scrap_percent"] or 0),
                "sequence": row["sequence"] or 10,
                "notes": row["notes"] or "",
            })

        cur.execute("""
            SELECT bo.*, wc.name AS wc_name
            FROM bom_operations bo
            LEFT JOIN workcenters wc ON bo.workcenter_id = wc.id
            WHERE bo.bom_id=? ORDER BY bo.sequence
        """, (bid,))
        self.operations = []
        for row in cur.fetchall():
            self.operations.append({
                "name": row["name"] or "",
                "workcenter_id": row["workcenter_id"],
                "workcenter_label": row["wc_name"] or "",
                "duration_minutes": float(row["duration_minutes"] or 0),
                "cost_per_hour": float(row["cost_per_hour"] or 0),
                "sequence": row["sequence"] or 10,
                "notes": row["notes"] or "",
            })

        self._render_components()
        self._render_operations()
        # fix11: load byproducts
        cur.execute("""
            SELECT bp.*, i.code AS item_code, i.name AS item_name
            FROM bom_byproducts bp
            LEFT JOIN items i ON bp.product_id = i.id
            WHERE bp.bom_id=?
            ORDER BY bp.sequence, bp.id
        """, (bid,))
        self.byproducts = []
        for row in cur.fetchall():
            self.byproducts.append({
                "id": row["id"],
                "product_id": row["product_id"],
                "product_label": "{} - {}".format(
                    row["item_code"] or "", row["item_name"] or ""),
                "quantity": float(row["quantity"] or 0),
                "uom_id": row["uom_id"],
                "unit_cost": float(row["unit_cost"] or 0),
                "sequence": row["sequence"] or 10,
                "notes": row["notes"] or "",
            })
        self._render_byproducts()
        conn.close()

    def _render_components(self):
        for r in self.comp_tree.get_children():
            self.comp_tree.delete(r)
        for idx, comp in enumerate(self.components, 1):
            total = comp["quantity"] * comp["unit_cost"]
            uom_name = "-"
            for k, v in self._uom_map.items():
                if v == comp.get("uom_id"):
                    uom_name = k.split(" - ")[0]
                    break
            self.comp_tree.insert("", "end", iid=str(idx), values=(
                idx, comp["component_label"],
                _fmt_num(comp["quantity"]),
                uom_name,
                _fmt_num(comp["unit_cost"]),
                _fmt_num(total),
                "{:.2f}%".format(comp.get("scrap_percent", 0)),
            ))

    def _render_operations(self):
        for r in self.op_tree.get_children():
            self.op_tree.delete(r)
        for idx, op in enumerate(self.operations, 1):
            total = (op["duration_minutes"] / 60.0) * op["cost_per_hour"]
            self.op_tree.insert("", "end", iid=str(idx), values=(
                idx, op["name"],
                op["workcenter_label"] or "-",
                _fmt_num(op["duration_minutes"]),
                _fmt_num(op["cost_per_hour"]),
                _fmt_num(total),
            ))

    def _add_component(self):
        BomComponentDialog(self, self._item_map, self._uom_map, self._on_component_saved)

    def _edit_component(self):
        sel = self.comp_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.components):
            BomComponentDialog(self, self._item_map, self._uom_map,
                               self._on_component_saved,
                               edit_index=idx, initial=self.components[idx])

    def _on_component_saved(self, data, edit_index=None):
        if edit_index is not None:
            self.components[edit_index] = data
        else:
            self.components.append(data)
        self._render_components()

    def _delete_component(self):
        sel = self.comp_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف المكون؟", parent=self):
            del self.components[idx]
            self._render_components()

    def _add_operation(self):
        BomOperationDialog(self, self._wc_map, self._on_operation_saved)

    def _edit_operation(self):
        sel = self.op_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.operations):
            BomOperationDialog(self, self._wc_map, self._on_operation_saved,
                               edit_index=idx, initial=self.operations[idx])

    def _on_operation_saved(self, data, edit_index=None):
        if edit_index is not None:
            self.operations[edit_index] = data
        else:
            self.operations.append(data)
        self._render_operations()

    def _delete_operation(self):
        sel = self.op_tree.selection()
        if not sel:
            return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف العملية؟", parent=self):
            del self.operations[idx]
            self._render_operations()

    def _save(self):
        if getattr(self, "read_only", False):
            messagebox.showwarning("تنبيه", "أمر الإنتاج في وضع القراءة فقط.", parent=self)
            return
        # ─── VALIDATION (fix06) ───
        _code_v = (self.code_var.get() or "").strip()
        _qty_v = _safe_float(self.qty_var.get(), 1.0)
        _pid_v = self.product_combo.get_selected_id()
        if not _code_v:
            messagebox.showerror("تنبيه", "كود BOM مطلوب", parent=self)
            return
        if not _pid_v:
            messagebox.showerror("تنبيه", "اختر المنتج", parent=self)
            return
        if _qty_v <= 0:
            messagebox.showerror("تنبيه", "الكمية يجب أن تكون > 0", parent=self)
            return
        _conn_v = get_conn(); _cur_v = _conn_v.cursor()
        try:
            if self.bom_id:
                _cur_v.execute("SELECT id FROM bom WHERE company_id=? AND code=? AND id != ? AND is_deleted=0",
                               (self.company_id, _code_v, self.bom_id))
            else:
                _cur_v.execute("SELECT id FROM bom WHERE company_id=? AND code=? AND is_deleted=0",
                               (self.company_id, _code_v))
            _dup_v = _cur_v.fetchone()
            if _dup_v:
                messagebox.showerror("تنبيه",
                    "كود BOM \"" + _code_v + "\" مستخدم بالفعل (ID=" + str(_dup_v["id"]) + ")",
                    parent=self)
                _conn_v.close()
                return
            if self.active_var.get():
                if self.bom_id:
                    _cur_v.execute("SELECT id, code FROM bom WHERE company_id=? AND product_id=? AND is_active=1 AND is_deleted=0 AND id != ?",
                                   (self.company_id, _pid_v, self.bom_id))
                else:
                    _cur_v.execute("SELECT id, code FROM bom WHERE company_id=? AND product_id=? AND is_active=1 AND is_deleted=0",
                                   (self.company_id, _pid_v))
                _active_v = _cur_v.fetchone()
                if _active_v:
                    messagebox.showerror("تنبيه",
                        "يوجد BOM نشط آخر لنفس المنتج: " + (_active_v["code"] or "")
                        + " (ID=" + str(_active_v["id"]) + "). BOM واحد فقط يمكن أن يكون نشطاً لكل منتج.",
                        parent=self)
                    _conn_v.close()
                    return
        finally:
            _conn_v.close()
        # ─── END VALIDATION ───
        pid = self.product_combo.get_selected_id()
        if not pid:
            messagebox.showwarning("تنبيه", "اختر المنتج", parent=self)
            return
        qty = _safe_float(self.qty_var.get(), 1.0)
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية > 0", parent=self)
            return

        uom_id = self._uom_map.get(self.uom_var.get())
        wc_id = self._wc_map.get(self.wc_var.get())
        floor_id = self._floor_map.get(self.floor_var.get())
        wh_id = self._wh_map.get(self.wh_var.get())

        conn = get_conn()
        cur = conn.cursor()
        try:
            if self.bom_id:
                cur.execute("""
                    UPDATE bom SET
                        name=?, product_id=?, quantity=?, uom_id=?, bom_type=?,
                        workcenter_id=?, production_floor_id=?, warehouse_id=?,
                        is_active=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                """, (
                    self.name_var.get() or None, pid, qty, uom_id,
                    self.type_var.get(), wc_id, floor_id, wh_id,
                    self.active_var.get(), self.bom_id,
                ))
                bid = self.bom_id
                cur.execute("DELETE FROM bom_components WHERE bom_id=?", (bid,))
                cur.execute("DELETE FROM bom_operations WHERE bom_id=?", (bid,))
            else:
                print(f"[DEBUG BOM INSERT] company={self.company_id}, product_id={pid} (type={type(pid).__name__}), code={self.code_var.get()}")
                # Verify product_id exists in items table
                cur.execute("SELECT id FROM items WHERE id=?", (pid,))
                if not cur.fetchone():
                    raise Exception(f"FK Error: Product ID {pid} not found in items table!")
                cur.execute("""
                    INSERT INTO bom
                    (company_id, product_id, code, name, quantity, uom_id, bom_type,
                     workcenter_id, production_floor_id, warehouse_id, is_active)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    self.company_id, pid, self.code_var.get(),
                    self.name_var.get() or None, qty, uom_id,
                    self.type_var.get(), wc_id, floor_id, wh_id,
                    self.active_var.get(),
                ))
                bid = cur.lastrowid

            for idx, c_ in enumerate(self.components, 1):
                cur.execute("""
                    INSERT INTO bom_components
                    (bom_id, component_id, quantity, uom_id, unit_cost,
                     scrap_percent, sequence, notes)
                    VALUES (?,?,?,?,?,?,?,?)
                """, (
                    bid, c_["component_id"], c_["quantity"],
                    c_.get("uom_id"), c_.get("unit_cost", 0),
                    c_.get("scrap_percent", 0),
                    c_.get("sequence", 10), c_.get("notes"),
                ))

            for idx, o in enumerate(self.operations, 1):
                total = (o["duration_minutes"] / 60.0) * o["cost_per_hour"]
                cur.execute("""
                    INSERT INTO bom_operations
                    (bom_id, sequence, name, workcenter_id,
                     duration_minutes, cost_per_hour, total_cost, notes)
                    VALUES (?,?,?,?,?,?,?,?)
                """, (
                    bid, o.get("sequence", 10), o["name"],
                    o.get("workcenter_id"),
                    o["duration_minutes"], o["cost_per_hour"],
                    total, o.get("notes"),
                ))

            conn.commit()
            conn.close()
            messagebox.showinfo("تم", "تم حفظ BOM", parent=self)
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


class BomComponentDialog(tk.Toplevel):
    def __init__(self, parent, item_map, uom_map, on_save,
                 edit_index=None, initial=None):
        super().__init__(parent)
        self.item_map = item_map
        self.uom_map = uom_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        setup_dynamic_window(
            self,
            "مكون BOM" if edit_index is None else "تعديل مكون",
            650, 500,
        )
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="المكون *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=45)
        self.item_combo.set_items([
            (info["id"], label) for label, info in self.item_map.items()
        ])
        self.item_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("quantity", 1)))
        tk.Entry(f, textvariable=self.qty_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.uom_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.uom_var,
                     values=list(self.uom_map.keys()),
                     state="readonly", width=35).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تكلفة الوحدة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value=str(self.initial.get("unit_cost", 0)))
        tk.Entry(f, textvariable=self.cost_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="هالك %:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.scrap_var = tk.StringVar(value=str(self.initial.get("scrap_percent", 0)))
        tk.Entry(f, textvariable=self.scrap_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التسلسل:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.seq_var = tk.StringVar(value=str(self.initial.get("sequence", 10)))
        tk.Entry(f, textvariable=self.seq_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(
            row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=45, height=2)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        if self.initial.get("notes"):
            self.notes_text.insert("1.0", self.initial["notes"])
        r += 1

        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=2, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        if self.initial.get("component_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["component_id"]:
                    self.item_combo.set(label)
                    break
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]:
                    self.uom_var.set(k)
                    break

    def _on_item_change(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            return
        for label, info in self.item_map.items():
            if info["id"] == iid:
                if not self.cost_var.get() or self.cost_var.get() == "0":
                    self.cost_var.set(str(info.get("cost", 0)))
                if not self.uom_var.get() and info.get("uom_id"):
                    for k, v in self.uom_map.items():
                        if v == info["uom_id"]:
                            self.uom_var.set(k)
                            break
                break

    def _save(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            messagebox.showwarning("تنبيه", "اختر المكون", parent=self)
            return
        qty = _safe_float(self.qty_var.get())
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية > 0", parent=self)
            return

        label = ""
        for lbl, info in self.item_map.items():
            if info["id"] == iid:
                label = lbl
                break

        data = {
            "component_id": iid,
            "component_label": label,
            "quantity": qty,
            "uom_id": self.uom_map.get(self.uom_var.get()),
            "unit_cost": _safe_float(self.cost_var.get()),
            "scrap_percent": _safe_float(self.scrap_var.get()),
            "sequence": int(_safe_float(self.seq_var.get(), 10)),
            "notes": self.notes_text.get("1.0", "end").strip(),
        }
        self.on_save(data, self.edit_index)
        self.destroy()


class BomOperationDialog(tk.Toplevel):
    def __init__(self, parent, wc_map, on_save, edit_index=None, initial=None):
        super().__init__(parent)
        self.wc_map = wc_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        setup_dynamic_window(
            self,
            "عملية BOM" if edit_index is None else "تعديل عملية",
            650, 450,
        )
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="اسم العملية *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar(value=self.initial.get("name", ""))
        tk.Entry(f, textvariable=self.name_var, width=40).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="خط الإنتاج:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.wc_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.wc_var,
                     values=[""] + list(self.wc_map.keys()),
                     state="readonly", width=38).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المدة (دقيقة):", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.dur_var = tk.StringVar(value=str(self.initial.get("duration_minutes", 0)))
        tk.Entry(f, textvariable=self.dur_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تكلفة/ساعة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value=str(self.initial.get("cost_per_hour", 0)))
        tk.Entry(f, textvariable=self.cost_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التسلسل:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.seq_var = tk.StringVar(value=str(self.initial.get("sequence", 10)))
        tk.Entry(f, textvariable=self.seq_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(
            row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=45, height=2)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        if self.initial.get("notes"):
            self.notes_text.insert("1.0", self.initial["notes"])
        r += 1

        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=2, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        if self.initial.get("workcenter_label"):
            self.wc_var.set(self.initial["workcenter_label"])

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "اسم العملية مطلوب", parent=self)
            return

        data = {
            "name": name,
            "workcenter_id": self.wc_map.get(self.wc_var.get()),
            "workcenter_label": self.wc_var.get(),
            "duration_minutes": _safe_float(self.dur_var.get()),
            "cost_per_hour": _safe_float(self.cost_var.get()),
            "sequence": int(_safe_float(self.seq_var.get(), 10)),
            "notes": self.notes_text.get("1.0", "end").strip(),
        }
        self.on_save(data, self.edit_index)
        self.destroy()


# ⏸️ نهاية الجزء 1
# ══════════════════════════════════════════════════════════════
# TAB 3: PRODUCTION ORDERS
# ══════════════════════════════════════════════════════════════
class ProductionOrdersTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        c = get_colors()
        screen = build_standard_screen(
            self.parent, "📝 أوامر الإنتاج",
            self._refresh,
            add_cb=self._add,
            edit_cb=self._edit,
            delete_cb=self._delete,
            print_cb=None,
            post_cb=None,
            search_cb=None,
            extra_buttons=[
                ("✅ تأكيد", self._confirm, "info"),
                ("▶️ بدء التنفيذ", self._start, "primary"),
                ("🏁 إنهاء", self._finish, "success"),
                ("⏱️ تسجيل وقت العمل", self._log_time, "warning"),
                ("🗑️ تسجيل هالك", self._log_scrap, "danger"),
                ("🔢 تتبع Lot/Serial", self._track_lots, "primary"),
                ("🔀 تقسيم أمر", self._split_order, "warning"),
            ],
        )
        self.status_label = screen["status_label"]

        cols = (
            "ID",
            "رقم الأمر",
            "التاريخ",
            "المنتج",
            "الكمية",
            "صالة الإنتاج",
            "خط الإنتاج",
            "الحالة",
            "الإنهاء",
            "الجودة",
            "المنتج (مكتمل)",
            "التكلفة الكلية",
        )
        widths = [50, 110, 100, 200, 80, 120, 120, 90, 100, 80, 110, 110]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")
        add_h_scrollbar_to_tree(self.tree, screen["tree_frame"], "#f0f0f0")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT po.id, po.order_no, po.order_date, po.quantity,
                   po.status, po.total_cost, po.qty_produced, po.actual_end_date, po.quality_status,
                   i.code AS product_code, i.name AS product_name,
                   wc.name AS wc_name, wh.name AS floor_name
            FROM production_orders po
            LEFT JOIN items i ON po.product_id = i.id
            LEFT JOIN workcenters wc ON po.workcenter_id = wc.id
            LEFT JOIN warehouses wh ON po.production_floor_id = wh.id
            WHERE po.company_id=? AND po.is_deleted=0
            ORDER BY po.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            product_label = "{} - {}".format(
                row["product_code"] or "", row["product_name"] or "")
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["order_no"] or "", row["order_date"] or "",
                product_label, _fmt_num(row["quantity"]),
                row["floor_name"] or "-",
                row["wc_name"] or "-",
                ORDER_STATUS_LABELS.get(row["status"], row["status"]),
                (row["actual_end_date"] or "-"),
                (row["quality_status"] or "pending"),
                _fmt_num(row["qty_produced"]),
                _fmt_num(row["total_cost"]),
            ))

        if self.status_label:
            self.status_label.config(text="إجمالي: {} أمر إنتاج".format(len(self._all_rows)))

    def _sel(self):
        if not self.tree:
            return None
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _add(self):
        ProductionOrderDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM production_orders WHERE id=?", (iid,))
        row = cur.fetchone(); conn.close()
        is_locked = row and row["status"] in ("in_progress", "completed", "cancelled")
        ProductionOrderDialog(self.app, self.company_id, self._refresh, order_id=iid, read_only=is_locked)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno("تأكيد", "حذف أمر الإنتاج؟ (حذف منطقي)", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE production_orders SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _update_status(self, new_status, title):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno(
                "تأكيد", "هل أنت متأكد من {} أمر الإنتاج؟".format(title),
                parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("UPDATE production_orders SET status=? WHERE id=?",
                        (new_status, iid))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _log_time(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر أمر إنتاج أولاً", parent=self.app)
            return
            
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM production_order_operations WHERE order_id=?", (iid,))
        ops = cur.fetchall()
        conn.close()
        
        if not ops:
            messagebox.showwarning("تنبيه", "لا توجد عمليات مسجلة لهذا الأمر.\nيرجى تعديل الأمر وإضافة عمليات أولاً.", parent=self.app)
            return
            
        # Select operation dialog
        dlg = tk.Toplevel(self.app)
        dlg.title("تسجيل وقت العمل")
        dlg.geometry("350x200")
        dlg.transient(self.app)
        dlg.grab_set()
        c = get_colors()
        dlg.configure(bg=c["bg"])
        
        tk.Label(dlg, text="اختر العملية لتسجيل الوقت:", bg=c["bg"], font=("Arial", 11, "bold")).pack(pady=15)
        op_var = tk.StringVar(value=ops[0]["name"])
        cb = ttk.Combobox(dlg, textvariable=op_var, values=[o["name"] for o in ops], state="readonly", width=30)
        cb.pack(pady=5)
        
        def _go():
            op_id = next(o["id"] for o in ops if o["name"] == op_var.get())
            dlg.destroy()
            from modules.production_timesheets import TimesheetDialog
            TimesheetDialog(self.app, self.company_id, op_id, self._refresh)
            
        make_button(dlg, "بدء التسجيل", _go, "success", 15).pack(pady=20)


    def _log_scrap(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر أمر إنتاج أولاً", parent=self.app)
            return
        try:
            from modules.production_scrap import ScrapDialog
        except ImportError:
            messagebox.showerror("خطأ", "ملف production_scrap.py غير موجود", parent=self.app)
            return
        ScrapDialog(self.app, self.company_id, order_id=iid, on_save=self._refresh)

    def _track_lots(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر أمر إنتاج أولاً", parent=self.app)
            return
        self._show_lot_tracking(iid)


    def _split_order(self):
        iid = self._sel()
        if not iid:
            messagebox.showinfo("تنبيه", "اختر أمر إنتاج أولاً", parent=self.app)
            return
        try:
            from modules.production_backorder import SplitOrderDialog
        except ImportError:
            messagebox.showerror("خطأ", "ملف production_backorder.py غير موجود", parent=self.app)
            return
        SplitOrderDialog(self.app, self.company_id, iid, on_save=self._refresh)
    def _show_lot_tracking(self, order_id):
        c = get_colors()
        dlg = tk.Toplevel(self.app)
        dlg.title("تتبع Lot/Serial")
        dlg.geometry("950x650")
        dlg.transient(self.app)
        dlg.configure(bg=c["bg"])
        try: dlg.grab_set()
        except Exception: pass
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT order_no FROM production_orders WHERE id=?", (order_id,))
        r = cur.fetchone()
        order_no = r["order_no"] if r else str(order_id)
        conn.close()
        tk.Label(dlg, text=f"أمر: {order_no}", bg=c["bg"],
                 font=("Arial", 12, "bold"), fg=c["primary"]).pack(pady=10)
        nb = ttk.Notebook(dlg); nb.pack(fill="both", expand=True, padx=10, pady=10)
        f1 = tk.Frame(nb, bg=c["bg"]); nb.add(f1, text="📥 مكوّنات مستهلكة")
        t1 = make_tree(f1, ("ID", "الصنف", "Lot", "Serial", "الكمية", "التاريخ"),
                       [50, 250, 120, 120, 80, 130], 16)
        t1.pack(fill="both", expand=True, padx=5, pady=5)
        f2 = tk.Frame(nb, bg=c["bg"]); nb.add(f2, text="📤 منتجات تامة")
        t2 = make_tree(f2, ("ID", "الصنف", "Lot", "Serial", "الكمية", "التاريخ"),
                       [50, 250, 120, 120, 80, 130], 16)
        t2.pack(fill="both", expand=True, padx=5, pady=5)
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT plc.id, plc.quantity, plc.consumed_at,
                       i.code, i.name, ls.lot_no, ls.serial_no
                FROM production_lot_consumption plc
                LEFT JOIN items i ON plc.item_id=i.id
                LEFT JOIN stock_lot_serials ls ON plc.lot_serial_id=ls.id
                WHERE plc.order_id=? ORDER BY plc.id
            """, (order_id,))
            for row in cur.fetchall():
                t1.insert("", "end", values=(row["id"],
                    f'{row["code"] or ""} - {row["name"] or ""}',
                    row["lot_no"] or "-", row["serial_no"] or "-",
                    _fmt_num(row["quantity"]),
                    (row["consumed_at"] or "")[:19]))
            cur.execute("""
                SELECT plo.id, plo.quantity, plo.created_at,
                       i.code, i.name, ls.lot_no, ls.serial_no
                FROM production_lot_output plo
                LEFT JOIN items i ON plo.item_id=i.id
                LEFT JOIN stock_lot_serials ls ON plo.lot_serial_id=ls.id
                WHERE plo.order_id=? ORDER BY plo.id
            """, (order_id,))
            for row in cur.fetchall():
                t2.insert("", "end", values=(row["id"],
                    f'{row["code"] or ""} - {row["name"] or ""}',
                    row["lot_no"] or "-", row["serial_no"] or "-",
                    _fmt_num(row["quantity"]),
                    (row["created_at"] or "")[:19]))
            conn.close()
        except Exception:
            import traceback; traceback.print_exc()
        make_button(dlg, "❌ إغلاق", dlg.destroy, "danger", 14).pack(pady=10)
    def _confirm(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno(
                "تأكيد", "هل أنت متأكد من تأكيد أمر الإنتاج؟",
                parent=self.app):
            return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("UPDATE production_orders SET status=? WHERE id=?",
                        ("confirmed", iid))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
            return
        finally:
            conn.close()
        # Auto-generate QC checks from QCPs (Odoo 17-style)
        try:
            from modules.production_quality import generate_checks_for_order
            n = generate_checks_for_order(iid, self.company_id, "order_confirm")
            if n > 0:
                messagebox.showinfo("QC",
                    f"تم إنشاء {n} فحص جودة تلقائياً من QCPs.",
                    parent=self.app)
        except Exception:
            pass
        self._refresh()
    def _start(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno(
                "تأكيد", "هل أنت متأكد من بدء تنفيذ أمر الإنتاج؟",
                parent=self.app):
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE production_orders
                SET status = 'in_progress',
                    actual_start_date = COALESCE(actual_start_date, ?),
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (now_str, iid))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
            return
        finally:
            conn.close()
        self._refresh()
    def _finish(self):
        iid = self._sel()
        if not iid:
            return
        if not messagebox.askyesno(
                "تأكيد", "هل أنت متأكد من إنهاء أمر الإنتاج؟",
                parent=self.app):
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE production_orders
                SET status = 'completed',
                    actual_end_date = COALESCE(actual_end_date, ?),
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (now_str, iid))
            # Sync qty_produced if it lags behind quantity
            cur.execute("""
                UPDATE production_orders
                SET qty_produced = COALESCE(NULLIF(qty_produced, 0), quantity)
                WHERE id = ? AND status = 'completed'
            """, (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
            return
        finally:
            conn.close()
        # Recompute order quality status
        try:
            from modules.production_quality import recompute_order_quality_status
            recompute_order_quality_status(iid, self.company_id)
        except Exception:
            pass
        # fix10: prompt for backorder if qty_produced < quantity
        try:
            _conn = get_conn(); _cur = _conn.cursor()
            _cur.execute("SELECT quantity, COALESCE(qty_produced,0) AS qp FROM production_orders WHERE id=?", (iid,))
            _row = _cur.fetchone()
            _conn.close()
            if _row and _row["qp"] < _row["quantity"] - 0.01:
                from modules.production_backorder import BackorderDialog
                BackorderDialog(self.app, self.company_id, iid, on_save=self._refresh)
        except Exception:
            import traceback; traceback.print_exc()

        self._refresh()
class ProductionOrderDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, order_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.order_id = order_id
        self.read_only = read_only
        self.lines = []
        self.operations = []
        self._prod_map = {}
        self._uom_map = {}
        self._bom_map = {}
        self._wc_map = {}
        self._floor_map = {}
        self._wh_map = {}
        self._item_map = {}

        self._load_lookups()

        c = get_colors()
        setup_dynamic_window(self, "مراجعة أمر إنتاج" if self.read_only else ("تعديل أمر إنتاج" if order_id else "أمر إنتاج جديد"), 1250, 900)
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        if order_id:
            self._load(order_id)
        else:
            try:
                self.order_no_var.set(generate_code_safe("production_orders", "PO-", self.company_id, pad=4))
            except Exception:
                self.order_no_var.set("PO-{}".format(datetime.now().strftime("%H%M%S")))

        if self.read_only:
            self._disable_inputs()
            self.after(150, lambda: messagebox.showwarning("تنبيه", "أمر الإنتاج مغلق — سيتم فتحه للقراءة فقط.", parent=self))

    def _disable_inputs(self):
        def _rec(w):
            try:
                cls = w.winfo_class()
                if cls in ("Entry", "TEntry", "Text"):
                    w.configure(state="disabled", bg="#f0f0f0")
                elif cls == "TCombobox":
                    w.configure(state="disabled")
                elif cls == "Button":
                    txt = str(w.cget("text"))
                    if any(k in txt for k in ["حفظ", "ترحيل", "إضافة", "تعديل", "حذف", "💾", "✅", "➕", "✏️", "🗑️"]):
                        w.configure(state="disabled", bg="#CCCCCC", fg="#666666")
            except Exception: pass
            for ch in w.winfo_children(): _rec(ch)
        _rec(self)

    def _load_lookups(self):
        self._prod_map = _get_manufactured_items(self.company_id, only_manufactured=True)
        self._uom_map = _get_uoms(self.company_id)
        self._wc_map = _get_workcenters(self.company_id)
        self._floor_map = _get_production_floors(self.company_id)
        self._wh_map = _get_warehouses(self.company_id, exclude_floor=True)
        self._item_map = _get_all_items(self.company_id)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT b.id, b.code, i.name AS prod_name FROM bom b LEFT JOIN items i ON b.product_id = i.id WHERE b.company_id=? AND b.is_deleted=0 AND b.is_active=1 ORDER BY b.code", (self.company_id,))
        self._bom_map = {"{} - {}".format(r["code"], r["prod_name"] or ""): r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        header = tk.Frame(self, bg=c["bg"]); header.pack(fill="x", padx=15, pady=(15, 5)); r = 0
        tk.Label(header, text="رقم الأمر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.order_no_var = tk.StringVar(); tk.Entry(header, textvariable=self.order_no_var, width=18, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=4)
        tk.Label(header, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(header, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=4)
        tk.Label(header, text="المرجع (Origin):", bg=c["bg"]).grid(row=r, column=4, sticky="e", padx=5, pady=4)
        self.origin_var = tk.StringVar(); tk.Entry(header, textvariable=self.origin_var, width=20).grid(row=r, column=5, sticky="w", padx=5, pady=4); r += 1

        tk.Label(header, text="المنتج *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.product_combo = SearchableCombobox(header, width=45); self.product_combo.set_items([(info["id"], label) for label, info in self._prod_map.items()])
        self.product_combo.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=4); self.product_combo.bind("<<ComboboxSelected>>", lambda e: self._on_product_change())
        tk.Label(header, text="الكمية *:", bg=c["bg"]).grid(row=r, column=3, sticky="e", padx=5, pady=4)
        self.qty_var = tk.StringVar(value="1"); tk.Entry(header, textvariable=self.qty_var, width=15).grid(row=r, column=4, sticky="w", padx=5, pady=4)
        tk.Label(header, text="الوحدة:", bg=c["bg"]).grid(row=r, column=5, sticky="e", padx=5, pady=4)
        self.uom_var = tk.StringVar(); ttk.Combobox(header, textvariable=self.uom_var, values=list(self._uom_map.keys()), state="readonly", width=18).grid(row=r, column=6, sticky="w", padx=5, pady=4); r += 1

        tk.Label(header, text="BOM:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.bom_var = tk.StringVar()
        self.bom_combo = ttk.Combobox(header, textvariable=self.bom_var, values=[""] + list(self._bom_map.keys()), state="readonly", width=42)
        self.bom_combo.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        self.bom_combo.bind("<<ComboboxSelected>>", lambda e: self._on_bom_change())

        tk.Label(header, text="خط الإنتاج:", bg=c["bg"]).grid(row=r, column=3, sticky="e", padx=5, pady=4)
        self.wc_var = tk.StringVar(); ttk.Combobox(header, textvariable=self.wc_var, values=[""] + list(self._wc_map.keys()), state="readonly", width=30).grid(row=r, column=4, columnspan=3, sticky="w", padx=5, pady=4); r += 1

        tk.Label(header, text="صالة الإنتاج *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.floor_var = tk.StringVar(); ttk.Combobox(header, textvariable=self.floor_var, values=list(self._floor_map.keys()), state="readonly", width=42).grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        tk.Label(header, text="المخزن المستلم:", bg=c["bg"]).grid(row=r, column=3, sticky="e", padx=5, pady=4)
        self.wh_var = tk.StringVar(); ttk.Combobox(header, textvariable=self.wh_var, values=[""] + list(self._wh_map.keys()), state="readonly", width=30).grid(row=r, column=4, columnspan=3, sticky="w", padx=5, pady=4); r += 1

        tk.Label(header, text="بداية مخططة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.planned_start_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(header, textvariable=self.planned_start_var, width=15).grid(row=r, column=1, sticky="w", padx=5, pady=4)
        tk.Label(header, text="نهاية مخططة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.planned_end_var = tk.StringVar(); tk.Entry(header, textvariable=self.planned_end_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=4)
        tk.Label(header, text="بداية فعلية:", bg=c["bg"]).grid(row=r, column=4, sticky="e", padx=5, pady=4)
        self.actual_start_var = tk.StringVar(); tk.Entry(header, textvariable=self.actual_start_var, width=15).grid(row=r, column=5, sticky="w", padx=5, pady=4); r += 1

        tk.Label(header, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=4)
        self.notes_text = tk.Text(header, width=100, height=2); self.notes_text.grid(row=r, column=1, columnspan=6, sticky="w", padx=5, pady=4); r += 1

        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=15, pady=10)
        tab_lines = tk.Frame(nb, bg=c["bg"]); nb.add(tab_lines, text="🧩 المكونات المطلوبة"); self._build_lines_tab(tab_lines, c)
        tab_ops = tk.Frame(nb, bg=c["bg"]); nb.add(tab_ops, text="⚙️ العمليات"); self._build_ops_tab(tab_ops, c)

        totals = tk.Frame(self, bg=c["bg"], height=40); totals.pack(fill="x", padx=15, pady=(0, 10)); totals.pack_propagate(False)
        self.lbl_total_cost = tk.Label(totals, text="التكلفة الكلية: 0.00", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold"))
        self.lbl_total_cost.pack(side="right", padx=15)

    def _build_lines_tab(self, parent, c):
        tb = tk.Frame(parent, bg=c["bg"]); tb.pack(fill="x", pady=5, padx=5)
        make_button(tb, "➕ إضافة مكون", self._add_line, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12).pack(side="right", padx=3)
        cols = ("#", "المكون", "الكمية المطلوبة", "المصروفة", "المستهلكة", "تكلفة الوحدة", "الإجمالي")
        self.lines_tree = make_tree(parent, cols, [35, 240, 110, 90, 90, 100, 110], 12)
        self.lines_tree.pack(fill="both", expand=True, padx=5, pady=5, side="right"); self.lines_tree.bind("<Double-1>", lambda e: self._edit_line())

    def _build_ops_tab(self, parent, c):
        tb = tk.Frame(parent, bg=c["bg"]); tb.pack(fill="x", pady=5, padx=5)
        make_button(tb, "➕ إضافة عملية", self._add_op, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_op, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_op, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "⏱️ تسجيل وقت", self._log_time_op, "info", 14).pack(side="left", padx=3)
        make_button(tb, "📋 Timesheets", self._view_timesheets, "primary", 14).pack(side="left", padx=3)
        cols = ("#", "العملية", "خط الإنتاج", "المدة المخططة", "المدة الفعلية", "تكلفة/ساعة", "الإجمالي", "الحالة")
        self.ops_tree = make_tree(parent, cols, [35, 200, 150, 100, 100, 100, 100, 90], 12)
        self.ops_tree.pack(fill="both", expand=True, padx=5, pady=5, side="right"); self.ops_tree.bind("<Double-1>", lambda e: self._edit_op())

    def _on_product_change(self):
        pid = self.product_combo.get_selected_id()
        if not pid: return
        for label, info in self._prod_map.items():
            if info["id"] == pid:
                if info.get("uom_id"):
                    for k, v in self._uom_map.items():
                        if v == info["uom_id"]: self.uom_var.set(k); break
                break

    def _on_bom_change(self, event=None):
        # تأكد من أننا نقرأ قيمة الـ Combobox الصحيحة
        bid = self._bom_map.get(self.bom_var.get())
        if not bid: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT bc.*, i.code AS item_code, i.name AS item_name FROM bom_components bc JOIN items i ON bc.component_id = i.id WHERE bc.bom_id=? ORDER BY bc.sequence", (bid,))
        self.lines = []
        qty = _safe_float(self.qty_var.get(), 1.0)
        for row in cur.fetchall():
            self.lines.append({"component_id": row["component_id"], "component_label": "{} - {}".format(row["item_code"], row["item_name"]), "quantity_required": float(row["quantity"] or 0) * qty, "quantity_issued": 0, "quantity_consumed": 0, "uom_id": row["uom_id"], "unit_cost": float(row["unit_cost"] or 0), "warehouse_id": None, "sequence": row["sequence"] or 10, "notes": ""})

        cur.execute("SELECT bo.*, wc.name AS wc_name FROM bom_operations bo LEFT JOIN workcenters wc ON bo.workcenter_id = wc.id WHERE bo.bom_id=? ORDER BY bo.sequence", (bid,))
        self.operations = []
        for row in cur.fetchall():
            self.operations.append({"name": row["name"], "workcenter_id": row["workcenter_id"], "workcenter_label": row["wc_name"] or "", "duration_minutes": float(row["duration_minutes"] or 0) * qty, "actual_duration": 0, "cost_per_hour": float(row["cost_per_hour"] or 0), "status": "pending", "notes": ""})
        conn.close()
        self._render_lines(); self._render_ops(); self._update_totals()

    def _load(self, oid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM production_orders WHERE id=?", (oid,))
        o = cur.fetchone()
        if not o: conn.close(); self.destroy(); return

        self.order_no_var.set(o["order_no"] or ""); self.date_var.set(o["order_date"] or "")
        self.qty_var.set(str(o["quantity"] or 1)); self.origin_var.set(o["origin"] or "")
        self.planned_start_var.set(o["planned_start_date"] or ""); self.planned_end_var.set(o["planned_end_date"] or "")
        self.actual_start_var.set(o["actual_start_date"] or "")
        if o["notes"]: self.notes_text.insert("1.0", o["notes"])

        for label, info in self._prod_map.items():
            if info["id"] == o["product_id"]: self.product_combo.set(label); break
        for k, v in self._uom_map.items():
            if v == o["uom_id"]: self.uom_var.set(k); break
        for k, v in self._wc_map.items():
            if v == o["workcenter_id"]: self.wc_var.set(k); break
        for k, v in self._floor_map.items():
            if v == o["production_floor_id"]: self.floor_var.set(k); break
        for k, v in self._wh_map.items():
            if v == o["warehouse_id"]: self.wh_var.set(k); break
        for k, v in self._bom_map.items():
            if v == o["bom_id"]: self.bom_var.set(k); break

        cur.execute("SELECT pol.*, i.code AS item_code, i.name AS item_name FROM production_order_lines pol JOIN items i ON pol.component_id = i.id WHERE pol.order_id=? ORDER BY pol.sequence", (oid,))
        self.lines = []
        for row in cur.fetchall():
            self.lines.append({"component_id": row["component_id"], "component_label": "{} - {}".format(row["item_code"], row["item_name"]), "quantity_required": float(row["quantity_required"] or 0), "quantity_issued": float(row["quantity_issued"] or 0), "quantity_consumed": float(row["quantity_consumed"] or 0), "uom_id": row["uom_id"], "unit_cost": float(row["unit_cost"] or 0), "warehouse_id": row["warehouse_id"], "sequence": row["sequence"] or 10, "notes": row["notes"] or ""})

        cur.execute("SELECT poo.*, wc.name AS wc_name FROM production_order_operations poo LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id WHERE poo.order_id=? ORDER BY poo.sequence", (oid,))
        self.operations = []
        for row in cur.fetchall():
            self.operations.append({"id": row["id"], "name": row["name"], "workcenter_id": row["workcenter_id"], "workcenter_label": row["wc_name"] or "", "duration_minutes": float(row["duration_minutes"] or 0), "actual_duration": float(row["actual_duration"] or 0), "cost_per_hour": float(row["cost_per_hour"] or 0), "status": row["status"] or "pending", "notes": row["notes"] or ""})
        conn.close()
        self._render_lines(); self._render_ops(); self._update_totals()

    def _render_lines(self):
        for r in self.lines_tree.get_children(): self.lines_tree.delete(r)
        for idx, l in enumerate(self.lines, 1):
            total = l["quantity_required"] * l["unit_cost"]
            self.lines_tree.insert("", "end", iid=str(idx), values=(idx, l["component_label"], _fmt_num(l["quantity_required"]), _fmt_num(l["quantity_issued"]), _fmt_num(l["quantity_consumed"]), _fmt_num(l["unit_cost"]), _fmt_num(total)))

    def _render_ops(self):
        for r in self.ops_tree.get_children(): self.ops_tree.delete(r)
        for idx, o in enumerate(self.operations, 1):
            total = (o["duration_minutes"] / 60.0) * o["cost_per_hour"]
            self.ops_tree.insert("", "end", iid=str(idx), values=(idx, o["name"], o["workcenter_label"] or "-", _fmt_num(o["duration_minutes"]), _fmt_num(o["actual_duration"]), _fmt_num(o["cost_per_hour"]), _fmt_num(total), OPERATION_STATUS_LABELS.get(o["status"], o["status"])))

    def _update_totals(self):
        material = sum(l["quantity_required"] * l["unit_cost"] for l in self.lines)
        labor = 0.0; overhead = 0.0
        _wc_overhead = {}
        if self.operations:
            _wids = list({o["workcenter_id"] for o in self.operations if o.get("workcenter_id")})
            if _wids:
                _c = get_conn(); _cur = _c.cursor()
                _cur.execute("SELECT id, overhead_percent FROM workcenters WHERE id IN ({})".format(",".join("?" * len(_wids))), _wids)
                for _r in _cur.fetchall(): _wc_overhead[_r["id"]] = float(_r["overhead_percent"] or 0)
                _c.close()
        for o in self.operations:
            op_cost = (o["duration_minutes"] / 60.0) * o["cost_per_hour"]
            labor += op_cost
            overhead += op_cost * (_wc_overhead.get(o.get("workcenter_id"), 0.0) / 100.0)
        total = material + labor + overhead
        self.lbl_total_cost.config(text="التكلفة الكلية: {} (مواد: {} + عمالة: {} + Overhead: {})".format(_fmt_num(total), _fmt_num(material), _fmt_num(labor), _fmt_num(overhead)))

    def _add_line(self): ProductionOrderLineDialog(self, self._item_map, self._uom_map, self._on_line_saved)
    def _edit_line(self):
        sel = self.lines_tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines): ProductionOrderLineDialog(self, self._item_map, self._uom_map, self._on_line_saved, edit_index=idx, initial=self.lines[idx])
    def _on_line_saved(self, data, edit_index=None):
        if edit_index is not None: self.lines[edit_index] = data
        else: self.lines.append(data)
        self._render_lines(); self._update_totals()
    def _delete_line(self):
        sel = self.lines_tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف المكون؟", parent=self):
            del self.lines[idx]; self._render_lines(); self._update_totals()
    def _log_time_op(self):
        sel = self.ops_tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر عملية أولاً", parent=self)
        idx = int(sel[0]) - 1
        if not (0 <= idx < len(self.operations)): return
        op = self.operations[idx]; op_id = op.get("id")
        if not op_id: return messagebox.showwarning("تنبيه", "هذه العملية غير محفوظة في قاعدة البيانات.\nيرجى حفظ أمر الإنتاج أولاً قبل تسجيل الوقت.", parent=self)
        from modules.production_timesheets import TimesheetDialog
        TimesheetDialog(self, self.company_id, op_id, self._reload_operations_only)
    def _reload_operations_only(self):
        if not self.order_id: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT poo.*, wc.name AS wc_name FROM production_order_operations poo LEFT JOIN workcenters wc ON poo.workcenter_id = wc.id WHERE poo.order_id=? ORDER BY poo.sequence", (self.order_id,))
        self.operations = []
        for row in cur.fetchall(): self.operations.append({"id": row["id"], "name": row["name"], "workcenter_id": row["workcenter_id"], "workcenter_label": row["wc_name"] or "", "duration_minutes": float(row["duration_minutes"] or 0), "actual_duration": float(row["actual_duration"] or 0), "cost_per_hour": float(row["cost_per_hour"] or 0), "status": row["status"] or "pending", "notes": row["notes"] or ""})
        conn.close(); self._render_ops(); self._update_totals()
    def _view_timesheets(self):
        sel = self.ops_tree.selection()
        if not sel: return messagebox.showinfo("تنبيه", "اختر عملية أولاً", parent=self)
        idx = int(sel[0]) - 1
        if not (0 <= idx < len(self.operations)): return
        op = self.operations[idx]; op_id = op.get("id")
        if not op_id: return messagebox.showwarning("تنبيه", "احفظ أمر الإنتاج أولاً قبل عرض التسجيلات", parent=self)
        try:
            from modules.production_timesheets import TimesheetsListDialog
            TimesheetsListDialog(self, self.company_id, op_id, self._reload_operations_only)
        except Exception as e:
            import traceback; traceback.print_exc(); messagebox.showerror("خطأ", "تعذر فتح القائمة: " + str(e), parent=self)
    def _add_op(self): ProductionOrderOperationDialog(self, self._wc_map, self._on_op_saved)
    def _edit_op(self):
        sel = self.ops_tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.operations): ProductionOrderOperationDialog(self, self._wc_map, self._on_op_saved, edit_index=idx, initial=self.operations[idx])
    def _on_op_saved(self, data, edit_index=None):
        if edit_index is not None: self.operations[edit_index] = data
        else: self.operations.append(data)
        self._render_ops(); self._update_totals()
    def _delete_op(self):
        sel = self.ops_tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف العملية؟", parent=self): del self.operations[idx]; self._render_ops(); self._update_totals()

    def _save(self):
        if getattr(self, "read_only", False):
            messagebox.showwarning("تنبيه", "أمر الإنتاج في وضع القراءة فقط.", parent=self); return
        # ─── VALIDATION (fix06) ───
        _order_no_v = (self.order_no_var.get() or "").strip()
        _qty_v = _safe_float(self.qty_var.get(), 1.0)
        if not _order_no_v:
            messagebox.showerror("تنبيه", "رقم الأمر مطلوب", parent=self)
            return
        if _qty_v <= 0:
            messagebox.showerror("تنبيه", "الكمية يجب أن تكون > 0", parent=self)
            return
        _conn_v = get_conn(); _cur_v = _conn_v.cursor()
        try:
            if self.order_id:
                _cur_v.execute("SELECT id FROM production_orders WHERE company_id=? AND order_no=? AND id != ? AND is_deleted=0",
                               (self.company_id, _order_no_v, self.order_id))
            else:
                _cur_v.execute("SELECT id FROM production_orders WHERE company_id=? AND order_no=? AND is_deleted=0",
                               (self.company_id, _order_no_v))
            _dup_v = _cur_v.fetchone()
            if _dup_v:
                messagebox.showerror("تنبيه",
                    "رقم الأمر \"" + _order_no_v + "\" مستخدم بالفعل (ID=" + str(_dup_v["id"]) + ")",
                    parent=self)
                return
        finally:
            _conn_v.close()
        # ─── END VALIDATION ───
        pid = self.product_combo.get_selected_id()
        if not pid: messagebox.showwarning("تنبيه", "اختر المنتج", parent=self); return
        floor_id = self._floor_map.get(self.floor_var.get())
        if not floor_id: messagebox.showwarning("تنبيه", "صالة الإنتاج مطلوبة", parent=self); return
        qty = _safe_float(self.qty_var.get(), 1.0)
        if qty <= 0: messagebox.showwarning("تنبيه", "الكمية > 0", parent=self); return

        bom_id = self._bom_map.get(self.bom_var.get())
        wc_id = self._wc_map.get(self.wc_var.get())
        wh_id = self._wh_map.get(self.wh_var.get())
        uom_id = self._uom_map.get(self.uom_var.get())

        bom_quantities = {}
        if bom_id:
            _c = get_conn(); _cur = _c.cursor()
            _cur.execute("SELECT component_id, quantity FROM bom_components WHERE bom_id=?", (bom_id,))
            bom_quantities = {r["component_id"]: float(r["quantity"] or 0) for r in _cur.fetchall()}
            _c.close()

        for _line in self.lines:
            _cid = _line.get("component_id")
            if _cid in bom_quantities:
                if abs(_line.get("quantity_issued", 0)) < 0.01 and abs(_line.get("quantity_consumed", 0)) < 0.01:
                    _line["quantity_required"] = bom_quantities[_cid] * qty

        material_cost = sum(l["quantity_required"] * l["unit_cost"] for l in self.lines)
        labor_cost = sum((o["duration_minutes"] / 60.0) * o["cost_per_hour"] for o in self.operations)
        total_cost = material_cost + labor_cost

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.order_id:
                cur.execute("UPDATE production_orders SET order_date=?, product_id=?, bom_id=?, quantity=?, uom_id=?, warehouse_id=?, workcenter_id=?, production_floor_id=?, planned_start_date=?, planned_end_date=?, actual_start_date=?, material_cost=?, labor_cost=?, total_cost=?, notes=?, origin=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (self.date_var.get(), pid, bom_id, qty, uom_id, wh_id, wc_id, floor_id, self.planned_start_var.get() or None, self.planned_end_var.get() or None, self.actual_start_var.get() or None, material_cost, labor_cost, total_cost, self.notes_text.get("1.0", "end").strip() or None, self.origin_var.get() or None, self.order_id))
                oid = self.order_id
                cur.execute("DELETE FROM production_order_lines WHERE order_id=?", (oid,))
                cur.execute("DELETE FROM production_order_operations WHERE order_id=?", (oid,))
            else:
                print(f"DEBUG: pid={pid}, bom_id={bom_id}, uom_id={uom_id}, wh_id={wh_id}, wc_id={wc_id}, floor_id={floor_id}")
                cur.execute("INSERT INTO production_orders (company_id, order_no, order_date, product_id, bom_id, quantity, uom_id, warehouse_id, workcenter_id, production_floor_id, status, planned_start_date, planned_end_date, actual_start_date, material_cost, labor_cost, total_cost, notes, origin) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (self.company_id, self.order_no_var.get(), self.date_var.get(), pid, bom_id, qty, uom_id, wh_id, wc_id, floor_id, "draft", self.planned_start_var.get() or None, self.planned_end_var.get() or None, self.actual_start_var.get() or None, material_cost, labor_cost, total_cost, self.notes_text.get("1.0", "end").strip() or None, self.origin_var.get() or None))
                oid = cur.lastrowid

            for idx, l in enumerate(self.lines, 1):
                cur.execute("INSERT INTO production_order_lines (order_id, component_id, quantity_required, quantity_issued, quantity_consumed, uom_id, unit_cost, total_cost, warehouse_id, sequence, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (oid, l["component_id"], l["quantity_required"], l.get("quantity_issued", 0), l.get("quantity_consumed", 0), l.get("uom_id"), l["unit_cost"], l["quantity_required"] * l["unit_cost"], l.get("warehouse_id"), l.get("sequence", 10), l.get("notes")))
            for idx, o in enumerate(self.operations, 1):
                total = (o["duration_minutes"] / 60.0) * o["cost_per_hour"]
                cur.execute("INSERT INTO production_order_operations (order_id, sequence, name, workcenter_id, duration_minutes, actual_duration, cost_per_hour, total_cost, status, notes) VALUES (?,?,?,?,?,?,?,?,?,?)", (oid, o.get("sequence", 10), o["name"], o.get("workcenter_id"), o["duration_minutes"], o.get("actual_duration", 0), o["cost_per_hour"], total, o.get("status", "pending"), o.get("notes")))

            conn.commit(); conn.close()
            messagebox.showinfo("تم", "تم حفظ أمر الإنتاج", parent=self)
            self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


class ProductionOrderLineDialog(tk.Toplevel):
    def __init__(self, parent, item_map, uom_map, on_save,
                 edit_index=None, initial=None):
        super().__init__(parent)
        self.item_map = item_map
        self.uom_map = uom_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        setup_dynamic_window(
            self,
            "مكون أمر إنتاج" if edit_index is None else "تعديل مكون",
            650, 450,
        )
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="المكون *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=45)
        self.item_combo.set_items([
            (info["id"], label) for label, info in self.item_map.items()
        ])
        self.item_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        tk.Label(f, text="الكمية المطلوبة *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("quantity_required", 1)))
        tk.Entry(f, textvariable=self.qty_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.uom_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.uom_var,
                     values=list(self.uom_map.keys()),
                     state="readonly", width=35).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تكلفة الوحدة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value=str(self.initial.get("unit_cost", 0)))
        tk.Entry(f, textvariable=self.cost_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المستودع:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.wh_id_var = tk.StringVar(value=str(self.initial.get("warehouse_id") or ""))
        tk.Entry(f, textvariable=self.wh_id_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(
            row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=45, height=2)
        self.notes_text.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        if self.initial.get("notes"):
            self.notes_text.insert("1.0", self.initial["notes"])
        r += 1

        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=2, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        if self.initial.get("component_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["component_id"]:
                    self.item_combo.set(label)
                    break
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]:
                    self.uom_var.set(k)
                    break

    def _on_item_change(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            return
        for label, info in self.item_map.items():
            if info["id"] == iid:
                if not self.cost_var.get() or self.cost_var.get() == "0":
                    self.cost_var.set(str(info.get("cost", 0)))
                if not self.uom_var.get() and info.get("uom_id"):
                    for k, v in self.uom_map.items():
                        if v == info["uom_id"]:
                            self.uom_var.set(k)
                            break
                break

    def _save(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            messagebox.showwarning("تنبيه", "اختر المكون", parent=self)
            return
        qty = _safe_float(self.qty_var.get())
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية > 0", parent=self)
            return

        label = ""
        for lbl, info in self.item_map.items():
            if info["id"] == iid:
                label = lbl
                break

        data = {
            "component_id": iid,
            "component_label": label,
            "quantity_required": qty,
            "quantity_issued": self.initial.get("quantity_issued", 0),
            "quantity_consumed": self.initial.get("quantity_consumed", 0),
            "uom_id": self.uom_map.get(self.uom_var.get()),
            "unit_cost": _safe_float(self.cost_var.get()),
            "warehouse_id": int(self.wh_id_var.get()) if self.wh_id_var.get() else None,
            "sequence": self.initial.get("sequence", 10),
            "notes": self.notes_text.get("1.0", "end").strip(),
        }
        self.on_save(data, self.edit_index)
        self.destroy()


class ProductionOrderOperationDialog(tk.Toplevel):
    def __init__(self, parent, wc_map, on_save, edit_index=None, initial=None):
        super().__init__(parent)
        self.wc_map = wc_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        setup_dynamic_window(
            self,
            "عملية أمر إنتاج" if edit_index is None else "تعديل عملية",
            650, 500,
        )
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="اسم العملية *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.name_var = tk.StringVar(value=self.initial.get("name", ""))
        tk.Entry(f, textvariable=self.name_var, width=40).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="خط الإنتاج:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.wc_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.wc_var,
                     values=[""] + list(self.wc_map.keys()),
                     state="readonly", width=38).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المدة المخططة (دقيقة):", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.dur_var = tk.StringVar(value=str(self.initial.get("duration_minutes", 0)))
        tk.Entry(f, textvariable=self.dur_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المدة الفعلية:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.actual_var = tk.StringVar(value=str(self.initial.get("actual_duration", 0)))
        tk.Entry(f, textvariable=self.actual_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تكلفة/ساعة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value=str(self.initial.get("cost_per_hour", 0)))
        tk.Entry(f, textvariable=self.cost_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الحالة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.status_var = tk.StringVar(value=self.initial.get("status", "pending"))
        ttk.Combobox(f, textvariable=self.status_var,
                     values=list(OPERATION_STATUS_LABELS.keys()),
                     state="readonly", width=18).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=2, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        if self.initial.get("workcenter_label"):
            self.wc_var.set(self.initial["workcenter_label"])

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تنبيه", "اسم العملية مطلوب", parent=self)
            return
        data = {
            "name": name,
            "workcenter_id": self.wc_map.get(self.wc_var.get()),
            "workcenter_label": self.wc_var.get(),
            "duration_minutes": _safe_float(self.dur_var.get()),
            "actual_duration": _safe_float(self.actual_var.get()),
            "cost_per_hour": _safe_float(self.cost_var.get()),
            "status": self.status_var.get(),
            "sequence": self.initial.get("sequence", 10),
            "notes": self.initial.get("notes", ""),
        }
        self.on_save(data, self.edit_index)
        self.destroy()


# ══════════════════════════════════════════════════════════════
# TAB 4: COMPONENT ISSUES
# ══════════════════════════════════════════════════════════════
class ComponentIssuesTab:
    def _print(self):
        # [P07] Print Detailed Component Issues
        iid = self._sel()
        if not iid:
            return messagebox.showinfo("تنبيه", "اختر إذن صرف أولاً", parent=self.app)
        try:
            from printing.component_issue_pdf import preview_component_issue
            preview_component_issue(iid, self.company_id)
        except Exception as e:
            messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📤 صرف المكونات",
            self._refresh,
            add_cb=self._add,
            edit_cb=self._edit,
            delete_cb=self._delete,
            print_cb=self._print, # [P05]
            post_cb=self._post,
            search_cb=None,
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "رقم الإذن", "التاريخ", "أمر الإنتاج",
                "صالة الإنتاج", "التكلفة", "الحالة")
        widths = [50, 120, 100, 150, 180, 110, 90]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
            post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT ci.id, ci.issue_no, ci.issue_date, ci.total_cost, ci.status,
                   po.order_no, wh.name AS floor_name
            FROM production_component_issues ci
            LEFT JOIN production_orders po ON ci.order_id = po.id
            LEFT JOIN warehouses wh ON ci.warehouse_id = wh.id
            WHERE ci.company_id=? AND ci.is_deleted=0
            ORDER BY ci.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["issue_no"] or "", row["issue_date"] or "",
                row["order_no"] or "-", row["floor_name"] or "-",
                _fmt_num(row["total_cost"]),
                ISSUE_STATUS_LABELS.get(row["status"], row["status"]),
            ))

        if self.status_label:
            self.status_label.config(
                text="إجمالي: {} إذن صرف".format(len(self._all_rows)))

    def _sel(self):
        if not self.tree:
            return None
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM production_component_issues WHERE id=?", (iid,))
        r = cur.fetchone()
        conn.close()
        return r["status"] if r else None

    def _add(self):
        ComponentIssueDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            return
        is_posted = (self._get_status(iid) == "posted")
        ComponentIssueDialog(self.app, self.company_id, self._refresh,
                             issue_id=iid, read_only=is_posted)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن حذف إذن مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف إذن الصرف؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE production_component_issues SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid:
            return
        if self._get_status(iid) == "posted":
            messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد",
            "ترحيل إذن الصرف؟\nسيتم نقل المخزون من المخزن الرئيسي إلى صالة الإنتاج.",
            parent=self.app,
        ):
            return
        try:
            allow_over = self.allow_overstock_var.get() == 1 if hasattr(self, 'allow_overstock_var') else False
            post_production_component_issue(iid, self.company_id, allow_over_issue=allow_over)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)


class ComponentIssueDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, issue_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.issue_id = issue_id
        self.read_only = read_only
        self.lines = []
        self._selected_order_id = None
        self._order_map = {}
        self._floor_map = {}

        c = get_colors()
        setup_dynamic_window(self, "مراجعة إذن صرف" if self.read_only else ("تعديل إذن صرف" if issue_id else "إذن صرف مكونات جديد"), 1100, 800)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._build(c)
        self._load_lookups()
        if issue_id:
            self._load(issue_id)
        else:
            try:
                self.issue_no_var.set(generate_code_safe("production_component_issues", "PCI-", self.company_id, pad=4))
            except Exception:
                self.issue_no_var.set("PCI-{}".format(datetime.now().strftime("%H%M%S")))

        if self.read_only:
            self._disable_inputs()
            self.after(200, lambda: messagebox.showwarning("تنبيه", "إذن الصرف مرحّل — سيتم فتحه للقراءة فقط.", parent=self))

    def _disable_inputs(self):
        def _rec(w):
            try:
                cls = w.winfo_class()
                if cls in ("Entry", "TEntry", "Text"):
                    w.configure(state="disabled", bg="#f0f0f0")
                elif cls == "TCombobox":
                    w.configure(state="disabled")
                elif cls == "Button":
                    txt = str(w.cget("text"))
                    if any(k in txt for k in ["حفظ", "ترحيل", "إضافة", "تعديل", "حذف", "💾", "✅", "➕", "✏️", "🗑️"]):
                        w.configure(state="disabled", bg="#CCCCCC", fg="#666666")
            except Exception: pass
            for ch in w.winfo_children(): _rec(ch)
        _rec(self)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60); btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
        make_button(btn, "✅ حفظ وترحيل", lambda: self._save("posted"), "success", 16).pack(side="left", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 14).pack(side="right", padx=10)

        header = tk.Frame(self, bg=c["bg"]); header.pack(fill="x", padx=15, pady=(15, 5)); r = 0
        tk.Label(header, text="رقم الإذن:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.issue_no_var = tk.StringVar(); tk.Entry(header, textvariable=self.issue_no_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=4)
        tk.Label(header, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(header, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=4)
        tk.Label(header, text="أمر الإنتاج *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=4, sticky="e", padx=5, pady=4)
        self.order_var = tk.StringVar(); self.order_combo = ttk.Combobox(header, textvariable=self.order_var, state="readonly", width=30)
        self.order_combo.grid(row=r, column=5, sticky="w", padx=5, pady=4); self.order_combo.bind("<<ComboboxSelected>>", lambda e: self._on_order_change()); r += 1

        tk.Label(header, text="صالة الإنتاج:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.floor_var = tk.StringVar(); self.floor_combo = ttk.Combobox(header, textvariable=self.floor_var, state="readonly", width=30)
        self.floor_combo.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        tk.Label(header, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=3, sticky="ne", padx=5, pady=4)
        self.notes_text = tk.Text(header, width=90, height=2); self.notes_text.grid(row=r, column=4, columnspan=3, sticky="w", padx=5, pady=4); r += 1

        tb = tk.Frame(self, bg=c["bg"]); tb.pack(fill="x", padx=15, pady=5)
        make_button(tb, "➕ إضافة سطر", self._add_line, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12).pack(side="right", padx=3)
        make_button(tb, "☑️ تحديد الكل", self._select_all, "info", 14).pack(side="left", padx=3)
        make_button(tb, "☐ إلغاء التحديد", self._deselect_all, "info", 14).pack(side="left", padx=3)
        
        # خيار السماح بتجاوز الرصيد
        self.allow_overstock_var = tk.IntVar(value=0)
        tk.Checkbutton(tb, text="⚠️ السماح بتجاوز الرصيد (للكميات كبيرة)", 
                     variable=self.allow_overstock_var, bg=c["bg"], fg="orange", 
                     font=("Arial", 9)).pack(side="left", padx=10)

        tree_frame = tk.Frame(self, bg=c["bg"]); tree_frame.pack(fill="both", expand=True, padx=15, pady=5)
        cols = ("#", "المكون", "المطلوب", "المتاح في الصالة", "المتاح في المخزن", "الكمية المصروفة", "تكلفة الوحدة", "الإجمالي")
        self.tree = make_tree(tree_frame, cols, [35, 200, 90, 100, 100, 100, 100, 110], 15)
        self.tree.pack(fill="both", expand=True, side="right"); self.tree.bind("<Double-1>", lambda e: self._edit_line())

        totals = tk.Frame(self, bg=c["bg"], height=40); totals.pack(fill="x", padx=15, pady=(0, 10)); totals.pack_propagate(False)
        self.lbl_total = tk.Label(totals, text="التكلفة الكلية: 0.00", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold"))
        self.lbl_total.pack(side="right", padx=15)

    def _load_lookups(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, order_no FROM production_orders WHERE company_id=? AND is_deleted=0 AND status IN ('draft', 'confirmed', 'in_progress') ORDER BY id DESC", (self.company_id,))
        self._order_map = {r["order_no"]: r["id"] for r in cur.fetchall()}
        self.order_combo["values"] = list(self._order_map.keys())
        self._floor_map = _get_production_floors(self.company_id)
        self.floor_combo["values"] = list(self._floor_map.keys())
        conn.close()

    def _on_order_change(self):
        order_id = self._order_map.get(self.order_var.get())
        if not order_id: return
        self._selected_order_id = order_id

        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT po.production_floor_id, po.warehouse_id, wh_floor.name AS floor_name FROM production_orders po LEFT JOIN warehouses wh_floor ON po.production_floor_id = wh_floor.id WHERE po.id=?", (order_id,))
        r = cur.fetchone()
        floor_wh_id = None; main_wh_id = None
        if r:
            if r["floor_name"]: self.floor_var.set(r["floor_name"])
            floor_wh_id = r["production_floor_id"]; main_wh_id = r["warehouse_id"]

        if not main_wh_id:
            cur.execute("SELECT id FROM warehouses WHERE company_id=? AND is_deleted=0 AND is_active=1 AND (warehouse_type IS NULL OR warehouse_type IN ('main','raw_materials')) ORDER BY CASE WHEN warehouse_type='main' THEN 0 ELSE 1 END, id LIMIT 1", (self.company_id,))
            m = cur.fetchone()
            if m: main_wh_id = m["id"]

        cur.execute("SELECT pol.id, pol.component_id, pol.quantity_required, pol.quantity_issued, pol.unit_cost, pol.uom_id, i.code AS item_code, i.name AS item_name FROM production_order_lines pol JOIN items i ON pol.component_id = i.id WHERE pol.order_id=? ORDER BY pol.sequence", (order_id,))
        self.lines = []
        for row in cur.fetchall():
            required = float(row["quantity_required"] or 0)
            issued = float(row["quantity_issued"] or 0)
            remaining = required - issued
            if remaining <= 0.01: continue

            comp_id = row["component_id"]
            available_floor = 0.0
            if floor_wh_id:
                cur.execute("SELECT COALESCE(quantity, 0) AS q FROM warehouse_stock WHERE warehouse_id=? AND item_id=?", (floor_wh_id, comp_id))
                fr = cur.fetchone()
                if fr: available_floor = float(fr["q"] or 0)

            cur.execute("SELECT COALESCE(SUM(quantity), 0) AS q FROM warehouse_stock ws WHERE ws.item_id=? AND ws.warehouse_id IN (SELECT id FROM warehouses WHERE company_id=? AND (warehouse_type IS NULL OR warehouse_type != 'production_floor'))", (comp_id, self.company_id))
            mr = cur.fetchone()
            available_main = float(mr["q"] or 0) if mr else 0.0

            suggested = max(0.0, remaining - available_floor)
            self.lines.append({
                "component_id": comp_id, "component_label": "{} - {}".format(row["item_code"], row["item_name"]),
                "quantity_required": remaining, "available_floor": available_floor, "available_main": available_main,
                "suggested": suggested, "quantity_issued": suggested, "unit_cost": float(row["unit_cost"] or 0),
                "uom_id": row["uom_id"], "selected": True,
            })
        conn.close()
        self._render_lines(); self._update_totals()

    def _render_lines(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        for idx, l in enumerate(self.lines, 1):
            total = l["quantity_issued"] * l["unit_cost"]
            mark = "☑️" if l.get("selected", True) else "☐"
            self.tree.insert("", "end", iid=str(idx), values=("{} {}".format(mark, idx), l["component_label"], _fmt_num(l["quantity_required"]), _fmt_num(l.get("available_floor", 0)), _fmt_num(l.get("available_main", 0)), _fmt_num(l["quantity_issued"]), _fmt_num(l["unit_cost"]), _fmt_num(total)))

    def _update_totals(self):
        total = sum(l["quantity_issued"] * l["unit_cost"] for l in self.lines if l.get("selected", True))
        self.lbl_total.config(text="التكلفة الكلية: {}".format(_fmt_num(total)))

    def _select_all(self):
        for l in self.lines: l["selected"] = True
        self._render_lines(); self._update_totals()
    def _deselect_all(self):
        for l in self.lines: l["selected"] = False
        self._render_lines(); self._update_totals()
    def _add_line(self):
        if not self._selected_order_id: return messagebox.showwarning("تنبيه", "اختر أمر إنتاج أولاً", parent=self)
        item_map = _get_all_items(self.company_id); uom_map = _get_uoms(self.company_id)
        ComponentIssueLineDialog(self, item_map, uom_map, self._on_line_saved)
    def _edit_line(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            item_map = _get_all_items(self.company_id); uom_map = _get_uoms(self.company_id)
            ComponentIssueLineDialog(self, item_map, uom_map, self._on_line_saved, edit_index=idx, initial=self.lines[idx])
    def _on_line_saved(self, data, edit_index=None):
        if edit_index is not None: self.lines[edit_index] = data
        else: self.lines.append(data)
        self._render_lines(); self._update_totals()
    def _delete_line(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            if messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self): del self.lines[idx]; self._render_lines(); self._update_totals()

    def _load(self, iid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM production_component_issues WHERE id=?", (iid,))
        r = cur.fetchone()
        if not r: conn.close(); self.destroy(); return

        self.issue_no_var.set(r["issue_no"] or ""); self.date_var.set(r["issue_date"] or "")
        if r["notes"]: self.notes_text.insert("1.0", r["notes"])

        cur.execute("SELECT order_no FROM production_orders WHERE id=?", (r["order_id"],))
        o = cur.fetchone()
        if o: self.order_var.set(o["order_no"]); self._selected_order_id = r["order_id"]

        floor_wh_id = None
        if r["warehouse_id"]:
            for k, v in self._floor_map.items():
                if v == r["warehouse_id"]: self.floor_var.set(k); floor_wh_id = v; break

        cur.execute("SELECT cil.*, i.code AS item_code, i.name AS item_name FROM production_component_issue_lines cil JOIN items i ON cil.component_id = i.id WHERE cil.issue_id=? ORDER BY cil.sequence", (iid,))
        self.lines = []
        for row in cur.fetchall():
            comp_id = row["component_id"]
            
            # حساب الأرصدة المتاحة
            available_floor = 0.0
            if floor_wh_id:
                cur.execute("SELECT COALESCE(quantity, 0) AS q FROM warehouse_stock WHERE warehouse_id=? AND item_id=?", (floor_wh_id, comp_id))
                fr = cur.fetchone()
                if fr: available_floor = float(fr["q"] or 0)

            cur.execute("SELECT COALESCE(SUM(quantity), 0) AS q FROM warehouse_stock ws WHERE ws.item_id=? AND ws.warehouse_id IN (SELECT id FROM warehouses WHERE company_id=? AND (warehouse_type IS NULL OR warehouse_type != 'production_floor'))", (comp_id, self.company_id))
            mr = cur.fetchone()
            available_main = float(mr["q"] or 0) if mr else 0.0

            self.lines.append({
                "component_id": comp_id, "component_label": "{} - {}".format(row["item_code"], row["item_name"]),
                "quantity_required": float(row["quantity"] or 0), "quantity_issued": float(row["quantity"] or 0),
                "unit_cost": float(row["unit_cost"] or 0), "uom_id": row["uom_id"],
                "available_floor": available_floor, "available_main": available_main,
                "suggested": float(row["quantity"] or 0), "stock": 0, "selected": True,
            })
        conn.close(); self._render_lines(); self._update_totals()

    def _save(self, status):
        if getattr(self, "read_only", False):
            messagebox.showwarning("تنبيه", "إذن الصرف في وضع القراءة فقط.", parent=self); return
        order_id = self._order_map.get(self.order_var.get())
        if not order_id: messagebox.showwarning("تنبيه", "اختر أمر الإنتاج", parent=self); return
        floor_id = self._floor_map.get(self.floor_var.get())
        if not floor_id: messagebox.showwarning("تنبيه", "اختر صالة الإنتاج", parent=self); return

        selected = [l for l in self.lines if l.get("selected", True)]
        if not selected: messagebox.showwarning("تنبيه", "لا توجد سطور محددة", parent=self); return

        # التحقق من الرصيد (إذا لم يكن خيار تجاوز الرصيد محدداً)
        allow_overstock = self.allow_overstock_var.get() == 1
        if not allow_overstock:
            for l in selected:
                user_qty = float(l.get("quantity_issued", 0)); available_main = float(l.get("available_main", 0))
                if user_qty > available_main + 0.01:
                    messagebox.showerror("الرصيد لا يكفي", 
                        "المكون: {}\nالمتاح في المخزن: {:.2f}\nالمطلوب صرفه: {:.2f}\n\n💡 تلميح: لتجاوز الرصيد، حدد خيار 'السماح بتجاوز الرصيد'".format(
                            l["component_label"], available_main, user_qty), parent=self); return

        total = sum(l["quantity_issued"] * l["unit_cost"] for l in selected)
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.issue_id:
                cur.execute("UPDATE production_component_issues SET issue_date=?, order_id=?, warehouse_id=?, total_cost=?, notes=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (self.date_var.get(), order_id, floor_id, total, self.notes_text.get("1.0", "end").strip() or None, self.issue_id))
                iid = self.issue_id
                cur.execute("DELETE FROM production_component_issue_lines WHERE issue_id=?", (iid,))
            else:
                cur.execute("INSERT INTO production_component_issues (company_id, issue_no, issue_date, order_id, warehouse_id, total_cost, status, notes) VALUES (?,?,?,?,?,?,?,?)", (self.company_id, self.issue_no_var.get(), self.date_var.get(), order_id, floor_id, total, 'draft', self.notes_text.get("1.0", "end").strip() or None))
                iid = cur.lastrowid

            for idx, l in enumerate(selected, 1):
                cur.execute("INSERT INTO production_component_issue_lines (issue_id, component_id, quantity, uom_id, unit_cost, total_cost, sequence, notes) VALUES (?,?,?,?,?,?,?,?)", (iid, l["component_id"], l["quantity_issued"], l.get("uom_id"), l["unit_cost"], l["quantity_issued"] * l["unit_cost"], idx, ""))

            conn.commit(); conn.close()

            if status == "posted":
                try:
                    allow_over = self.allow_overstock_var.get() == 1 if hasattr(self, 'allow_overstock_var') else False
                    post_production_component_issue(iid, self.company_id, allow_over_issue=allow_over)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل", parent=self); self.destroy(); self.on_save(); return
                except Exception as e:
                    messagebox.showerror("خطأ في الترحيل", "تم الحفظ كمسودة لكن فشل الترحيل:\n{}".format(e), parent=self); self.destroy(); self.on_save(); return
            messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)


class ComponentIssueLineDialog(tk.Toplevel):
    def __init__(self, parent, item_map, uom_map, on_save,
                 edit_index=None, initial=None):
        super().__init__(parent)
        self.item_map = item_map
        self.uom_map = uom_map
        self.on_save = on_save
        self.edit_index = edit_index
        self.initial = initial or {}

        c = get_colors()
        setup_dynamic_window(
            self,
            "سطر إذن صرف" if edit_index is None else "تعديل سطر",
            650, 450,
        )
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="المكون *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=45)
        self.item_combo.set_items([
            (info["id"], label) for label, info in self.item_map.items()
        ])
        self.item_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change())
        r += 1

        tk.Label(f, text="الكمية المصروفة *:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("quantity_issued", 0)))
        tk.Entry(f, textvariable=self.qty_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.uom_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.uom_var,
                     values=list(self.uom_map.keys()),
                     state="readonly", width=35).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="تكلفة الوحدة:", bg=c["bg"]).grid(
            row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value=str(self.initial.get("unit_cost", 0)))
        tk.Entry(f, textvariable=self.cost_var, width=20).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        self.selected_var = tk.IntVar(value=1 if self.initial.get("selected", True) else 0)
        tk.Checkbutton(f, text="محدد للصرف",
                       variable=self.selected_var, bg=c["bg"]).grid(
            row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=r, column=0, columnspan=2, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        if self.initial.get("component_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["component_id"]:
                    self.item_combo.set(label)
                    break
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]:
                    self.uom_var.set(k)
                    break

    def _on_item_change(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            return
        for label, info in self.item_map.items():
            if info["id"] == iid:
                if not self.cost_var.get() or self.cost_var.get() == "0":
                    self.cost_var.set(str(info.get("cost", 0)))
                if not self.uom_var.get() and info.get("uom_id"):
                    for k, v in self.uom_map.items():
                        if v == info["uom_id"]:
                            self.uom_var.set(k)
                            break
                break

    def _save(self):
        iid = self.item_combo.get_selected_id()
        if not iid:
            messagebox.showwarning("تنبيه", "اختر المكون", parent=self)
            return
        qty = _safe_float(self.qty_var.get())
        if qty <= 0:
            messagebox.showwarning("تنبيه", "الكمية > 0", parent=self)
            return
        label = ""
        for lbl, info in self.item_map.items():
            if info["id"] == iid:
                label = lbl
                break

        # v115 FIX: preserve available_main, available_floor, suggested from initial
        data = {
            "component_id": iid,
            "component_label": label,
            "quantity_required": self.initial.get("quantity_required", qty),
            "available_floor": self.initial.get("available_floor", 0),
            "available_main": self.initial.get("available_main", 0),
            "suggested": self.initial.get("suggested", qty),
            "quantity_issued": qty,
            "unit_cost": _safe_float(self.cost_var.get()),
            "uom_id": self.uom_map.get(self.uom_var.get()),
            "stock": self.initial.get("stock", 0),
            "selected": bool(self.selected_var.get()),
        }
        self.on_save(data, self.edit_index)
        self.destroy()


# ⏸️ نهاية الجزء 2
# ══════════════════════════════════════════════════════════════
# TAB 5: FINISH RECEIPTS
# ══════════════════════════════════════════════════════════════
class FinishReceiptsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None
        self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📥 استلام المنتج التام",
            self._refresh,
            add_cb=self._add,
            edit_cb=self._edit,
            delete_cb=self._delete,
            print_cb=None,
            post_cb=self._post,
            search_cb=None,
        )
        self.status_label = screen["status_label"]

        cols = ("ID", "رقم الإيصال", "التاريخ", "أمر الإنتاج",
                "المنتج", "الكمية", "التكلفة", "الحالة")
        widths = [50, 120, 100, 150, 220, 90, 100, 90]
        self.tree = make_tree(screen["tree_frame"], cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        attach_standard_events(
            self.tree,
            edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add,
            post_cb=self._post,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree:
            return
        for r in self.tree.get_children():
            self.tree.delete(r)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT fr.id, fr.receipt_no, fr.receipt_date, fr.quantity,
                   fr.total_cost, fr.status,
                   po.order_no,
                   i.code AS item_code, i.name AS item_name
            FROM production_finish_receipts fr
            LEFT JOIN production_orders po ON fr.order_id = po.id
            LEFT JOIN items i ON fr.product_id = i.id
            WHERE fr.company_id=? AND fr.is_deleted=0
            ORDER BY fr.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        for row in self._all_rows:
            product_label = "{} - {}".format(
                row["item_code"] or "", row["item_name"] or "")
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["receipt_no"] or "", row["receipt_date"] or "",
                row["order_no"] or "-", product_label,
                _fmt_num(row["quantity"]),
                _fmt_num(row["total_cost"]),
                RECEIPT_STATUS_LABELS.get(row["status"], row["status"]),
            ))

        if self.status_label:
            self.status_label.config(
                text="إجمالي: {} إيصال استلام".format(len(self._all_rows)))

    def _sel(self):
        if not self.tree:
            return None
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _get_status(self, iid):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT status FROM production_finish_receipts WHERE id=?", (iid,))
        r = cur.fetchone()
        conn.close()
        return r["status"] if r else None

    def _add(self):
        FinishReceiptDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid:
            return
        is_posted = (self._get_status(iid) == "posted")
        FinishReceiptDialog(self.app, self.company_id, self._refresh,
                            receipt_id=iid, read_only=is_posted)

    def _delete(self):
        iid = self._sel()
        if not iid:
            return
        if self._get_status(iid) == "posted":
            messagebox.showwarning("تنبيه", "لا يمكن حذف إيصال مرحّل", parent=self.app)
            return
        if not messagebox.askyesno("تأكيد", "حذف الإيصال؟", parent=self.app):
            return
        conn = get_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE production_finish_receipts SET is_deleted=1 WHERE id=?", (iid,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid:
            return
        if self._get_status(iid) == "posted":
            messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
            return
        if not messagebox.askyesno(
            "تأكيد",
            "ترحيل إيصال الاستلام؟\n"
            "سيتم إضافة المنتج التام إلى المخزن وترحيل القيود.",
            parent=self.app,
        ):
            return
        try:
            post_production_finish_receipt(iid, self.company_id)
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app)
            self._refresh()
        except Exception as e:
            messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)


class FinishReceiptDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, receipt_id=None, read_only=False):
        super().__init__(app)
        self.app = app
        self.company_id = company_id
        self.on_save = on_save
        self.order_id = None
        self.byproducts = []
        self.receipt_id = receipt_id
        self.read_only = read_only or self._check_read_only(receipt_id)
        self._order_map = {}
        self._wh_map = {}
        self._max_qty = 0.0
        self.serials = []

        c = get_colors()
        setup_dynamic_window(
            self,
            "مراجعة إيصال استلام" if self.read_only else ("تعديل إيصال استلام" if receipt_id else "إيصال استلام جديد"),
            900, 700,
        )
        self.configure(bg=c["bg"])
        self.transient(app)
        self.grab_set()

        self._build(c)
        self._load_lookups()
        if receipt_id:
            self._load(receipt_id)
        else:
            try:
                self.receipt_no_var.set(
                    generate_code_safe("production_finish_receipts",
                                       "PFR-", self.company_id, pad=4))
            except Exception:
                self.receipt_no_var.set(
                    "PFR-{}".format(datetime.now().strftime("%H%M%S")))

        if self.read_only:
            self._disable_inputs()
            self.after(200, lambda: messagebox.showwarning("تنبيه", "الإيصال مرحّل — سيتم فتحه للقراءة فقط.", parent=self))

    def _check_read_only(self, receipt_id):
        if not receipt_id:
            return False
        try:
            from core.db import get_conn
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT status FROM production_finish_receipts WHERE id=?", (receipt_id,))
            row = cur.fetchone(); conn.close()
            return bool(row and row["status"] == "posted")
        except Exception:
            return False

    def _disable_inputs(self):
        def _rec(w):
            try:
                cls = w.winfo_class()
                if cls in ("Entry", "TEntry", "Text"):
                    w.configure(state="disabled", bg="#f0f0f0")
                elif cls == "TCombobox":
                    w.configure(state="disabled")
                elif cls == "Button":
                    txt = str(w.cget("text"))
                    if any(k in txt for k in ["حفظ", "ترحيل", "إضافة", "تعديل", "حذف", "إدارة", "💾", "✅", "➕", "✏️", "🗑️", "🔢"]):
                        w.configure(state="disabled", bg="#CCCCCC", fg="#666666")
            except Exception:
                pass
            for ch in w.winfo_children():
                _rec(ch)
        _rec(self)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10)
        btn.pack_propagate(False)
        self.btn_qc = make_button(btn, "🔍 فحص الجودة (غير مفحوص)", self._add_quality_check, "info", 16)
        self.btn_qc.pack(side="left", padx=10)
        make_button(btn, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
        make_button(btn, "✅ حفظ وترحيل", lambda: self._save("posted"), "success", 16).pack(side="left", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 14).pack(side="right", padx=10)

        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        r = 0

        tk.Label(f, text="رقم الإيصال:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.receipt_no_var = tk.StringVar()
        tk.Entry(f, textvariable=self.receipt_no_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)

        tk.Label(f, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="أمر الإنتاج *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.order_var = tk.StringVar()
        self.order_combo = ttk.Combobox(f, textvariable=self.order_var, state="readonly", width=40)
        self.order_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self.order_combo.bind("<<ComboboxSelected>>", lambda e: self._on_order_change())
        r += 1

        tk.Label(f, text="المنتج:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.product_var = tk.StringVar()
        tk.Entry(f, textvariable=self.product_var, width=40, state="readonly").grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.qty_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)

        self.btn_serials = make_button(f, "🔢 إدارة السيريالات (0)", self._manage_serials, "info", 20)
        self.btn_serials.grid(row=r, column=2, sticky="w", padx=5, pady=6)

        self.lbl_max = tk.Label(f, text="", bg=c["bg"], fg="blue", font=("Arial", 10))
        self.lbl_max.grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="المخزن المستلم *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(f, textvariable=self.wh_var, state="readonly", width=30)
        self.wh_combo.grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="التكلفة الكلية:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value="0")
        tk.Entry(f, textvariable=self.cost_var, width=20, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=6)
        r += 1

        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=60, height=3)
        self.notes_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        r += 1
        # fix11: byproducts section (hidden by default)
        self.bp_frame = tk.Frame(self, bg=c["bg"])
        # self.bp_frame.pack is conditional on having byproducts
        self.bp_entries = {}  # {byproduct_id: {"qty_var": ..., "cost_var": ..., "uom_id": ...}}
        self._load_byproducts_for_receipt()

    def _load_byproducts_for_receipt(self):
        """Load byproducts for the BOM of this order. Hide if none."""
        if not getattr(self, "order_id", None):
            return
        try:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT po.bom_id FROM production_orders po WHERE po.id=?
            """, (self.order_id,))
            row = cur.fetchone()
            if not row or not row["bom_id"]:
                conn.close(); return
            bom_id = row["bom_id"]
            cur.execute("""
                SELECT bp.*, i.code AS item_code, i.name AS item_name,
                       u.code AS uom_code
                FROM bom_byproducts bp
                LEFT JOIN items i ON bp.product_id = i.id
                LEFT JOIN uoms u ON bp.uom_id = u.id
                WHERE bp.bom_id=?
                ORDER BY bp.sequence
            """, (bom_id,))
            byproducts = cur.fetchall()
            conn.close()
            if not byproducts:
                return
            c = get_colors()
            tk.Label(self.bp_frame, text="♻️ المنتجات الثانوية:",
                     bg=c["bg"], fg=c["primary"],
                     font=("Arial", 11, "bold")).pack(anchor="e", padx=10, pady=(10, 5))
            # Table of byproducts
            cols = ("#", "المنتج", "الكمية المخططة", "الكمية الفعلية", "التكلفة")
            widths = [35, 240, 120, 120, 100]
            self.bp_tree = make_tree(self.bp_frame, cols, widths, 8)
            self.bp_tree.pack(fill="both", expand=True, padx=10, pady=5, side="right")
            # For each byproduct, add a row with editable qty
            for idx, bp in enumerate(byproducts, 1):
                bp_id = bp["id"]
                qty_planned = float(bp["quantity"] or 0)
                product_label = "{} - {}".format(bp["item_code"] or "", bp["item_name"] or "")
                qty_var = tk.StringVar(value=str(qty_planned))
                self.bp_entries[bp_id] = {
                    "product_id": bp["product_id"],
                    "qty_var": qty_var,
                    "qty_planned": qty_planned,
                    "unit_cost": float(bp["unit_cost"] or 0),
                    "uom_id": bp["uom_id"],
                    "product_label": product_label,
                }
                self.bp_tree.insert("", "end", iid=str(bp_id), values=(
                    idx, product_label, _fmt_num(qty_planned),
                    qty_planned, _fmt_num(bp["unit_cost"] or 0),
                ))
            # Bind double-click to edit qty
            self.bp_tree.bind("<Double-1>", self._edit_bp_qty)
            self.bp_frame.pack(fill="x", padx=15, pady=(5, 10), before=self.pack_slaves()[0] if self.pack_slaves() else None)
        except Exception:
            import traceback
            traceback.print_exc()

    def _edit_bp_qty(self, event=None):
        sel = self.bp_tree.selection()
        if not sel:
            return
        bp_id = int(sel[0])
        if bp_id not in self.bp_entries:
            return
        entry = self.bp_entries[bp_id]
        dlg = tk.Toplevel(self)
        dlg.title("كمية المنتج الثانوي")
        dlg.geometry("350x150")
        dlg.transient(self)
        dlg.grab_set()
        c = get_colors()
        dlg.configure(bg=c["bg"])
        tk.Label(dlg, text="الكمية الفعلية:", bg=c["bg"]).pack(pady=10)
        qty_var = tk.StringVar(value=entry["qty_var"].get())
        tk.Entry(dlg, textvariable=qty_var, width=15).pack(pady=5)
        def _ok():
            entry["qty_var"].set(qty_var.get())
            try:
                actual = float(qty_var.get().replace(",", "").strip() or 0)
            except Exception:
                actual = 0
            self.bp_tree.item(str(bp_id), values=(
                self.bp_tree.item(str(bp_id), "values")[0],
                entry["product_label"],
                _fmt_num(entry["qty_planned"]),
                _fmt_num(actual),
                _fmt_num(entry["unit_cost"]),
            ))
            dlg.destroy()
        make_button(dlg, "💾 حفظ", _ok, "success", 14).pack(pady=10)

    def _load_lookups(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT po.id, po.order_no
            FROM production_orders po
            WHERE po.company_id=? AND po.is_deleted=0
              AND po.status IN ('draft','confirmed','in_progress','completed')
              AND (po.status != 'completed' OR COALESCE(po.qty_produced,0) < po.quantity - 0.01)
            ORDER BY po.id DESC
        """, (self.company_id,))
        self._order_map = {r["order_no"]: r["id"] for r in cur.fetchall()}
        self.order_combo["values"] = list(self._order_map.keys())

        cur.execute("""
            SELECT id, name, warehouse_type FROM warehouses
            WHERE company_id=? AND is_deleted=0 AND is_active=1
            AND warehouse_type IN ('main', 'finished_goods')
            ORDER BY CASE WHEN warehouse_type='finished_goods' THEN 0 ELSE 1 END, name
        """, (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        self._wh_type_map = {r["name"]: r["warehouse_type"] for r in cur.fetchall()}
        self.wh_combo["values"] = list(self._wh_map.keys())
        conn.close()

    def _on_order_change(self):
        order_id = self._order_map.get(self.order_var.get())
        if not order_id: return
        self.order_id = order_id  # حفظ order_id
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT po.product_id, po.quantity, po.total_cost, COALESCE(po.qty_produced, 0) AS qty_produced, i.code AS item_code, i.name AS item_name
            FROM production_orders po JOIN items i ON po.product_id = i.id WHERE po.id=?
        """, (order_id,))
        r = cur.fetchone(); conn.close()
        if r:
            self.product_var.set("{} - {}".format(r["item_code"], r["item_name"]))
            self.cost_var.set(str(r["total_cost"] or 0))
            remaining = float(r["quantity"] or 0) - float(r["qty_produced"] or 0)
            self._max_qty = max(0.0, remaining)
            self.qty_var.set(str(self._max_qty))
            if hasattr(self, "lbl_max"):
                self.lbl_max.config(text="الحد الأقصى المسموح: {}".format(_fmt_num(self._max_qty)))
            # اختيار مخزن منتج تام افتراضياً
            if not self.wh_var.get() and self._wh_map:
                # البحث عن مخزن من نوع finished_goods أولاً
                finished_wh = None
                for name, wh_type in self._wh_type_map.items():
                    if wh_type == 'finished_goods':
                        finished_wh = name
                        break
                if finished_wh:
                    self.wh_var.set(finished_wh)
                else:
                    self.wh_var.set(list(self._wh_map.keys())[0])

    def _load(self, rid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM production_finish_receipts WHERE id=?", (rid,))
        r = cur.fetchone()
        if not r: conn.close(); self.destroy(); return

        self.receipt_no_var.set(r["receipt_no"] or "")
        self.date_var.set(r["receipt_date"] or "")
        self.qty_var.set(str(r["quantity"] or 0))
        self.cost_var.set(str(r["total_cost"] or 0))
        if r["notes"]: self.notes_text.insert("1.0", r["notes"])

        cur.execute("SELECT order_no FROM production_orders WHERE id=?", (r["order_id"],))
        if r and "order_id" in r.keys():
            self.order_id = r["order_id"]
        o = cur.fetchone()
        if o: self.order_var.set(o["order_no"])

        cur.execute("SELECT code, name FROM items WHERE id=?", (r["product_id"],))
        p = cur.fetchone()
        if p: self.product_var.set("{} - {}".format(p["code"], p["name"]))

        cur.execute("""
            SELECT serial_no FROM item_serials
            WHERE company_id=? AND item_id=? AND production_receipt_id=?
              AND status='reserved' AND COALESCE(is_deleted,0)=0
            ORDER BY id
        """, (self.company_id, r["product_id"], rid))
        self.serials = [row["serial_no"] for row in cur.fetchall()]
        serials_count = len(self.serials)
        if hasattr(self, "btn_serials"):
            self.btn_serials.config(text=f"🔢 إدارة السيريالات ({serials_count})")

        # Update QC Status on Load
        self._update_qc_status()

        for k, v in self._wh_map.items():
            if v == r["warehouse_id"]: self.wh_var.set(k); break

        cur.execute("SELECT quantity, COALESCE(qty_produced, 0) AS qty_produced FROM production_orders WHERE id=?", (r["order_id"],))
        po = cur.fetchone()
        if po:
            # الحد الأقصى هو المتبقي فقط (إجمالي الأمر - المنتج بالفعل)
            remaining = float(po["quantity"] or 0) - float(po["qty_produced"] or 0)
            self._max_qty = max(0.0, remaining)
            self.lbl_max.config(text="الحد الأقصى المسموح: {}".format(_fmt_num(self._max_qty)))

        conn.close()

    def _manage_serials(self):
        order_id = self._order_map.get(self.order_var.get())
        if not order_id: return
        qty = _safe_float(self.qty_var.get())
        if qty <= 0: return messagebox.showwarning("تنبيه", "أدخل الكمية أولاً", parent=self)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT product_id FROM production_orders WHERE id=?", (order_id,))
        po = cur.fetchone()
        cur.execute("SELECT code, has_serial FROM items WHERE id=?", (po["product_id"],))
        itm = cur.fetchone()
        serial_qty = qty
        if self.receipt_id:
            cur.execute("""
                SELECT COUNT(*) AS n,
                       COALESCE(SUM(qty_passed),0) AS passed
                FROM production_quality_checks
                WHERE receipt_id=? AND company_id=?
                  AND COALESCE(is_deleted,0)=0
            """, (self.receipt_id, self.company_id))
            qc = cur.fetchone()
            if qc and qc["n"]:
                serial_qty = float(qc["passed"] or 0)
        conn.close()
        if not itm or not itm["has_serial"]:
            return messagebox.showwarning("تنبيه", "هذا الصنف لا يتطلب سيريالات", parent=self)
        if abs(serial_qty - round(serial_qty)) > 0.01:
            return messagebox.showwarning(
                "تنبيه", "كمية المنتج المقبول ذي السيريال يجب أن تكون عددًا صحيحًا",
                parent=self)
        ProductionSerialDialog(
            self, self.app, self.company_id, po["product_id"], itm["code"],
            int(round(serial_qty)), self._on_serials_saved, self.serials)

    def _on_serials_saved(self, serials):
        self.serials = serials
        self.btn_serials.config(text=f"🔢 إدارة السيريالات ({len(serials)})")

    def _manage_qc(self):
        if not self.receipt_id:
            messagebox.showwarning("تنبيه", "يجب حفظ الإيصال كمسودة أولاً قبل فحص الجودة.", parent=self)
            return
        try:
            from modules.production_quality import QualityCheckDialog
            QualityCheckDialog(self, self.company_id, self.receipt_id, self._refresh_qc_status)
        except ImportError:
            messagebox.showerror("خطأ", "ملف production_quality.py غير موجود في مجلد modules.", parent=self)

    def _refresh_qc_status(self):
        try:
            from core.db import get_conn
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT status FROM production_quality_checks WHERE receipt_id=? ORDER BY id DESC LIMIT 1", (self.receipt_id,))
            r = cur.fetchone(); conn.close()
            if r:
                status_map = {"passed": "✅ ناجح", "failed": "❌ فاشل", "pending": "⏳ معلق"}
                self.btn_qc.config(text=f"🔍 الجودة ({status_map.get(r['status'], r['status'])})", bg="#28a745" if r['status']=='passed' else ("#dc3545" if r['status']=='failed' else "#ffc107"))
            else:
                self.btn_qc.config(text="🔍 فحص الجودة (غير مفحوص)", bg="#f0ad4e")
        except Exception:
            pass

    def _add_quality_check(self):
        """فتح نافذة فحص الجودة لهذا الإيصال"""
        # الحصول على order_id من القائمة إذا لم يكن معرف
        if not self.order_id:
            order_id = self._order_map.get(self.order_var.get())
            if not order_id:
                messagebox.showwarning("تنبيه", "اختر أمر الإنتاج أولاً", parent=self)
                return
            self.order_id = order_id
        
        if not self.receipt_id:
            messagebox.showwarning("تنبيه", "احفظ الإيصال أولاً قبل إضافة فحص الجودة", parent=self)
            return
        
        try:
            from modules.production_quality import QualityCheckDialog
            QualityCheckDialog(self, self.company_id, order_id=self.order_id, 
                             receipt_id=self.receipt_id, on_save=self._update_qc_status)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح فحص الجودة: {e}", parent=self)

    def _update_qc_status(self):
        """تحديث حالة فحص الجودة على الزر"""
        try:
            from core.db import get_conn
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT result, COUNT(*) AS n FROM production_quality_checks
                WHERE receipt_id=? AND company_id=? AND COALESCE(is_deleted,0)=0
                GROUP BY result
            """, (self.receipt_id, self.company_id))
            rows = cur.fetchall(); conn.close()
            if not rows:
                if hasattr(self, 'btn_qc'):
                    self.btn_qc.config(text="🔍 فحص الجودة (غير مفحوص)", bg="#f0ad4e")
                return
            
            results = {r["result"]: r["n"] for r in rows}
            if "fail" in results:
                if hasattr(self, 'btn_qc'):
                    self.btn_qc.config(text="🔍 فحص الجودة (فاشل)", bg="#d9534f")
            elif "pass" in results:
                if hasattr(self, 'btn_qc'):
                    self.btn_qc.config(text="🔍 فحص الجودة (ناجح)", bg="#5cb85c")
            else:
                if hasattr(self, 'btn_qc'):
                    self.btn_qc.config(text="🔍 فحص الجودة (قيد المراجعة)", bg="#f0ad4e")
        except Exception:
            pass

    def _save(self, status):
        if getattr(self, "read_only", False):
            messagebox.showwarning("تنبيه", "الإيصال في وضع القراءة فقط.", parent=self); return

        order_id = self._order_map.get(self.order_var.get())
        if not order_id: messagebox.showwarning("تنبيه", "اختر أمر الإنتاج", parent=self); return

        wh_id = self._wh_map.get(self.wh_var.get())
        if not wh_id: messagebox.showwarning("تنبيه", "اختر المخزن المستلم", parent=self); return

        try:
            from core.db import get_conn
            _c = get_conn(); _cur = _c.cursor()
            _cur.execute("SELECT warehouse_type, name FROM warehouses WHERE id=?", (wh_id,))
            _wh = _cur.fetchone(); _c.close()
            if _wh and _wh["warehouse_type"] in ("raw_materials",):
                messagebox.showerror("خطأ في المخزن المستلم", f"لا يمكن استلام منتج تام في مخزن ({_wh['name']}).\nاختر مخزن 'منتج تام' أو 'main'.", parent=self); return
        except Exception: pass

        qty = _safe_float(self.qty_var.get())
        if qty <= 0: messagebox.showwarning("تنبيه", "الكمية > 0", parent=self); return
        if qty > self._max_qty + 0.001:
            messagebox.showerror("خطأ في الكمية", "الكمية المدخلة ({}) أكبر من الحد الأقصى المسموح ({}).\nلا يمكن إنتاج أكثر من الكمية المخططة ناقص المُنتَج سابقاً.".format(_fmt_num(qty), _fmt_num(self._max_qty)), parent=self); return

        cost = _safe_float(self.cost_var.get())
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT product_id FROM production_orders WHERE id=?", (order_id,))
        r = cur.fetchone()
        if not r: conn.close(); messagebox.showerror("خطأ", "أمر الإنتاج غير موجود", parent=self); return
        product_id = r["product_id"]
        cur.execute("SELECT has_serial FROM items WHERE id=? AND company_id=?",
                    (product_id, self.company_id))
        item = cur.fetchone()
        if not item:
            conn.close()
            messagebox.showerror("خطأ", "الصنف غير موجود بالشركة الحالية", parent=self)
            return

        serial_qty = qty
        if self.receipt_id:
            cur.execute("""
                SELECT COUNT(*) AS n,
                       COALESCE(SUM(qty_passed),0) AS passed
                FROM production_quality_checks
                WHERE receipt_id=? AND company_id=?
                  AND COALESCE(is_deleted,0)=0
            """, (self.receipt_id, self.company_id))
            qc = cur.fetchone()
            if qc and qc["n"]:
                serial_qty = float(qc["passed"] or 0)
        if item["has_serial"]:
            if abs(serial_qty - round(serial_qty)) > 0.01:
                conn.close()
                messagebox.showerror(
                    "خطأ", "كمية المنتج المقبول ذي السيريال يجب أن تكون عددًا صحيحًا",
                    parent=self)
                return
            if len(self.serials) != int(round(serial_qty)):
                conn.close()
                messagebox.showerror(
                    "خطأ",
                    f"عدد السيريالات ({len(self.serials)}) يجب أن يساوي "
                    f"الكمية المقبولة ({int(round(serial_qty))})",
                    parent=self)
                return

        try:
            if self.receipt_id:
                cur.execute("UPDATE production_finish_receipts SET receipt_date=?, order_id=?, product_id=?, quantity=?, warehouse_id=?, total_cost=?, notes=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (self.date_var.get(), order_id, product_id, qty, wh_id, cost, self.notes_text.get("1.0", "end").strip() or None, self.receipt_id))
                rid = self.receipt_id
                cur.execute("DELETE FROM production_finish_receipt_lines WHERE receipt_id=?", (rid,))
            else:
                cur.execute("INSERT INTO production_finish_receipts (company_id, receipt_no, receipt_date, order_id, product_id, quantity, warehouse_id, total_cost, status, notes) VALUES (?,?,?,?,?,?,?,?,?,?)", (self.company_id, self.receipt_no_var.get(), self.date_var.get(), order_id, product_id, qty, wh_id, cost, 'draft', self.notes_text.get("1.0", "end").strip() or None))
                rid = cur.lastrowid

            _unit_cost = cost / qty if qty > 0 else 0
            cur.execute("INSERT INTO production_finish_receipt_lines (receipt_id, product_id, quantity, uom_id, unit_cost, total_cost, sequence, notes) VALUES (?,?,?,?,?,?,?,?)", (rid, product_id, qty, None, _unit_cost, cost, 1, ""))

            cur.execute("""
                DELETE FROM item_serials
                WHERE company_id=? AND item_id=? AND production_receipt_id=?
                  AND status='reserved' AND COALESCE(is_deleted,0)=0
            """, (self.company_id, product_id, rid))
            for sn in self.serials:
                cur.execute("""
                    INSERT INTO item_serials
                    (company_id, item_id, serial_no, warehouse_id, unit_cost,
                     status, production_receipt_id)
                    VALUES (?, ?, ?, ?, ?, 'reserved', ?)
                """, (self.company_id, product_id, sn, wh_id, _unit_cost, rid))

            conn.commit(); conn.close()

            if status == "posted":
                try:
                    post_production_finish_receipt(rid, self.company_id)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل", parent=self)
                    self.destroy(); self.on_save(); return
                except Exception as e:
                    messagebox.showerror("خطأ في الترحيل", "تم الحفظ كمسودة لكن فشل الترحيل:\n{}".format(e), parent=self)
                    self.destroy(); self.on_save(); return

            messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self)
            self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close()
            messagebox.showerror("خطأ", str(e), parent=self)


class BomTreeTab:
    def _print(self):
        self._print_tree()

    def _print_tree(self):
        from printing.report_base import export_tree_to_pdf
        from core.ui_helpers import show_preview
        if hasattr(self, 'tree') and self.tree:
            pdf_path = export_tree_to_pdf(self.tree, "شجرة المنتج", "bom_tree", self.company_id, show_preview=False)
            if pdf_path: show_preview(None, pdf_path, "شجرة المنتج")

    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self._prod_map = {}

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="اختر المنتج:", bg=c["bg"]).pack(side="right", padx=5)
        self._prod_map = _get_manufactured_items(self.company_id, only_manufactured=True)
        self.prod_combo = SearchableCombobox(toolbar, width=45)
        self.prod_combo.set_items([
            (info["id"], label) for label, info in self._prod_map.items()
        ])
        self.prod_combo.pack(side="right", padx=5)

        make_button(toolbar, "🌳 عرض الشجرة", self._refresh, "primary", 14).pack(side="right", padx=5)
        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=5)
        make_button(toolbar, "🖨️ طباعة", self._print, "success", 12).pack(side="left", padx=5)

        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("المستوى", "الكود", "الاسم", "الكمية",
                "الوحدة", "التكلفة", "الإجمالي")
        widths = [80, 100, 250, 100, 80, 100, 120]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

        self.status_label = tk.Label(
            self.parent, text="اختر منتجاً لعرض شجرته",
            bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", side="bottom", pady=4)

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        pid = self.prod_combo.get_selected_id()
        if not pid:
            return

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM bom WHERE product_id=? AND is_deleted=0 AND is_active=1 LIMIT 1",
            (pid,))
        r = cur.fetchone()
        conn.close()

        if not r:
            self.status_label.config(text="لا يوجد BOM لهذا المنتج", fg="orange")
            return

        self._render_node(r["id"], level=0, qty_factor=1.0, parent_iid="")
        self.status_label.config(text="تم عرض الشجرة", fg="green")

    def _render_node(self, bom_id, level, qty_factor, parent_iid=""):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT bc.*, i.code, i.name, i.cost
            FROM bom_components bc
            JOIN items i ON bc.component_id = i.id
            WHERE bc.bom_id=? ORDER BY bc.sequence
        """, (bom_id,))

        for r in cur.fetchall():
            qty = float(r["quantity"] or 0) * qty_factor
            cost = float(r["unit_cost"] or r["cost"] or 0)
            indent = "  " * level
            marker = "├──" if level > 0 else "★"

            iid = self.tree.insert(
                parent_iid, "end", text="",
                values=(
                    "{}{}".format(indent, marker),
                    r["code"], r["name"],
                    _fmt_num(qty), "-",
                    _fmt_num(cost), _fmt_num(qty * cost),
                ),
                open=True,
            )

            cur2 = conn.cursor()
            cur2.execute(
                "SELECT id FROM bom WHERE product_id=? AND is_deleted=0 "
                "AND is_active=1 LIMIT 1",
                (r["component_id"],))
            sub = cur2.fetchone()
            if sub:
                self._render_node(sub["id"], level + 1, qty, parent_iid=iid)

        conn.close()


# ══════════════════════════════════════════════════════════════
# TAB 7: COST ANALYSIS
# ══════════════════════════════════════════════════════════════
class CostAnalysisTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self._order_map = {}

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="أمر الإنتاج:", bg=c["bg"]).pack(side="right", padx=5)
        self._load_orders()
        self.order_combo = ttk.Combobox(toolbar, state="readonly", width=30)
        self.order_combo["values"] = list(self._order_map.keys())
        self.order_combo.pack(side="right", padx=5)
        self.order_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        make_button(toolbar, "🔄 تحديث", self._refresh, "primary", 12).pack(side="left", padx=5)

        summary = tk.LabelFrame(
            self.parent, text=" ملخص التكلفة ",
            bg=c["bg"], fg=c["primary"], padx=15, pady=10,
        )
        summary.pack(fill="x", padx=10, pady=10)

        self.lbl_material = tk.Label(
            summary, text="تكلفة المواد: 0.00",
            bg=c["bg"], font=("Arial", 11))
        self.lbl_material.pack(anchor="e", pady=2)

        self.lbl_labor = tk.Label(
            summary, text="تكلفة العمالة: 0.00",
            bg=c["bg"], font=("Arial", 11))
        self.lbl_labor.pack(anchor="e", pady=2)

        self.lbl_overhead = tk.Label(
            summary, text="تكاليف غير مباشرة: 0.00",
            bg=c["bg"], font=("Arial", 11))
        self.lbl_overhead.pack(anchor="e", pady=2)

        self.lbl_total = tk.Label(
            summary, text="الإجمالي: 0.00",
            bg=c["bg"], fg="green", font=("Arial", 14, "bold"))
        self.lbl_total.pack(anchor="e", pady=5)

        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        cols = ("النوع", "البند", "الكمية", "تكلفة الوحدة", "الإجمالي")
        widths = [100, 250, 100, 120, 120]
        self.tree = make_tree(tree_frame, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, side="right")

    def _print(self):
        # [P05] Print Cost Analysis
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "تحليل التكلفة", "cost_analysis", self.company_id)

    def _load_orders(self):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT id, order_no FROM production_orders "
            "WHERE company_id=? AND is_deleted=0 ORDER BY id DESC",
            (self.company_id,),
        )
        self._order_map = {r["order_no"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        oid = self._order_map.get(self.order_combo.get())
        if not oid:
            return

        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT material_cost, labor_cost, overhead_cost, total_cost
            FROM production_orders WHERE id=?
        """, (oid,))
        r = cur.fetchone()
        if r:
            self.lbl_material.config(
                text="تكلفة المواد: {}".format(_fmt_num(r["material_cost"])))
            self.lbl_labor.config(
                text="تكلفة العمالة: {}".format(_fmt_num(r["labor_cost"])))
            self.lbl_overhead.config(
                text="تكاليف غير مباشرة: {}".format(_fmt_num(r["overhead_cost"])))
            self.lbl_total.config(
                text="الإجمالي: {}".format(_fmt_num(r["total_cost"])))

        cur.execute("""
            SELECT i.code, i.name, pol.quantity_required, pol.unit_cost
            FROM production_order_lines pol
            JOIN items i ON pol.component_id = i.id
            WHERE pol.order_id=?
        """, (oid,))
        for row in cur.fetchall():
            total = float(row["quantity_required"] or 0) * float(row["unit_cost"] or 0)
            self.tree.insert("", "end", values=(
                "مادة",
                "{} - {}".format(row["code"], row["name"]),
                _fmt_num(row["quantity_required"]),
                _fmt_num(row["unit_cost"]),
                _fmt_num(total),
            ))

        cur.execute("""
            SELECT name, duration_minutes, cost_per_hour
            FROM production_order_operations WHERE order_id=?
        """, (oid,))
        for row in cur.fetchall():
            total = (float(row["duration_minutes"] or 0) / 60.0) * float(row["cost_per_hour"] or 0)
            self.tree.insert("", "end", values=(
                "عملية",
                row["name"],
                "{:.0f} دقيقة".format(float(row["duration_minutes"] or 0)),
                _fmt_num(row["cost_per_hour"]),
                _fmt_num(total),
            ))

        conn.close()


# ══════════════════════════════════════════════════════════════
# TAB 8: REPORTS
# ══════════════════════════════════════════════════════════════
class ReportsTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()

        toolbar = tk.Frame(self.parent, bg=c["bg"])
        toolbar.pack(fill="x", padx=10, pady=8)

        tk.Label(toolbar, text="التقرير:", bg=c["bg"]).pack(side="right", padx=5)
        self.report_var = tk.StringVar(value="summary")
        ttk.Combobox(
            toolbar, textvariable=self.report_var,
            values=["summary", "by_status", "by_product", "by_workcenter"],
            state="readonly", width=22,
        ).pack(side="right", padx=5)

        make_button(toolbar, "🔄 عرض", self._refresh, "primary", 12).pack(side="right", padx=5)
        make_button(toolbar, "📤 تصدير CSV", self._export_csv, "info", 12).pack(side="left", padx=5)

        tree_frame = tk.Frame(self.parent, bg=c["bg"])
        tree_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.tree = ttk.Treeview(tree_frame, show="headings", height=20)
        self.tree.pack(fill="both", expand=True, side="right")
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")

        self.status_label = tk.Label(
            self.parent, text="", bg=c["bg"], fg=c["text_muted"],
            font=("Arial", 9), anchor="w", padx=10,
        )
        self.status_label.pack(fill="x", side="bottom", pady=4)

        self._refresh()

    def _refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        report = self.report_var.get()
        if report == "summary":
            self._render_summary()
        elif report == "by_status":
            self._render_by_status()
        elif report == "by_product":
            self._render_by_product()
        elif report == "by_workcenter":
            self._render_by_workcenter()

    def _config_cols(self, cols, widths):
        self.tree["columns"] = cols
        for col, w in zip(cols, widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=w, anchor="center")

    def _render_summary(self):
        self._config_cols(
            ("رقم الأمر", "التاريخ", "المنتج", "الكمية",
             "المنتَج", "الحالة", "التكلفة"),
            [120, 100, 220, 90, 90, 100, 110],
        )

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT po.order_no, po.order_date, po.quantity, po.qty_produced,
                   po.status, po.total_cost,
                   i.code, i.name
            FROM production_orders po
            LEFT JOIN items i ON po.product_id = i.id
            WHERE po.company_id=? AND po.is_deleted=0
            ORDER BY po.id DESC LIMIT 200
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        total = 0
        for r in rows:
            total += float(r["total_cost"] or 0)
            self.tree.insert("", "end", values=(
                r["order_no"], r["order_date"],
                "{} - {}".format(r["code"] or "", r["name"] or ""),
                _fmt_num(r["quantity"]),
                _fmt_num(r["qty_produced"]),
                ORDER_STATUS_LABELS.get(r["status"], r["status"]),
                _fmt_num(r["total_cost"]),
            ))

        self.status_label.config(
            text="إجمالي: {} أمر | التكلفة الكلية: {}".format(
                len(rows), _fmt_num(total)))

    def _render_by_status(self):
        self._config_cols(
            ("الحالة", "عدد الأوامر", "إجمالي التكلفة"),
            [200, 150, 150],
        )

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT status, COUNT(*) AS cnt, SUM(total_cost) AS total
            FROM production_orders
            WHERE company_id=? AND is_deleted=0
            GROUP BY status
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        for r in rows:
            self.tree.insert("", "end", values=(
                ORDER_STATUS_LABELS.get(r["status"], r["status"]),
                r["cnt"],
                _fmt_num(r["total"]),
            ))

        self.status_label.config(text="توزيع الأوامر حسب الحالة")

    def _render_by_product(self):
        self._config_cols(
            ("المنتج", "عدد الأوامر", "الكمية",
             "المنتَج", "التكلفة"),
            [250, 100, 100, 100, 120],
        )

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT i.code, i.name, COUNT(*) AS cnt,
                   SUM(po.quantity) AS total_qty,
                   SUM(po.qty_produced) AS total_produced,
                   SUM(po.total_cost) AS total_cost
            FROM production_orders po
            LEFT JOIN items i ON po.product_id = i.id
            WHERE po.company_id=? AND po.is_deleted=0
            GROUP BY po.product_id
            ORDER BY total_cost DESC
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        for r in rows:
            self.tree.insert("", "end", values=(
                "{} - {}".format(r["code"] or "", r["name"] or ""),
                r["cnt"],
                _fmt_num(r["total_qty"]),
                _fmt_num(r["total_produced"]),
                _fmt_num(r["total_cost"]),
            ))

        self.status_label.config(text="إجمالي: {} منتج".format(len(rows)))

    def _render_by_workcenter(self):
        self._config_cols(
            ("خط الإنتاج", "عدد الأوامر", "التكلفة الكلية"),
            [250, 150, 150],
        )

        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT wc.name AS wc_name, COUNT(*) AS cnt,
                   SUM(po.total_cost) AS total_cost
            FROM production_orders po
            LEFT JOIN workcenters wc ON po.workcenter_id = wc.id
            WHERE po.company_id=? AND po.is_deleted=0
            GROUP BY po.workcenter_id
            ORDER BY total_cost DESC
        """, (self.company_id,))
        rows = cur.fetchall()
        conn.close()

        for r in rows:
            self.tree.insert("", "end", values=(
                r["wc_name"] or "-",
                r["cnt"],
                _fmt_num(r["total_cost"]),
            ))

        self.status_label.config(text="إجمالي: {} خط".format(len(rows)))

    def _export_csv(self):
        if not self.tree.get_children():
            messagebox.showinfo("تنبيه", "لا توجد بيانات", parent=self.app)
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile="production_{}_{}.csv".format(
                self.report_var.get(),
                datetime.now().strftime("%Y%m%d_%H%M%S")),
        )
        if not path:
            return

        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(self.tree["columns"])
                for child in self.tree.get_children():
                    w.writerow(self.tree.item(child)["values"])
            messagebox.showinfo("تم", "تم التصدير إلى:\n{}".format(path), parent=self.app)
        except Exception as e:
            messagebox.showerror("خطأ", str(e), parent=self.app)


# ══════════════════════════════════════════════════════════════
# END OF production.py v4.3
# ══════════════════════════════════════════════════════════════

# ============================================================
# PRODUCTION SERIAL DIALOG (Added by Script 115)
# ============================================================
class ProductionSerialDialog(tk.Toplevel):
    def __init__(self, parent, app, company_id, item_id, item_code, qty, on_save,
                 initial_serials=None):
        super().__init__(parent)
        self.app = app
        self.company_id = company_id
        self.item_id = item_id
        self.item_code = item_code
        self.qty = int(qty)
        self.on_save = on_save
        self.initial_serials = set(initial_serials or [])
        
        self.title("توليد السيريالات التلقائي")
        self.geometry("500x450")
        self.transient(parent)
        self.grab_set()
        self.configure(bg=get_colors()["bg"])
        
        self.serials = list(initial_serials or [])
        if len(self.serials) != self.qty:
            self._generate_defaults()
        self._build()
        
    def _generate_defaults(self):
        import re
        prefix = f"{self.item_code}-"
        
        conn = get_conn()
        cur = conn.cursor()
        # Find the last serial for this specific item pattern
        cur.execute("""
            SELECT serial_no FROM item_serials 
            WHERE company_id=? AND serial_no LIKE ? 
            ORDER BY id DESC LIMIT 1
        """, (self.company_id, prefix + "%"))
        r = cur.fetchone()
        conn.close()
        
        next_num = 1
        padding = 5
        
        if r:
            last_sn = r["serial_no"]
            match = re.search(r'(\d+)$', last_sn)
            if match:
                next_num = int(match.group(1)) + 1
                padding = len(match.group(1))
                
        self.serials = [f"{prefix}{str(i).zfill(padding)}" for i in range(next_num, next_num + self.qty)]
        
    def _build(self):
        c = get_colors()
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        
        tk.Label(f, text=f"الكمية المطلوبة: {self.qty} | الصنف: {self.item_code}", bg=c["bg"], font=("Arial", 11, "bold")).pack(pady=5)
        tk.Label(f, text="تم توليد السيريالات بناءً على آخر سيريال مسجل لهذا الصنف:", bg=c["bg"], fg=c["text_muted"]).pack()
        
        self.txt = tk.Text(f, width=50, height=12, font=("Courier", 10))
        self.txt.pack(pady=10)
        self.txt.insert("1.0", "\n".join(self.serials))
        
        tk.Label(f, text="*(يمكنك التعديل يدوياً - كل سيريال في سطر منفصل)*", bg=c["bg"], fg=c["text_muted"], font=("Arial", 9)).pack()
        
        btn_frame = tk.Frame(f, bg=c["bg"])
        btn_frame.pack(pady=15)
        make_button(btn_frame, "💾 تأكيد وحفظ", self._save, "success", 15).pack()
        
    def _save(self):
        text = self.txt.get("1.0", "end").strip()
        new_serials = [s.strip() for s in text.split("\n") if s.strip()]
        
        if len(new_serials) != self.qty:
            return messagebox.showerror("خطأ", f"يجب إدخال {self.qty} سيريال. لقد أدخلت {len(new_serials)}", parent=self)
        if len(set(new_serials)) != len(new_serials):
            return messagebox.showerror("خطأ", "لا يمكن تكرار السيريال داخل الإيصال", parent=self)
            
        # Check for duplicates
        conn = get_conn(); cur = conn.cursor()
        for sn in new_serials:
            cur.execute("SELECT id FROM item_serials WHERE company_id=? AND serial_no=? AND is_deleted=0", (self.company_id, sn))
            if cur.fetchone() and sn not in self.initial_serials:
                conn.close()
                return messagebox.showerror("خطأ", f"السيريال '{sn}' موجود بالفعل في النظام!", parent=self)
        conn.close()
        
        self.on_save(new_serials)
        self.destroy()
