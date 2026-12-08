# -*- coding: utf-8 -*-
# [SMART_COMBO_PURCHASES_v17_FULL]
import os
import json
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import (
    get_colors, make_button, make_tree, bind_windows_shortcuts,
    attach_standard_events, generate_code_safe, build_standard_screen,
    setup_dynamic_window,
)
from core.widgets.searchable_combo import SearchableCombobox
from core.accounting_engine import (
    post_purchase_invoice, post_supplier_payment, post_purchase_return,
    _load_taxes, _calculate_line_taxes
)
from printing.purchases_pdf import (
    preview_purchase_invoice, preview_purchase_receipt, 
    preview_supplier_payment, preview_purchase_return
)

try:
    from modules.purchase_reports import PurchaseReportsModule
except ImportError:
    PurchaseReportsModule = None

STATUS_LABELS = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى", "reversed": "معكوس"}
PAYMENT_STATE_LABELS = {"not_paid": "غير مدفوعة", "partial": "مدفوعة جزئياً", "paid": "مدفوعة", "in_payment": "قيد السداد"}
PAYMENT_METHODS = {"cash": "نقدي", "bank_transfer": "تحويل بنكي", "check": "شيك", "visa": "فيزا", "wallet": "محفظة"}

class PurchaseInvoicesModule:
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
        tk.Label(header, text="🛒 المشتريات", bg=c["primary"], fg="white", font=("Arial", 16, "bold")).pack(side="right", padx=20, pady=10)

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        tab_po = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_po, text="📝 أوامر الشراء (PO)")
        from modules.purchase_orders import PurchaseOrdersModule
        PurchaseOrdersModule(self.app).show(parent=tab_po)

        tab_receipts = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab_receipts, text="📥 استلام المشتريات")
        ReceiptsTab(self.app, self.company_id, tab_receipts).build()

        tab1 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab1, text="🧾 فواتير الشراء")
        PurchaseInvoicesTab(self.app, self.company_id, tab1).build()

        tab2 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab2, text="💵 سداد الموردين")
        SupplierPaymentsTab(self.app, self.company_id, tab2).build()

        tab3 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab3, text="🔄 مرتجعات المشتريات")
        PurchaseReturnsTab(self.app, self.company_id, tab3).build()

        tab4 = tk.Frame(self.notebook, bg=c["bg"])
        self.notebook.add(tab4, text="📊 تقارير المشتريات")
        if PurchaseReportsModule:
            PurchaseReportsModule(self.app).show(parent=tab4)
        else:
            PurchaseReportsTab(self.app, self.company_id, tab4).build()


    def _on_tab_changed(self, event):
        try:
            selected_tab = self.notebook.index(self.notebook.select())
            # التاب رقم 1 هو استلام المشتريات
            if selected_tab == 1:
                # البحث عن التاب وتحديثه
                tab_frame = self.notebook.nametowidget(self.notebook.select())
                # إرسال حدث تحديث لأولاده
                for child in tab_frame.winfo_children():
                    if hasattr(child, "_refresh"): child._refresh()
                    for sub in child.winfo_children():
                        if hasattr(sub, "_refresh"): sub._refresh()
        except Exception:
            pass

class PurchaseInvoicesTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "🧾 فواتير الشراء", self._refresh, self._add, self._edit, self._delete, self._print, self._post, self._on_search)
        self.status_label = screen["status_label"]
        cols = ("م", "رقم الفاتورة", "التاريخ", "المورد", "الإجمالي", "المدفوع", "المتبقي", "الحالة", "السداد")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 120, 100, 200, 110, 100, 100, 90, 90], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, print_cb=self._print, post_cb=self._post, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT pi.id, pi.invoice_no, pi.invoice_date, pi.total_amount, pi.paid_amount, pi.residual_amount, pi.status, pi.payment_state, p.name AS partner_name
            FROM purchase_invoices pi LEFT JOIN partners p ON pi.partner_id = p.id
            WHERE pi.company_id=? AND pi.is_deleted=0 ORDER BY pi.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} فاتورة")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["invoice_no"] or "", row["invoice_date"] or "",
                row["partner_name"] or "-", f"{row['total_amount'] or 0:,.2f}",
                f"{row['paid_amount'] or 0:,.2f}", f"{row['residual_amount'] or 0:,.2f}",
                STATUS_LABELS.get(row["status"], row["status"]),
                PAYMENT_STATE_LABELS.get(row["payment_state"], row["payment_state"]),
            ))

    def _on_search(self, value):
        if not value: self._render(self._all_rows); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["invoice_no"]).lower() or v in str(r["partner_name"] or "").lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _get_status(self, iid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM purchase_invoices WHERE id=?", (iid,))
        row = cur.fetchone(); conn.close()
        return row["status"] if row else None
    def _add(self): PurchaseInvoiceDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
        status = self._get_status(iid)
        read_only = status in ("posted", "cancelled", "reversed")
        if read_only: messagebox.showinfo("مراجعة فقط", "هذه الفاتورة مرحّلة. سيتم فتحها للقراءة فقط.", parent=self.app)
        PurchaseInvoiceDialog(self.app, self.company_id, self._refresh, invoice_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
        if self._get_status(iid) in ("posted", "cancelled", "reversed"): return messagebox.showwarning("تنبيه", "لا يمكن حذف فاتورة مرحّلة", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف الفاتورة؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try: cur.execute("UPDATE purchase_invoices SET is_deleted=1 WHERE id=?", (iid,)); conn.commit()
        except Exception as e: conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

    def _post(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
        if self._get_status(iid) == "posted": return messagebox.showinfo("تنبيه", "الفاتورة مرحّلة بالفعل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "ترحيل الفاتورة؟", parent=self.app): return
        try: 
            post_purchase_invoice(iid, self.company_id)
            
            # [3-Way Match] Update PO Quantities & Status
            try:
                conn = get_conn(); cur = conn.cursor()
                cur.execute("SELECT origin FROM purchase_invoices WHERE id=?", (iid,))
                r = cur.fetchone()
                if r and r["origin"]:
                    cur.execute("SELECT id FROM purchase_orders WHERE order_no=?", (r["origin"],))
                    po = cur.fetchone()
                    if po:
                        cur.execute("SELECT item_id, quantity FROM purchase_invoice_lines WHERE invoice_id=?", (iid,))
                        for line in cur.fetchall():
                            # FIX_17: Match by item_id, but only update the first matching line to avoid double-counting
                            cur.execute("SELECT id FROM purchase_order_lines WHERE order_id=? AND item_id=? LIMIT 1", (po["id"], line["item_id"]))
                            _pol = cur.fetchone()
                            if _pol:
                                cur.execute("UPDATE purchase_order_lines SET qty_invoiced = COALESCE(qty_invoiced, 0) + ? WHERE id=?", (line["quantity"], _pol["id"]))
                        
                        # Update PO status to done if fully matched
                        cur.execute("SELECT SUM(quantity) as tq, SUM(qty_received) as tr, SUM(qty_invoiced) as ti FROM purchase_order_lines WHERE order_id=?", (po["id"],))
                        agg = cur.fetchone()
                        if agg and agg["tq"] > 0 and agg["tr"] >= agg["tq"] - 0.01 and agg["ti"] >= agg["tq"] - 0.01:
                            cur.execute("UPDATE purchase_orders SET state='done' WHERE id=?", (po["id"],))
                        conn.commit()
            except Exception: pass
            finally: conn.close()
            
            messagebox.showinfo("تم", "تم الترحيل", parent=self.app); self._refresh()
        except Exception as e: messagebox.showerror("خطأ", str(e), parent=self.app)

    def _print(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر فاتورة أولاً", parent=self.app)
        try: preview_purchase_invoice(iid, self.company_id)
        except Exception as e: messagebox.showerror("خطأ", str(e), parent=self.app)
class SupplierPaymentsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "💵 سداد الموردين", self._refresh, self._add, self._edit, self._delete, self._print, self._post, None)
        self.status_label = screen["status_label"]
        cols = ("م", "رقم السداد", "التاريخ", "المورد", "الفاتورة", "المبلغ", "طريقة الدفع", "الحالة")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 120, 100, 200, 120, 100, 100, 90], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, print_cb=self._print, post_cb=self._post, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT sp.id, sp.payment_no, sp.payment_date, sp.amount, sp.payment_method, sp.status, p.name AS partner_name, pi.invoice_no
            FROM supplier_payments sp
            LEFT JOIN partners p ON sp.partner_id = p.id
            LEFT JOIN purchase_invoices pi ON sp.invoice_id = pi.id
            WHERE sp.company_id=? AND sp.is_deleted=0 ORDER BY sp.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} سداد")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["payment_no"] or "", row["payment_date"] or "",
                row["partner_name"] or "-", row["invoice_no"] or "-", f"{row['amount'] or 0:,.2f}",
                PAYMENT_METHODS.get(row["payment_method"], row["payment_method"]),
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): SupplierPaymentDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر سداداً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM supplier_payments WHERE id=?", (iid,))
        r = cur.fetchone(); conn.close()
        read_only = r and r["status"] == "posted"
        if read_only:
            messagebox.showinfo("مراجعة فقط", "هذا السداد مرحّل. سيتم فتحه للقراءة فقط.", parent=self.app)
        SupplierPaymentDialog(self.app, self.company_id, self._refresh, payment_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر سداداً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM supplier_payments WHERE id=?", (iid,))
        r = cur.fetchone(); conn.close()
        if r and r["status"] == "posted": return messagebox.showwarning("تنبيه", "لا يمكن حذف سداد مرحّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف السداد؟ (حذف منطقي)", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try: cur.execute("UPDATE supplier_payments SET is_deleted=1 WHERE id=?", (iid,)); conn.commit()
        except Exception as e: conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

    def _print(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر سداداً أولاً", parent=self.app)
        try: preview_supplier_payment(iid, self.company_id)
        except Exception as e: messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)

    def _post(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر سداداً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM supplier_payments WHERE id=?", (iid,))
        r = cur.fetchone(); conn.close()
        if r and r["status"] == "posted": return messagebox.showinfo("تنبيه", "السداد مرحّل بالفعل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "ترحيل السداد محاسبياً؟", parent=self.app): return
        try: post_supplier_payment(iid, self.company_id); messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app); self._refresh()
        except Exception as e: messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)


class PurchaseReturnsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(self.parent, "🔄 مرتجعات المشتريات", self._refresh, self._add, self._edit, self._delete, self._print, self._post, None)
        self.status_label = screen["status_label"]
        cols = ("م", "رقم المرتجع", "التاريخ", "المورد", "الفاتورة", "الإجمالي", "الحالة")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 120, 100, 200, 120, 100, 90], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(self.tree, edit_cb=self._edit, delete_cb=self._delete, print_cb=self._print, post_cb=self._post, refresh_cb=self._refresh, add_cb=self._add)
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT pr.id, pr.return_no, pr.return_date, pr.net_amount, pr.status, p.name AS partner_name, pi.invoice_no
            FROM purchase_returns pr
            LEFT JOIN partners p ON pr.partner_id = p.id
            LEFT JOIN purchase_invoices pi ON pr.invoice_id = pi.id
            WHERE pr.company_id=? AND pr.is_deleted=0 ORDER BY pr.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(self._all_rows)} مرتجع")

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["return_no"] or "", row["return_date"] or "",
                row["partner_name"] or "-", row["invoice_no"] or "-", f"{row['net_amount'] or 0:,.2f}",
                STATUS_LABELS.get(row["status"], row["status"]),
            ))

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _add(self): PurchaseReturnDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM purchase_returns WHERE id=?", (iid,))
        r = cur.fetchone(); conn.close()
        read_only = r and r["status"] == "posted"
        if read_only:
            messagebox.showinfo("مراجعة فقط", "هذا المرتجع مرحّل. سيتم فتحه للقراءة فقط.", parent=self.app)
        PurchaseReturnDialog(self.app, self.company_id, self._refresh, return_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM purchase_returns WHERE id=?", (iid,))
        r = cur.fetchone(); conn.close()
        if r and r["status"] == "posted": return messagebox.showwarning("تنبيه", "لا يمكن حذف مرتجع مرحّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف المرتجع؟ (حذف منطقي)", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try: cur.execute("UPDATE purchase_returns SET is_deleted=1 WHERE id=?", (iid,)); conn.commit()
        except Exception as e: conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

    def _print(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
        try: preview_purchase_return(iid, self.company_id)
        except Exception as e: messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)

    def _post(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر مرتجعاً أولاً", parent=self.app)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM purchase_returns WHERE id=?", (iid,))
        r = cur.fetchone(); conn.close()
        if r and r["status"] == "posted": return messagebox.showinfo("تنبيه", "المرتجع مرحّل بالفعل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "ترحيل المرتجع محاسبياً ومخزّنياً؟", parent=self.app): return
        try: post_purchase_return(iid, self.company_id); messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app); self._refresh()
        except Exception as e: messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)

class PurchaseReportsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
    def build(self):
        c = get_colors()
        tk.Label(self.parent, text="📊 تقارير المشتريات (يرجى مراجعة purchase_reports.py)", bg=c["bg"], font=("Arial", 14)).pack(pady=50)
# ═══════════════════════════════════════════════════════════
# RECEIPTS TAB (استلام المشتريات)
# ═══════════════════════════════════════════════════════════
RECEIPT_STATUS_LABELS = {"draft": "مسودة", "posted": "مرحّل", "cancelled": "ملغى"}

class ReceiptsTab:
    def __init__(self, app, company_id, parent):
        self.app = app; self.company_id = company_id; self.parent = parent
        self.tree = None; self.search_var = None; self.status_label = None; self._all_rows = []

    def build(self):
        screen = build_standard_screen(
            self.parent, "📥 استلام المشتريات",
            self._refresh, self._add, self._edit, self._delete,
            self._print, self._post, self._on_search,
        )
        self.search_var = screen["search_var"]; self.status_label = screen["status_label"]
        cols = ("ID", "رقم الاستلام", "التاريخ", "المورد", "المخزن", "المرجع", "الحالة", "عدد الأصناف")
        self.tree = make_tree(screen["tree_frame"], cols, [50, 120, 100, 200, 150, 120, 90, 90], 20)
        self.tree.pack(fill="both", expand=True, side="right")
        attach_standard_events(
            self.tree, edit_cb=self._edit, delete_cb=self._delete,
            refresh_cb=self._refresh, add_cb=self._add, post_cb=self._post,
            print_cb=self._print,
        )
        self.tree.bind("<Double-1>", lambda e: self._edit())
        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("""
            SELECT pr.id, pr.receipt_no, pr.receipt_date, pr.status, pr.reference,
                   p.name AS partner_name, w.name AS warehouse_name,
                   (SELECT COUNT(*) FROM purchase_receipt_lines WHERE receipt_id = pr.id) AS line_count
            FROM purchase_receipts pr
            LEFT JOIN partners p ON pr.partner_id = p.id
            LEFT JOIN warehouses w ON pr.warehouse_id = w.id
            WHERE pr.company_id = ? AND pr.is_deleted = 0 ORDER BY pr.id DESC
        """, (self.company_id,))
        self._all_rows = [dict(r) for r in cur.fetchall()]; conn.close()
        self._render(self._all_rows)

    def _render(self, rows):
        for r in self.tree.get_children(): self.tree.delete(r)
        for row in rows:
            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["receipt_no"] or "", row["receipt_date"] or "",
                row["partner_name"] or "-", row["warehouse_name"] or "-",
                row["reference"] or "-", RECEIPT_STATUS_LABELS.get(row["status"], row["status"]), row["line_count"] or 0,
            ))
        if self.status_label: self.status_label.config(text=f"إجمالي: {len(rows)} استلام")

    def _on_search(self, value):
        if not value: self._render(self._all_rows); return
        v = value.strip().lower()
        filtered = [r for r in self._all_rows if v in str(r["receipt_no"]).lower() or v in str(r["partner_name"] or "").lower()]
        self._render(filtered)

    def _sel(self): return int(self.tree.selection()[0]) if self.tree.selection() else None
    def _get_status(self, iid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT status FROM purchase_receipts WHERE id=?", (iid,))
        row = cur.fetchone(); conn.close()
        return row["status"] if row else None

    def _add(self): ReceiptDialog(self.app, self.company_id, self._refresh)

    def _edit(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر استلاماً أولاً", parent=self.app)
        status = self._get_status(iid)
        read_only = status in ("posted", "cancelled")
        if read_only:
            messagebox.showinfo("مراجعة فقط", "هذا الاستلام مرحّل. سيتم فتحه للقراءة فقط.", parent=self.app)
        ReceiptDialog(self.app, self.company_id, self._refresh, receipt_id=iid, read_only=read_only)

    def _delete(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر استلاماً أولاً", parent=self.app)
        if self._get_status(iid) == "posted": return messagebox.showwarning("تنبيه", "لا يمكن حذف استلام مرحّل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "حذف الاستلام؟", parent=self.app): return
        conn = get_conn(); cur = conn.cursor()
        try: cur.execute("UPDATE purchase_receipts SET is_deleted=1 WHERE id=?", (iid,)); conn.commit()
        except Exception as e: conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self.app)
        finally: conn.close()
        self._refresh()

    def _print(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر استلاماً أولاً", parent=self.app)
        try: preview_purchase_receipt(iid, self.company_id)
        except Exception as e: messagebox.showerror("خطأ في الطباعة", str(e), parent=self.app)

    def _post(self):
        iid = self._sel()
        if not iid: return messagebox.showinfo("تنبيه", "اختر استلاماً أولاً", parent=self.app)
        if self._get_status(iid) == "posted": return messagebox.showinfo("تنبيه", "مرحّل بالفعل", parent=self.app)
        if not messagebox.askyesno("تأكيد", "ترحيل الاستلام؟\nسيتم إضافة المخزون (Dr. Inventory / Cr. GRNI)", parent=self.app): return
        try:
            from core.accounting_engine import post_purchase_receipt
            post_purchase_receipt(iid, self.company_id)
            
            # [3-Way Match] Update PO Quantities
            try:
                conn = get_conn(); cur = conn.cursor()
                cur.execute("SELECT reference FROM purchase_receipts WHERE id=?", (iid,))
                r = cur.fetchone()
                if r and r["reference"]:
                    cur.execute("SELECT id FROM purchase_orders WHERE order_no=?", (r["reference"],))
                    po = cur.fetchone()
                    if po:
                        cur.execute("SELECT item_id, quantity FROM purchase_receipt_lines WHERE receipt_id=?", (iid,))
                        for line in cur.fetchall():
                            cur.execute("UPDATE purchase_order_lines SET qty_received = COALESCE(qty_received, 0) + ? WHERE order_id=? AND item_id=?", (line["quantity"], po["id"], line["item_id"]))
                        conn.commit()
            except Exception: pass
            finally: conn.close()
            
            messagebox.showinfo("تم", "تم الترحيل بنجاح", parent=self.app); self._refresh()
        except Exception as e: messagebox.showerror("خطأ في الترحيل", str(e), parent=self.app)


class ReceiptDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, receipt_id=None, read_only=False):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save
        
        self._analytic_map = {"": None}
        try:
            from core.db import get_conn
            _conn = get_conn(); _cur = _conn.cursor()
            _cur.execute("SELECT id, name FROM analytic_accounts WHERE company_id=1 AND is_deleted=0")
            for _r in _cur.fetchall(): self._analytic_map[_r["name"]] = _r["id"]
            _conn.close()
            self.analytic_combo["values"] = list(self._analytic_map.keys())
        except Exception: pass
        self.receipt_id = receipt_id; self.lines = []
        self.read_only = read_only
        self._sup_map = {}; self._wh_map = {}; self._item_map = {}; self._uom_map = {}

        c = get_colors()
        setup_dynamic_window(self, "تعديل استلام" if receipt_id else "استلام مشتريات جديد", 1100, 750)
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._build(c); self._load_data()
        if receipt_id: self._load(receipt_id)
        if read_only: self._disable_inputs()
        else:
            try: self.receipt_no_var.set(generate_code_safe("purchase_receipts", "PRC-", self.company_id, pad=4))
            except Exception: self.receipt_no_var.set(f"PRC-{datetime.now().strftime('%H%M%S')}")


    def _fetch_exchange_rate(self):
        curr = self.currency_var.get()
        date = self.date_var.get()
        if curr == "EGP":
            self.exchange_rate_var.set("1.0")
            return
        try:
            from core.db import get_conn
            conn = get_conn(); cur = conn.cursor()
            cur.execute("""
                SELECT rate FROM currencies_rate cr
                JOIN currencies c ON cr.currency_id = c.id
                WHERE cr.company_id=? AND c.code=? AND cr.rate_date <= ?
                ORDER BY cr.rate_date DESC LIMIT 1
            """, (self.company_id, curr, date))
            r = cur.fetchone()
            conn.close()
            if r:
                self.exchange_rate_var.set(str(r["rate"]))
            else:
                import tkinter.messagebox as mb
                mb.showwarning("تنبيه", f"لم يتم العثور على سعر صرف لـ {curr} في تاريخ {date}. يرجى إضافته من الإعدادات.", parent=self)
        except Exception as e:
            print("Error fetching rate:", e)

    def _build(self, c):
        btn = tk.Frame(self, bg=c["bg"], height=60)
        btn.pack(side="bottom", fill="x", pady=10); btn.pack_propagate(False)
        make_button(btn, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 15).pack(side="right", padx=10)
        make_button(btn, "✅ حفظ وترحيل", lambda: self._save("posted"), "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

        main = tk.Frame(self, bg=c["bg"]); main.pack(fill="both", expand=True, padx=10, pady=5)
        hf = tk.LabelFrame(main, text=" بيانات الاستلام ", bg=c["bg"], fg=c["primary"], padx=10, pady=8); hf.pack(fill="x", padx=10, pady=5)

        r = 0
        tk.Label(hf, text="رقم الاستلام:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.receipt_no_var = tk.StringVar(); tk.Entry(hf, textvariable=self.receipt_no_var, width=18, state="readonly").grid(row=r, column=1, sticky="w", padx=5, pady=4)
        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(hf, textvariable=self.date_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=4)
        tk.Label(hf, text="المرجع:", bg=c["bg"]).grid(row=r, column=4, sticky="e", padx=5, pady=4)
        self.ref_var = tk.StringVar(); tk.Entry(hf, textvariable=self.ref_var, width=20).grid(row=r, column=5, sticky="w", padx=5, pady=4); r += 1

        tk.Label(hf, text="المورد *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=4)
        self.sup_combo = SearchableCombobox(hf, width=32); self.sup_combo.grid(row=r, column=1, columnspan=2, sticky="w", padx=5, pady=4)
        tk.Label(hf, text="المخزن *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=3, sticky="e", padx=5, pady=4)
        self.wh_combo = SearchableCombobox(hf, width=25); self.wh_combo.grid(row=r, column=4, columnspan=2, sticky="w", padx=5, pady=4); r += 1

        tk.Label(hf, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=4)
        self.notes_text = tk.Text(hf, width=90, height=2); self.notes_text.grid(row=r, column=1, columnspan=5, sticky="w", padx=5, pady=4)

        tb = tk.Frame(main, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=5)
        make_button(tb, "➕ إضافة سطر", self._add_line, "success", 14).pack(side="right", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12).pack(side="right", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12).pack(side="right", padx=3)

        tree_frame = tk.Frame(main, bg=c["bg"]); tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الصنف", "الكمية", "الوحدة", "تكلفة الوحدة", "الإجمالي", "الضرائب")
        self.tree = make_tree(tree_frame, cols, [40, 250, 100, 80, 120, 120, 150], 10); self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_line())

        totals = tk.Frame(main, bg=c["bg"], height=40); totals.pack(fill="x", padx=10, pady=(0, 10)); totals.pack_propagate(False)
        self.lbl_total = tk.Label(totals, text="إجمالي التكلفة: 0.00", bg=c["bg"], fg=c["primary"], font=("Arial", 12, "bold")); self.lbl_total.pack(side="right", padx=15)

    def _disable_inputs(self):
        for w in self.winfo_children():
            self._dis_recursive(w)

    def _dis_recursive(self, widget):
        try:
            cls = widget.winfo_class()
            if cls in ("Entry", "TEntry", "Text"):
                widget.configure(state="disabled", bg="#f0f0f0")
            elif cls == "TCombobox":
                widget.configure(state="disabled")
            elif cls == "Button":
                txt = str(widget.cget("text"))
                if any(k in txt for k in ["حفظ", "ترحيل", "إضافة", "تعديل", "حذف", "💾", "✅", "➕", "✏️", "🗑️"]):
                    widget.configure(state="disabled", bg="#CCCCCC", fg="#666666")
        except Exception: pass
        try:
            for child in widget.winfo_children():
                self._dis_recursive(child)
        except Exception: pass

    def _load_payment(self, pid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM supplier_payments WHERE id=?", (pid,))
        p = cur.fetchone()
        conn.close()
        if not p: return
        self.pay_no_var.set(p["payment_no"] or "")
        self.date_var.set(p["payment_date"] or "")
        self.amount_var.set(str(p["amount"] or 0))
        self.method_var.set(p["payment_method"] or "cash")
        self.ref_var.set(p["reference_no"] or "")
        self.notes_text.delete("1.0", "end")
        self.notes_text.insert("1.0", p["notes"] or "")
        if p["partner_id"]:
            try: self.sup_combo.set_selected_id(p["partner_id"]); self._on_supplier_change()
            except Exception as e:
                print(f"[Analytic Init Error]: {e}")
        if p["journal_id"]:
            for k, v in self._journal_map.items():
                if v == p["journal_id"]: self.journal_var.set(k); break
        if p["bank_id"]:
            for k, v in self._bank_map.items():
                if v == p["bank_id"]: self.bank_var.set(k); break
        if p["invoice_id"]:
            for label, iid in self._invoice_map.items():
                if iid == p["invoice_id"]: self.inv_var.set(label); break

    def _disable_for_readonly(self):
        for w in self.winfo_children(): self._dis_recursive(w)

    def _dis_recursive(self, widget):
        try:
            cls = widget.winfo_class()
            if cls in ("Entry", "TEntry", "Text"): widget.configure(state="disabled", bg="#f0f0f0")
            elif cls == "TCombobox": widget.configure(state="disabled")
            elif cls == "Button":
                txt = str(widget.cget("text"))
                if any(k in txt for k in ["حفظ", "تأكيد", "Confirm", "Post", "💾", "✅"]):
                    widget.configure(state="disabled", bg="#CCCCCC", fg="#666666")
        except Exception: pass
        try:
            for child in widget.winfo_children(): self._dis_recursive(child)
        except Exception: pass

    def _load_data(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 AND is_active=1 AND type IN ('supplier', 'both') ORDER BY name", (self.company_id,))
        suppliers = cur.fetchall(); self._sup_map = {r["name"]: r["id"] for r in suppliers}
        try: self.sup_combo.set_items([(r["id"], r["name"]) for r in suppliers])
        except Exception: pass

        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name", (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}
        try:
            items = [(wid, name) for name, wid in self._wh_map.items()]
            self.wh_combo.set_items(items)
            if items: self.wh_combo.set_selected_id(items[0][0])
        except Exception: pass

        cur.execute("SELECT id, code, name, uom_id, cost FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code", (self.company_id,))
        self._item_map = {"{} - {}".format(r["code"], r["name"]): dict(r) for r in cur.fetchall()}
        cur.execute("SELECT id, code, name FROM uoms WHERE company_id=? AND is_deleted=0 ORDER BY id", (self.company_id,))
        self._uom_map = {"{} - {}".format(r["code"], r["name"]): r["id"] for r in cur.fetchall()}
        
        cur.execute("SELECT id, code, name, rate, tax_type FROM taxes WHERE company_id=? AND is_deleted=0 ORDER BY id", (self.company_id,))
        self._tax_map = {}
        for r in cur.fetchall():
            key = f"{r['name']} ({r['rate']}%)"
            self._tax_map[key] = {"id": r["id"], "code": r["code"], "rate": float(r["rate"]), "type": r["tax_type"]}
            
        conn.close()

    def _load(self, rid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM purchase_receipts WHERE id=?", (rid,))
        r = cur.fetchone()
        if not r: conn.close(); self.destroy(); return

        self.receipt_no_var.set(r["receipt_no"] or "")
        self.date_var.set(r["receipt_date"] or "")
        self.ref_var.set(r["reference"] or "")
        self.notes_text.insert("1.0", r["notes"] or "")

        for name, sid in self._sup_map.items():
            if sid == r["partner_id"]:
                try: self.sup_combo.set_selected_id(sid)
                except Exception: pass
                break
        for name, wid in self._wh_map.items():
            if wid == r["warehouse_id"]:
                try: self.wh_combo.set_selected_id(wid)
                except Exception: pass
                break

        cur.execute("SELECT prl.*, i.code, i.name AS item_name FROM purchase_receipt_lines prl JOIN items i ON prl.item_id = i.id WHERE prl.receipt_id=? ORDER BY prl.line_no", (rid,))
        self.lines = []
        for row in cur.fetchall():
            _tids = []
            if "tax_ids_json" in row.keys() and row["tax_ids_json"]:
                try: _tids = json.loads(row["tax_ids_json"])
                except: pass
            
            self.lines.append({
                "item_id": row["item_id"], "item_label": "{} - {}".format(row["code"], row["item_name"]),
                "quantity": float(row["quantity"] or 0), "uom_id": row["uom_id"],
                "unit_cost": float(row["unit_cost"] or 0), "description": row["description"] or "", "notes": row["notes"] or "",
                "analytic_account_id": (row["analytic_account_id"] if "analytic_account_id" in row.keys() else None),
                "tax_ids": _tids, "tax_ids_json": row["tax_ids_json"] if "tax_ids_json" in row.keys() else None,
                "is_vat_inclusive": row["is_vat_inclusive"] if "is_vat_inclusive" in row.keys() else 0,
            })
        conn.close(); self._render_lines()

    def _render_lines(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        total = 0.0
        for idx, l in enumerate(self.lines, 1):
            line_total = l["quantity"] * l["unit_cost"]; total += line_total
            uom_name = "-"
            for k, v in self._uom_map.items():
                if v == l.get("uom_id"): uom_name = k.split(" - ")[0]; break
            tax_labels = "-"
            if l.get("tax_ids"):
                labels = []
                for tid in l["tax_ids"]:
                    for k, v in self._tax_map.items():
                        if v["id"] == tid: labels.append(v["code"]); break
                tax_labels = ", ".join(labels)
                
            self.tree.insert("", "end", iid=str(idx), values=(
                idx, l["item_label"], "{:,.2f}".format(l["quantity"]), uom_name,
                "{:,.2f}".format(l["unit_cost"]), "{:,.2f}".format(line_total), tax_labels,
            ))
        self.lbl_total.config(text="إجمالي التكلفة: {:,.2f}".format(total))

    def _add_line(self):
        wh_id = None
        try: wh_id = self.wh_combo.get_selected_id()
        except Exception: pass
        ReceiptLineDialog(self, self._item_map, self._uom_map, self._tax_map, self._on_line_saved, wh_id=wh_id)

    def _edit_line(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            wh_id = None
            try: wh_id = self.wh_combo.get_selected_id()
            except Exception: pass
            ReceiptLineDialog(self, self._item_map, self._uom_map, self._tax_map, self._on_line_saved, edit_index=idx, initial=self.lines[idx], wh_id=wh_id)

    def _on_line_saved(self, data, edit_index=None):
        if edit_index is not None: self.lines[edit_index] = data
        else: self.lines.append(data)
        self._render_lines()

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self):
            del self.lines[idx]; self._render_lines()

    def _save(self, status):
        sid = self.sup_combo.get_selected_id()
        if not sid: return messagebox.showwarning("تنبيه", "اختر المورد", parent=self)
        wh_id = self.wh_combo.get_selected_id()
        if not wh_id: return messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
        if not self.lines: return messagebox.showwarning("تنبيه", "أضف سطراً واحداً على الأقل", parent=self)

        notes = self.notes_text.get("1.0", "end").strip()
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.receipt_id:
                cur.execute("UPDATE purchase_receipts SET receipt_date=?, partner_id=?, warehouse_id=?, reference=?, notes=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (self.date_var.get(), sid, wh_id, self.ref_var.get() or None, notes or None, self.receipt_id))
                rid = self.receipt_id
                cur.execute("DELETE FROM purchase_receipt_lines WHERE receipt_id=?", (rid,))
            else:
                cur.execute("INSERT INTO purchase_receipts (company_id, receipt_no, receipt_date, partner_id, warehouse_id, reference, notes, status) VALUES (?,?,?,?,?,?,?,'draft')", (self.company_id, self.receipt_no_var.get(), self.date_var.get(), sid, wh_id, self.ref_var.get() or None, notes or None))
                rid = cur.lastrowid
                self.return_id = rid

            for idx, l in enumerate(self.lines, 1):
                _tid = l.get("tax_ids", [None])[0] if l.get("tax_ids") else None
                _tjson = l.get("tax_ids_json")
                _is_vat_inc = l.get("is_vat_inclusive", 0)
                cur.execute("INSERT INTO purchase_receipt_lines (receipt_id, line_no, item_id, description, quantity, uom_id, unit_cost, total_cost, notes, analytic_account_id, tax_id, tax_ids_json, is_vat_inclusive) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (rid, idx, l["item_id"], l.get("description", ""), l["quantity"], l.get("uom_id"), l["unit_cost"], l["quantity"] * l["unit_cost"], l.get("notes") or None, l.get("analytic_account_id"), _tid, _tjson, _is_vat_inc))

            conn.commit(); conn.close()

            if status == "posted":
                try:
                    from core.accounting_engine import post_purchase_receipt
                    post_purchase_receipt(rid, self.company_id)
                    messagebox.showinfo("تم", "تم الحفظ والترحيل بنجاح", parent=self); self.destroy(); self.on_save(); return
                except Exception as e:
                    messagebox.showerror("خطأ في الترحيل", f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}", parent=self); self.destroy(); self.on_save(); return

            messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self); self.destroy(); self.on_save()
        except Exception as e:
            try: conn.rollback(); conn.close()
            except Exception: pass
            messagebox.showerror("خطأ", str(e), parent=self)

class ReceiptLineDialog(tk.Toplevel):
    def __init__(self, parent, item_map, uom_map, tax_map, on_save, edit_index=None, initial=None, wh_id=None):
        super().__init__(parent)
        self.uom_map = uom_map
        self.tax_map = tax_map
        self.on_save = on_save; self.edit_index = edit_index
        self.initial = initial or {}; self.wh_id = wh_id

        if wh_id:
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT i.id, i.code, i.name, i.uom_id, i.cost FROM items i LEFT JOIN warehouse_stock ws ON ws.item_id = i.id AND ws.warehouse_id = ? WHERE i.company_id = (SELECT company_id FROM warehouses WHERE id=?) AND i.is_deleted = 0 AND i.is_active = 1 ORDER BY i.code", (wh_id, wh_id))
            filtered = {}
            for r in cur.fetchall():
                label = "{} - {}".format(r["code"], r["name"]); filtered[label] = dict(r)
            conn.close(); self.item_map = filtered if filtered else item_map
        else: self.item_map = item_map

        c = get_colors()
        setup_dynamic_window(self, "سطر استلام" if edit_index is None else "تعديل سطر", 700, 550)
        self.configure(bg=c["bg"]); self.transient(parent); self.grab_set()

        self._build(c)
        if self.initial: self._load_initial()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15); r = 0
        tk.Label(f, text="الصنف *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=50)
        self.item_combo.set_items([(info["id"], label) for label, info in self.item_map.items()])
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change()); r += 1

        tk.Label(f, text="الوصف:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=50, height=2); self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6); r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value="1"); tk.Entry(f, textvariable=self.qty_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.uom_var = tk.StringVar()
        ttk.Combobox(f, textvariable=self.uom_var, values=list(self.uom_map.keys()), state="readonly", width=20).grid(row=r, column=3, sticky="w", padx=5, pady=6); r += 1

        tk.Label(f, text="تكلفة الوحدة *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.cost_var = tk.StringVar(value="0"); tk.Entry(f, textvariable=self.cost_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6); r += 1

        self.vat_inclusive_var = tk.IntVar(value=1 if self.initial.get("is_vat_inclusive") else 0)
        tk.Checkbutton(f, text="💰 السعر شامل الضريبة", variable=self.vat_inclusive_var, bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=2); r += 1

        tk.Label(f, text="الضرائب:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.tax_listbox = tk.Listbox(f, selectmode="multiple", height=4, width=50, exportselection=False)
        self.tax_listbox.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self._tax_items = []
        for tax_label, tax_info in self.tax_map.items():
            display = f"{tax_info['code']} ({tax_info['rate']}%) - {tax_label}"
            self._tax_items.append((tax_info["id"], display))
            self.tax_listbox.insert("end", display)
        r += 1

        
        tk.Label(f, text="مركز التكلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.analytic_var = tk.StringVar()
        self.analytic_combo = ttk.Combobox(f, textvariable=self.analytic_var, width=37)
        self.analytic_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        
        # === DIRECT DB FETCH (BULLETPROOF) ===
        self._analytic_map = {"": None}
        try:
            from core.db import get_conn
            _c = get_conn(); _cur = _c.cursor()
            _cur.execute("SELECT id, name FROM analytic_accounts WHERE company_id=1 AND is_deleted=0")
            _rows = _cur.fetchall()
            _c.close()
            _vals = [""]
            for _r in _rows:
                self._analytic_map[_r["name"]] = _r["id"]
                _vals.append(_r["name"])
            self.analytic_combo["values"] = _vals
        except Exception as e:
            print(f"[Analytic DB Error]: {e}")
        r += 1


        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.notes_text = tk.Text(f, width=50, height=2); self.notes_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6); r += 1

        btn = tk.Frame(f, bg=c["bg"]); btn.grid(row=r, column=0, columnspan=4, pady=15)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_initial(self):
        if self.initial.get("item_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["item_id"]: self.item_combo.set(label); break
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]: self.uom_var.set(k); break
        if self.initial.get("description"): self.desc_text.insert("1.0", self.initial["description"])
        if self.initial.get("notes"): self.notes_text.insert("1.0", self.initial["notes"])
        self.qty_var.set(str(self.initial.get("quantity", 1)))
        self.cost_var.set(str(self.initial.get("unit_cost", 0)))
        
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]: 
                    self.uom_var.set(k); 
                    break
                    
        selected_taxes = set(self.initial.get("tax_ids", []))
        for i, (tid, _) in enumerate(self._tax_items):
            if tid in selected_taxes:
                self.tax_listbox.selection_set(i)

        _aid = self.initial.get("analytic_account_id")
        if _aid and hasattr(self, "_analytic_map"):
            for _name, _id in self._analytic_map.items():
                if str(_id) == str(_aid):
                    self.analytic_var.set(_name)
                    break

    def _on_item_change(self):
        iid = self.item_combo.get_selected_id()
        if not iid: return
        
        # Direct DB fetch for guaranteed accuracy
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT cost, uom_id FROM items WHERE id=?", (iid,))
        r = cur.fetchone()
        if r:
            if not self.cost_var.get() or self.cost_var.get() == "0":
                self.cost_var.set(str(r["cost"] or 0))
            if r["uom_id"]:
                for k, v in self.uom_map.items():
                    if v == r["uom_id"]:
                        self.uom_var.set(k)
                        break
        conn.close()

    def _save(self):
        iid = self.item_combo.get_selected_id()
        if not iid: return messagebox.showwarning("تنبيه", "اختر الصنف", parent=self)
        try:
            qty = float(self.qty_var.get() or 0); cost = float(self.cost_var.get() or 0)
        except (ValueError, TypeError):
            return messagebox.showwarning("تنبيه", "قيم غير صحيحة", parent=self)
        if qty <= 0: return messagebox.showwarning("تنبيه", "الكمية > 0", parent=self)

        label = ""
        for lbl, info in self.item_map.items():
            if info["id"] == iid: label = lbl; break

        data = {
            "item_id": iid, "item_label": label, "quantity": qty,
            "uom_id": self.uom_map.get(self.uom_var.get()), "unit_cost": cost,
            "description": self.desc_text.get("1.0", "end").strip(), "notes": self.notes_text.get("1.0", "end").strip(),
            "analytic_account_id": getattr(self, "_analytic_map", {}).get(getattr(self, "analytic_var", tk.StringVar()).get()),
            "tax_ids": [self._tax_items[i][0] for i in self.tax_listbox.curselection()],
            "is_vat_inclusive": 1 if self.vat_inclusive_var.get() else 0,
        }
        data["tax_ids_json"] = json.dumps(data["tax_ids"]) if data["tax_ids"] else None
        self.on_save(data, self.edit_index); self.destroy()
# ═══════════════════════════════════════════════════════════
# DIALOG: PURCHASE INVOICE
# ═══════════════════════════════════════════════════════════
class PurchaseInvoiceDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, invoice_id=None, read_only=False):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save
        self.invoice_id = invoice_id; self.read_only = read_only
        self.lines = []
        self._sup_map = {}; self._wh_map = {}; self._item_map = {}
        self._uom_map = {}; self._tax_map = {}; self._journal_map = {}
        self._receipt_map = {}; self._all_receipts_by_supplier = {}

        c = get_colors()
        self.title("تعديل فاتورة شراء" if invoice_id else "فاتورة شراء جديدة")
        sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
        width = min(int(sw * 0.85), 1400); height = min(int(sh * 0.85), 800)
        self.geometry(f"{width}x{height}+{max(0,(sw-width)//2)}+{max(0,(sh-height)//2)}")
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set(); self.minsize(1000, 600)

        self._build(c); self._load_data()
        if invoice_id: self._load_invoice(invoice_id)
        else: self._init_new()

    def _build(self, c):
        btn_frame = tk.Frame(self, bg=c["bg"], height=60)
        btn_frame.pack(side="bottom", fill="x", pady=8); btn_frame.pack_propagate(False)
        if not self.read_only:
            make_button(btn_frame, "💾 حفظ مسودة", lambda: self._action_save("draft"), "primary", 14).pack(side="left", padx=8)
            make_button(btn_frame, "✅ تأكيد", lambda: self._action_save("posted"), "success", 14).pack(side="left", padx=8)
        else:
            tk.Label(btn_frame, text="⚠️ وضع المراجعة فقط", bg=c["bg"], fg="red", font=("Arial", 12, "bold")).pack(side="left", padx=10)
            make_button(btn_frame, "🔄 عكس القيد", self._action_reverse, "warning", 18).pack(side="left", padx=8)
        make_button(btn_frame, "❌ إلغاء", self._action_cancel, "danger", 12).pack(side="left", padx=8)
        make_button(btn_frame, "✖️ إغلاق", self.destroy, "danger", 11).pack(side="right", padx=8)

        main = tk.Frame(self, bg=c["bg"]); main.pack(fill="both", expand=True, padx=10, pady=5)
        hf = tk.LabelFrame(main, text=" بيانات فاتورة الشراء ", bg=c["bg"], fg=c["primary"], padx=8, pady=6); hf.pack(fill="x", padx=10, pady=5)

        tk.Label(hf, text="المورد *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=3, pady=3)
        self.sup_combo = SearchableCombobox(hf, width=28)
        self.sup_combo.grid(row=0, column=1, columnspan=3, sticky="w", padx=3, pady=3)
        self.sup_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh_receipts_for_supplier())

        tk.Label(hf, text="رقم الفاتورة:", bg=c["bg"]).grid(row=0, column=4, sticky="e", padx=3, pady=3)
        self.inv_no_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.inv_no_var, width=14, state="readonly").grid(row=0, column=5, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="رقم المورد:", bg=c["bg"]).grid(row=0, column=6, sticky="e", padx=3, pady=3)
        self.sup_ref_var = tk.StringVar()
        tk.Entry(hf, textvariable=self.sup_ref_var, width=14).grid(row=0, column=7, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=3, pady=3)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(hf, textvariable=self.date_var, width=14).grid(row=1, column=1, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="الاستحقاق:", bg=c["bg"]).grid(row=1, column=2, sticky="e", padx=3, pady=3)
        self.due_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(hf, textvariable=self.due_date_var, width=14).grid(row=1, column=3, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="العملة:", bg=c["bg"]).grid(row=1, column=4, sticky="e", padx=3, pady=3)
        self.currency_var = tk.StringVar(value="EGP")
        self.curr_combo = ttk.Combobox(hf, textvariable=self.currency_var, values=["EGP", "USD", "EUR"], state="readonly", width=8)
        self.curr_combo.grid(row=1, column=5, sticky="w", padx=3, pady=3)
        self.curr_combo.bind("<<ComboboxSelected>>", lambda e: self._fetch_exchange_rate())

        tk.Label(hf, text="سعر الصرف:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=2, column=5, sticky="e", padx=3, pady=3)
        self.exchange_rate_var = tk.StringVar(value="1.0")
        tk.Entry(hf, textvariable=self.exchange_rate_var, width=10).grid(row=2, column=6, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="المخزن *:", bg=c["bg"]).grid(row=1, column=6, sticky="e", padx=3, pady=3)
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(hf, textvariable=self.wh_var, state="readonly", width=16)
        self.wh_combo.grid(row=1, column=7, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="اليومية *:", bg=c["bg"]).grid(row=2, column=0, sticky="e", padx=3, pady=3)
        self.journal_var = tk.StringVar()
        self.journal_combo = ttk.Combobox(hf, textvariable=self.journal_var, state="readonly", width=24)
        self.journal_combo.grid(row=2, column=1, columnspan=2, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="طريقة الدفع:", bg=c["bg"]).grid(row=2, column=3, sticky="e", padx=3, pady=3)
        self.pay_type_var = tk.StringVar(value="credit")
        ttk.Combobox(hf, textvariable=self.pay_type_var, values=["credit", "cash"], state="readonly", width=14).grid(row=2, column=4, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="إذن الاستلام:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=3, column=0, sticky="e", padx=3, pady=3)
        self.receipt_var = tk.StringVar()
        self.receipt_combo = ttk.Combobox(hf, textvariable=self.receipt_var, state="readonly", width=40)
        self.receipt_combo.grid(row=3, column=1, columnspan=3, sticky="w", padx=3, pady=3)
        self.receipt_combo.bind("<<ComboboxSelected>>", lambda e: self._on_receipt_change())

        tk.Label(hf, text="مصاريف إضافية:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=4, column=0, sticky="e", padx=3, pady=3)
        self.extra_var = tk.StringVar(value="0")
        tk.Entry(hf, textvariable=self.extra_var, width=15).grid(row=4, column=1, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="يتحملها:", bg=c["bg"]).grid(row=4, column=2, sticky="e", padx=3, pady=3)
        self.bearer_var = tk.StringVar(value="company")
        ttk.Combobox(hf, textvariable=self.bearer_var, values=["company", "supplier"], state="readonly", width=12).grid(row=4, column=3, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="طريقة دفع المصاريف:", bg=c["bg"]).grid(row=4, column=4, sticky="e", padx=3, pady=3)
        self.exp_pay_type_var = tk.StringVar(value="cash")
        ttk.Combobox(hf, textvariable=self.exp_pay_type_var, values=["cash", "credit"], state="readonly", width=12).grid(row=4, column=5, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="توزيع المصاريف:", bg=c["bg"]).grid(row=4, column=6, sticky="e", padx=3, pady=3)
        self.dist_method_var = tk.StringVar(value="by_value")
        ttk.Combobox(hf, textvariable=self.dist_method_var, values=["by_value", "by_qty"], state="readonly", width=12).grid(row=4, column=7, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="حساب المصروف:", bg=c["bg"]).grid(row=5, column=0, sticky="e", padx=3, pady=3)
        self.exp_acc_combo = SearchableCombobox(hf, width=20)
        self.exp_acc_combo.grid(row=5, column=1, columnspan=2, sticky="w", padx=3, pady=3)

        tk.Label(hf, text="مورد المصروف:", bg=c["bg"]).grid(row=5, column=3, sticky="e", padx=3, pady=3)
        self.exp_sup_combo = SearchableCombobox(hf, width=25)
        self.exp_sup_combo.grid(row=5, column=4, columnspan=2, sticky="w", padx=3, pady=3)

        tb = tk.Frame(main, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=5)
        make_button(tb, "➕ إضافة صنف", self._add_line, "success", 14).pack(side="left", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12).pack(side="left", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12).pack(side="left", padx=3)

        tree_frame = tk.Frame(main, bg=c["bg"]); tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الصنف", "الكمية", "الوحدة", "السعر", "الخصم %", "الضرائب", "شامل", "المجموع")
        self.tree = make_tree(tree_frame, cols, [30, 200, 65, 65, 90, 65, 130, 50, 110], 6)
        self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_line())

        bottom_nb = ttk.Notebook(main); bottom_nb.pack(fill="both", expand=True, padx=10, pady=5)

        tax_tab = tk.Frame(bottom_nb, bg=c["bg"]); bottom_nb.add(tax_tab, text="📊 الضرائب")
        self.tax_tree = make_tree(tax_tab, ("#", "الضريبة", "النوع", "النسبة", "الأساس", "المبلغ"), [35, 200, 80, 70, 110, 110], 5)
        self.tax_tree.pack(fill="both", expand=True, side="right")

        ji_tab = tk.Frame(bottom_nb, bg=c["bg"]); bottom_nb.add(ji_tab, text="📋 القيود")
        self.ji_tree = make_tree(ji_tab, ("#", "الحساب", "الشريك", "مدين", "دائن", "البيان"), [35, 200, 150, 100, 100, 180], 5)
        self.ji_tree.pack(fill="both", expand=True, side="right")

        oi_tab = tk.Frame(bottom_nb, bg=c["bg"]); bottom_nb.add(oi_tab, text="📝 ملاحظات")
        tk.Label(oi_tab, text="ملاحظات داخلية:", bg=c["bg"]).pack(anchor="e", pady=3)
        self.narration_text = tk.Text(oi_tab, width=80, height=3); self.narration_text.pack(anchor="e", pady=3)

        totals_frame = tk.Frame(main, bg=c["bg"], height=90); totals_frame.pack(fill="x", side="bottom", padx=10, pady=5); totals_frame.pack_propagate(False)
        tf = tk.LabelFrame(totals_frame, text=" الإجماليات ", bg=c["bg"], fg=c["primary"], padx=15, pady=8); tf.pack(fill="both", expand=True, padx=5)

        left_tf = tk.Frame(tf, bg=c["bg"]); left_tf.pack(side="right", fill="both", expand=True)
        row1 = tk.Frame(left_tf, bg=c["bg"]); row1.pack(fill="x", pady=2)
        self.lbl_untaxed = tk.Label(row1, text="قبل الضريبة: 0.00", bg=c["bg"], font=("Arial", 10), anchor="e"); self.lbl_untaxed.pack(side="right", padx=10)
        self.lbl_tax = tk.Label(row1, text="Tax: 0.00", bg=c["bg"], font=("Arial", 10), anchor="e"); self.lbl_tax.pack(side="right", padx=10)
        row2 = tk.Frame(left_tf, bg=c["bg"]); row2.pack(fill="x", pady=2)
        self.lbl_total = tk.Label(row2, text="Total: 0.00", bg=c["bg"], font=("Arial", 14, "bold"), fg=c["primary"], anchor="e"); self.lbl_total.pack(side="right", padx=10)

        right_tf = tk.Frame(tf, bg=c["bg"]); right_tf.pack(side="left", padx=20)
        row3 = tk.Frame(right_tf, bg=c["bg"]); row3.pack(fill="x", pady=2)
        tk.Label(row3, text="المدفوع:", bg=c["bg"], font=("Arial", 10)).pack(side="right", padx=5)
        self.paid_var = tk.StringVar(value="0"); tk.Entry(row3, textvariable=self.paid_var, width=12, font=("Arial", 10)).pack(side="right")
        self.lbl_due = tk.Label(right_tf, text="المتبقي: 0.00", bg=c["bg"], fg=c["danger"], font=("Arial", 12, "bold")); self.lbl_due.pack(anchor="e", pady=2)

    # ... (باقي دوال PurchaseInvoiceDialog سيتم إرسالها في الجزء الأخير 5/5)
    def _load_data(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 AND is_active=1 AND type IN ('supplier', 'both') ORDER BY name", (self.company_id,))
        suppliers = cur.fetchall(); self._sup_map = {r["name"]: r["id"] for r in suppliers}
        self.sup_combo.set_items([(r["id"], r["name"]) for r in suppliers])

        cur.execute("SELECT id, name FROM warehouses WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name", (self.company_id,))
        self._wh_map = {r["name"]: r["id"] for r in cur.fetchall()}; self.wh_combo["values"] = list(self._wh_map.keys())
        if self._wh_map:
            default_wh = list(self._wh_map.keys())[0]
            for name in self._wh_map.keys():
                if "خام" in name or "raw" in name.lower():
                    default_wh = name
                    break
            self.wh_combo.set(default_wh)

        cur.execute("SELECT id, code, name, has_serial, stock, uom_id, price, cost, tax_id FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code", (self.company_id,))
        self._item_map = {}
        for r in cur.fetchall():
            self._item_map[f"{r['code']} - {r['name']}"] = {
                "id": r["id"], "code": r["code"], "name": r["name"], "has_serial": int(r["has_serial"] or 0),
                "stock": float(r["stock"] or 0), "uom_id": r["uom_id"], "price": float(r["price"] or 0),
                "cost": float(r["cost"] or 0), "default_tax_id": r["tax_id"],
            }

        cur.execute("SELECT id, code, name FROM uoms WHERE company_id=? AND is_deleted=0 ORDER BY id", (self.company_id,))
        self._uom_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}

        cur.execute("SELECT id, code, name, rate, tax_type FROM taxes WHERE company_id=? AND is_deleted=0 ORDER BY id", (self.company_id,))
        self._tax_map = {f"{r['name']} ({r['rate']}%)": {"id": r["id"], "code": r["code"], "rate": float(r["rate"]), "type": r["tax_type"]} for r in cur.fetchall()}

        cur.execute("SELECT id, code, name FROM chart_of_accounts WHERE company_id=? AND account_type='expense' AND is_group=0", (self.company_id,))
        try: self.exp_acc_combo.set_items([(r["id"], f"{r['code']} - {r['name']}") for r in cur.fetchall()])
        except Exception: pass

        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND type IN ('supplier', 'both')", (self.company_id,))
        try: self.exp_sup_combo.set_items([(r["id"], r["name"]) for r in cur.fetchall()])
        except Exception: pass

        cur.execute("SELECT id, code, name FROM journals WHERE company_id=? AND is_deleted=0 AND journal_type IN ('purchase', 'general') ORDER BY code", (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()};         self.journal_combo["values"] = list(self._journal_map.keys())
        if self._journal_map:
            _first = list(self._journal_map.keys())[0]
            for _k in self._journal_map.keys():
                if "PUR" in _k:
                    _first = _k
                    break
            self.journal_combo.set(_first)

        try:
            cur.execute("SELECT pr.id, pr.receipt_no, p.name AS partner_name, pr.receipt_date, pr.partner_id FROM purchase_receipts pr LEFT JOIN partners p ON pr.partner_id = p.id LEFT JOIN purchase_invoices pi ON pi.receipt_id = pr.id AND pi.is_deleted = 0 WHERE pr.company_id = ? AND pr.is_deleted = 0 AND pr.status = 'posted' AND (pi.id IS NULL OR pi.id = ?) ORDER BY pr.id DESC", (self.company_id, self.invoice_id or -1))
            self._all_receipts_by_supplier = {}
            for r in cur.fetchall():
                label = f"{r['receipt_no']} - {r['partner_name'] or '-'} ({r['receipt_date'] or '-'})"
                self._all_receipts_by_supplier.setdefault(r["partner_id"], []).append((label, r["id"]))
            self._receipt_map = {"": None}; self.receipt_combo["values"] = [""]
        except Exception:
            self._all_receipts_by_supplier = {}; self._receipt_map = {"": None}; self.receipt_combo["values"] = [""]
        conn.close()

    def _init_new(self):
        try: self.inv_no_var.set(generate_code_safe("purchase_invoices", "PINV-", self.company_id, pad=4))
        except Exception: self.inv_no_var.set(f"PINV-{datetime.now().strftime('%Y%m%d%H%M%S')}")
        self._calc()

    def _load_invoice(self, iid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM purchase_invoices WHERE id=?", (iid,)); inv = cur.fetchone()
        if not inv: conn.close(); self.destroy(); return

        self.inv_no_var.set(inv["invoice_no"] or ""); self.sup_ref_var.set(inv["supplier_ref"] or "")
        self.date_var.set(inv["invoice_date"] or ""); self.due_date_var.set(inv["due_date"] or "")
        self.currency_var.set(inv["currency"] or "EGP")
        self.exchange_rate_var.set(str(inv["exchange_rate"] or 1.0)); self.pay_type_var.set(inv["payment_type"] or "credit")
        self.paid_var.set(str(inv["paid_amount"] or 0))
        if inv["partner_id"]: self.sup_combo.set_selected_id(inv["partner_id"])

        if "receipt_id" in inv.keys() and inv["receipt_id"]:
            self._refresh_receipts_for_supplier()
            for label, rid in getattr(self, "_receipt_map", {}).items():
                if rid == inv["receipt_id"]: 
                    self.receipt_var.set(label)
                    break
        if "extra_expenses" in inv.keys(): self.extra_var.set(str(inv["extra_expenses"] or 0))
        if "expense_bearer" in inv.keys() and inv["expense_bearer"]: self.bearer_var.set(inv["expense_bearer"])
        if "expenses_payment_type" in inv.keys() and inv["expenses_payment_type"]: self.exp_pay_type_var.set(inv["expenses_payment_type"])
        if "distribution_method" in inv.keys() and inv["distribution_method"]: self.dist_method_var.set(inv["distribution_method"])

        for k, v in self._wh_map.items():
            if v == inv["warehouse_id"]: self.wh_var.set(k); break
        if inv["journal_id"]:
            for k, v in self._journal_map.items():
                if v == inv["journal_id"]: self.journal_var.set(k); break

        cur.execute("SELECT pil.*, i.code AS item_code, i.name AS item_name FROM purchase_invoice_lines pil JOIN items i ON pil.item_id = i.id WHERE pil.invoice_id=? ORDER BY pil.line_no", (iid,))
        self.lines = []
        for row in cur.fetchall():
            tax_ids = []
            if "tax_ids_json" in row.keys() and row["tax_ids_json"]:
                try: tax_ids = json.loads(row["tax_ids_json"])
                except Exception: tax_ids = []
            if not tax_ids and row["tax_id"]: tax_ids = [row["tax_id"]]
            self.lines.append({
                "item_id": row["item_id"], "code": row["item_code"], "name": row["item_name"],
                "description": row["description"] if "description" in row.keys() else "",
                "qty": float(row["quantity"] or 0), "uom_id": row["uom_id"], "price": float(row["unit_price"] or 0),
                "disc_pct": float(row["discount_percent"] or 0), "tax_ids": tax_ids,
                "tax_ids_json": json.dumps(tax_ids) if tax_ids else None,
                "is_vat_inclusive": int(row["is_vat_inclusive"] or 0) if "is_vat_inclusive" in row.keys() else 0,
                "analytic_account_id": (row["analytic_account_id"] if "analytic_account_id" in row.keys() else None),
            })
        conn.close(); self._render_lines(); self._calc(); self._load_journal_items(iid)

    def _load_journal_items(self, iid):
        for r in self.ji_tree.get_children(): self.ji_tree.delete(r)
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT jl.id, jl.debit, jl.credit, jl.description, coa.code AS account_code, coa.name AS account_name, p.name AS partner_name FROM journal_lines jl JOIN journal_entries je ON jl.entry_id = je.id JOIN chart_of_accounts coa ON jl.account_id = coa.id LEFT JOIN partners p ON jl.partner_id = p.id WHERE je.source_type='purchase_invoice' AND je.source_id=?", (iid,))
        for idx, row in enumerate(cur.fetchall(), 1):
            self.ji_tree.insert("", "end", values=(idx, f"{row['account_code']} - {row['account_name']}", row["partner_name"] or "-", f"{row['debit']:,.2f}" if row["debit"] > 0 else "", f"{row['credit']:,.2f}" if row["credit"] > 0 else "", row["description"] or ""))
        conn.close()

    def _render_lines(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        for idx, line in enumerate(self.lines, 1):
            subtotal = self._line_subtotal(line); uom_name = self._uom_name(line.get("uom_id")); tax_labels = self._tax_labels(line.get("tax_ids", []))
            inc_flag = "✓" if line.get("is_vat_inclusive") else ""
            self.tree.insert("", "end", iid=str(idx), values=(idx, line.get("name", ""), f"{line['qty']:,.2f}", uom_name, f"{line['price']:,.2f}", f"{line.get('disc_pct', 0):.2f}%", tax_labels, inc_flag, f"{subtotal:,.2f}"))

    def _uom_name(self, uom_id):
        if not uom_id: return "-"
        for k, v in self._uom_map.items():
            if v == uom_id: return k.split(" - ")[0]
        return "-"

    def _tax_labels(self, tax_ids):
        if not tax_ids: return "-"
        labels = []
        for tid in tax_ids:
            for k, v in self._tax_map.items():
                if v["id"] == tid: labels.append(v["code"]); break
        return ", ".join(labels) if labels else "-"

    def _line_subtotal(self, line):
        base = line["qty"] * line["price"]; disc_pct = line.get("disc_pct", 0); disc = base * (disc_pct / 100.0); net = base - disc
        if line.get("is_vat_inclusive"): return net
        return net

    def _refresh_receipts_for_supplier(self):
        if not hasattr(self, "_all_receipts_by_supplier"): return
        pid = self.sup_combo.get_selected_id()
        if not pid:
            self.receipt_combo["values"] = [""]; self.receipt_var.set(""); self._receipt_map = {"": None}; return
        receipts = self._all_receipts_by_supplier.get(pid, []); self._receipt_map = {"": None}; values = [""]
        for label, rid in receipts: self._receipt_map[label] = rid; values.append(label)
        self.receipt_combo["values"] = values; self.receipt_var.set("")

    def _on_receipt_change(self):
        label = self.receipt_var.get(); receipt_id = self._receipt_map.get(label)
        if not receipt_id: return
        if self.lines and not messagebox.askyesno("تأكيد", "استيراد السطور من الاستلام؟ (سيتم استبدال السطور الحالية)", parent=self): return
        conn = get_conn(); cur = conn.cursor()
        try:
            cur.execute("SELECT prl.*, i.code, i.name AS item_name FROM purchase_receipt_lines prl JOIN items i ON prl.item_id = i.id WHERE prl.receipt_id = ? ORDER BY prl.line_no", (receipt_id,))
            self.lines = []
            for row in cur.fetchall():
                self.lines.append({
                    "item_id": row["item_id"], "code": row["code"], "name": row["item_name"], "description": (row["description"] if "description" in row.keys() else "") or "",
                    "qty": float(row["quantity"] or 0), "uom_id": row["uom_id"], "price": float(row["unit_cost"] or 0),
                    "disc_pct": 0, "tax_ids": [], "tax_ids_json": None, "is_vat_inclusive": 0,
                    "analytic_account_id": (row["analytic_account_id"] if "analytic_account_id" in row.keys() else None),
                })
        finally: conn.close()
        self._render_lines(); self._calc()

    def _add_line(self):
        PurchaseInvoiceLineDialog(self, self.company_id, self._item_map, self._uom_map, self._tax_map, self._on_line_saved)

    def _on_line_saved(self, line_data, edit_index=None):
        if edit_index is not None: self.lines[edit_index] = line_data
        else: self.lines.append(line_data)
        self._render_lines(); self._calc()

    def _edit_line(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines):
            PurchaseInvoiceLineDialog(self, self.company_id, self._item_map, self._uom_map, self._tax_map, self._on_line_saved, edit_index=idx, initial=self.lines[idx])

    def _delete_line(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if not messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self): return
        del self.lines[idx]; self._render_lines(); self._calc()

    def _calculate_totals(self):
        untaxed = 0.0
        total_tax = 0.0
        tax_breakdown = {}
        
        conn = get_conn()
        cur = conn.cursor()

        for l in self.lines:
            line_dict = {
                "quantity": l["qty"],
                "unit_price": l["price"],
                "discount_percent": l.get("disc_pct", 0),
                "is_vat_inclusive": l.get("is_vat_inclusive", 0),
            }
            taxes = _load_taxes(cur, l.get("tax_ids", []))
            calc = _calculate_line_taxes(line_dict, taxes)
            
            untaxed += calc["base_amount"]
            total_tax += calc["total_tax"]
            
            for br in calc["breakdown"]:
                tid = br["tax_id"]
                if tid not in tax_breakdown:
                    tax_breakdown[tid] = {"name": br["code"], "type": br["type"], "rate": br["rate"], "base": 0.0, "amount": 0.0}
                tax_breakdown[tid]["base"] += br["base"]
                tax_breakdown[tid]["amount"] += br["amount"]
                
        conn.close()

        total_gross = untaxed + total_tax
        return untaxed, total_tax, total_gross, tax_breakdown

    def _calc(self):
        untaxed, total_tax, total, tax_breakdown = self._calculate_totals()
        try: paid = float(self.paid_var.get() or 0)
        except (ValueError, TypeError): paid = 0.0
        due = total - paid
        self.lbl_untaxed.config(text=f"قبل الضريبة: {untaxed:,.2f}"); self.lbl_tax.config(text=f"Tax: {total_tax:,.2f}")
        self.lbl_total.config(text=f"Total: {total:,.2f}"); self.lbl_due.config(text=f"المتبقي: {due:,.2f}")
        self._render_tax_totals(tax_breakdown); self._preview_journal_items()

    def _render_tax_totals(self, tax_breakdown):
        for r in self.tax_tree.get_children(): self.tax_tree.delete(r)
        for idx, (tid, info) in enumerate(tax_breakdown.items(), 1):
            self.tax_tree.insert("", "end", values=(idx, info["name"], info["type"], f"{info['rate']:.2f}%", f"{info['base']:,.2f}", f"{info['amount']:,.2f}"))

    def _preview_journal_items(self):
        if not hasattr(self, "ji_tree"): return
        for r in self.ji_tree.get_children(): self.ji_tree.delete(r)
        if not self.lines: return
        try:
            untaxed, total_tax, total, _ = self._calculate_totals()
            from core.accounting_engine import get_mapping
            inv_acc = get_mapping("inventory_account", self.company_id); ap_acc = get_mapping("ap_account", self.company_id); vat_in_acc = get_mapping("vat_input_account", self.company_id)
            idx = 1
            if inv_acc and untaxed > 0.01: self.ji_tree.insert("", "end", values=(idx, "113000 - المخزون", "-", f"{untaxed:,.2f}", "", "مخزون (متوقع)")); idx += 1
            if vat_in_acc and total_tax > 0.01: self.ji_tree.insert("", "end", values=(idx, "114000 - ضريبة المدخلات", "-", f"{total_tax:,.2f}", "", "ضريبة مدخلات (متوقع)")); idx += 1
            if ap_acc and total > 0.01: self.ji_tree.insert("", "end", values=(idx, "211000 - الموردون", "-", "", f"{total:,.2f}", "مورد (متوقع)"))
        except Exception as e: print(f"[!] preview error: {e}")

    def _action_save(self, status): self._save_impl(status)

    def _action_reverse(self):
        if not self.invoice_id: return
        from tkinter import simpledialog
        pwd = simpledialog.askstring("موافقة المدير", "أدخل كلمة مرور المدير:", show="*", parent=self)
        if not pwd: return
        if pwd != "admin": return messagebox.showerror("خطأ", "كلمة المرور غير صحيحة.", parent=self)
        if not messagebox.askyesno("تأكيد", "عكس قيد الفاتورة وإرجاعها لمسودة؟", parent=self): return
        try:
            from core.accounting_engine import reverse_entry
            conn = get_conn(); cur = conn.cursor()
            cur.execute("SELECT journal_entry_id FROM purchase_invoices WHERE id=?", (self.invoice_id,))
            row = cur.fetchone(); conn.close()
            if not row or not row["journal_entry_id"]: return messagebox.showerror("خطأ", "لا يوجد قيد مرتبط.", parent=self)
            reverse_entry(row["journal_entry_id"], reason="عكس قيد فاتورة شراء", company_id=self.company_id)
            conn = get_conn(); cur = conn.cursor()
            cur.execute("UPDATE purchase_invoices SET status='draft' WHERE id=?", (self.invoice_id,))
            conn.commit(); conn.close()
            messagebox.showinfo("تم", "تم عكس القيد. الفاتورة الآن مسودة.", parent=self); self.destroy(); self.on_save()
        except Exception as e: messagebox.showerror("خطأ", str(e), parent=self)

    def _action_cancel(self):
        if not self.invoice_id: self.destroy(); return
        if messagebox.askyesno("تأكيد", "إلغاء الفاتورة؟", parent=self):
            conn = get_conn(); cur = conn.cursor()
            try: cur.execute("UPDATE purchase_invoices SET is_deleted=1 WHERE id=?", (self.invoice_id,)); conn.commit(); self.destroy(); self.on_save()
            except Exception as e: conn.rollback(); messagebox.showerror("خطأ", str(e), parent=self)
            finally: conn.close()

    def _save_impl(self, status):
        sid = self.sup_combo.get_selected_id()
        if not sid: return messagebox.showwarning("تنبيه", "اختر المورد", parent=self)
        
        # [Script 96] 3-Way Match Validation
        if status == "posted":
            receipt_id = None
            if hasattr(self, "_receipt_map") and hasattr(self, "receipt_var"):
                receipt_id = self._receipt_map.get(self.receipt_var.get())
                
            if not receipt_id:
                return messagebox.showerror(
                    "خطأ في التحقق الثلاثي (3-Way Match)", 
                    "لا يمكن ترحيل فاتورة الشراء بدون رابط مع إذن الاستلام (Goods Receipt).\n\n"
                    "في Odoo 17، يجب أن يتم استلام البضاعة أولاً قبل دفع فاتورتها.",
                    parent=self
                )
                
            # Fetch receipt lines to check quantities
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT item_id, quantity FROM purchase_receipt_lines WHERE receipt_id=?", (receipt_id,))
            receipt_qtys = {}
            for r in cur.fetchall():
                iid = r["item_id"]
                receipt_qtys[iid] = receipt_qtys.get(iid, 0.0) + float(r["quantity"] or 0)
            conn.close()
            
            # Validate each invoice line
            for line in self.lines:
                item_id = line["item_id"]
                inv_qty = float(line["qty"])
                rcpt_qty = receipt_qtys.get(item_id, 0.0)
                
                if inv_qty > rcpt_qty + 0.01:
                    return messagebox.showerror(
                        "خطأ في التحقق الثلاثي (3-Way Match)",
                        f"الكمية في الفاتورة للصنف ({line['name']}) أكبر من الكمية المستلمة.\n\n"
                        f"الكمية المفوترة: {inv_qty:,.2f}\n"
                        f"الكمية المستلمة: {rcpt_qty:,.2f}",
                        parent=self
                    )
        # End of 3-Way Match Validation
        
        if not self.wh_var.get() or self.wh_var.get() not in self._wh_map: return messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
        if not self.wh_var.get() or self.wh_var.get() not in self._wh_map: return messagebox.showwarning("تنبيه", "اختر المخزن", parent=self)
        if not self.journal_var.get() or self.journal_var.get() not in self._journal_map: return messagebox.showwarning("تنبيه", "اختر اليومية", parent=self)
        if not self.lines: return messagebox.showwarning("تنبيه", "أضف صنفاً واحداً على الأقل", parent=self)

        untaxed, total_tax, total, tax_breakdown = self._calculate_totals()
        try: paid = float(self.paid_var.get() or 0)
        except (ValueError, TypeError): paid = 0.0
        due = total - paid
        wh_id = self._wh_map[self.wh_var.get()]; journal_id = self._journal_map.get(self.journal_var.get()); narration = self.narration_text.get("1.0", "end").strip()

        receipt_id = None
        if hasattr(self, "_receipt_map") and hasattr(self, "receipt_var"): receipt_id = self._receipt_map.get(self.receipt_var.get())

        try: extra_amt = float(self.extra_var.get() or 0)
        except ValueError: extra_amt = 0.0

        if (extra_amt > 0 and self.bearer_var.get() == "company" and self.exp_pay_type_var.get() == "credit"):
            exp_sup_id = (self.exp_sup_combo.get_selected_id() if hasattr(self, "exp_sup_combo") else None)
            if not exp_sup_id:
                if not messagebox.askyesno("تنبيه", "لم يتم اختيار مورد للمصاريف. سيتم إضافة قيمة النقل على رصيد المورد. هل توافق؟", parent=self): return

        conn = get_conn(); cur = conn.cursor()
        try:
            if self.invoice_id:
                cur.execute("UPDATE purchase_invoices SET invoice_date=?, due_date=?, partner_id=?, warehouse_id=?, journal_id=?, supplier_ref=?, currency=?, untaxed_amount=?, tax_amount=?, total_amount=?, paid_amount=?, residual_amount=?, payment_type=?, notes=?, internal_note=?, receipt_id=?, extra_expenses=?, expense_bearer=?, expenses_payment_type=?, status='draft', updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (self.date_var.get(), self.due_date_var.get() or None, sid, wh_id, journal_id, self.sup_ref_var.get() or None, self.currency_var.get(), untaxed, total_tax, total, paid, due, self.pay_type_var.get(), narration or None, self.sup_ref_var.get() or None, receipt_id, extra_amt, self.bearer_var.get(), self.exp_pay_type_var.get(), self.invoice_id))
                rid = self.invoice_id
                cur.execute("DELETE FROM purchase_invoice_lines WHERE invoice_id=?", (rid,))
            else:
                cur.execute("INSERT INTO purchase_invoices (company_id, invoice_no, invoice_date, due_date, partner_id, warehouse_id, journal_id, supplier_ref, currency, untaxed_amount, tax_amount, total_amount, paid_amount, residual_amount, payment_type, notes, internal_note, status, receipt_id, extra_expenses, expense_bearer, expenses_payment_type) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft',?,?,?,?)",
                    (self.company_id, self.inv_no_var.get(), self.date_var.get(), self.due_date_var.get() or None, sid, wh_id, journal_id, self.sup_ref_var.get() or None, self.currency_var.get(), untaxed, total_tax, total, paid, due, self.pay_type_var.get(), narration or None, self.sup_ref_var.get() or None, receipt_id, extra_amt, self.bearer_var.get(), self.exp_pay_type_var.get()))
                rid = cur.lastrowid
                self.return_id = rid

            for idx, l in enumerate(self.lines, 1):
                qty = l["qty"]; price = l["price"]; disc_pct = l.get("disc_pct", 0)
                base = qty * price; net_with_disc = base - (base * (disc_pct / 100.0))
                vat_rate = table_rate = 0.0; tax_infos = []
                for tid in l.get("tax_ids", []):
                    for k, v in self._tax_map.items():
                        if v["id"] == tid:
                            tax_infos.append(v)
                            if v["type"] == "vat": vat_rate += v["rate"]
                            elif v["type"] == "table": table_rate += v["rate"]
                            break
                is_vat_inc = bool(l.get("is_vat_inclusive"))
                if is_vat_inc and (vat_rate + table_rate) > 0:
                    factor = (1 + vat_rate / 100.0) * (1 + table_rate / 100.0); line_net = net_with_disc / factor
                else: line_net = net_with_disc
                line_tax = 0.0; running_base = line_net; vat_total = 0.0
                for info in tax_infos:
                    if info["type"] == "vat": amt = running_base * (info["rate"] / 100.0); line_tax += amt; vat_total += amt
                running_base = line_net + vat_total
                for info in tax_infos:
                    if info["type"] == "table": amt = running_base * (info["rate"] / 100.0); line_tax += amt; running_base += amt
                for info in tax_infos:
                    if info["type"] not in ("vat", "table", "withholding", "income"): line_tax += line_net * (info["rate"] / 100.0)
                line_total = line_net + line_tax
                tax_ids = l.get("tax_ids", []); tax_ids_json = json.dumps(tax_ids) if tax_ids else None; primary_tax_id = tax_ids[0] if tax_ids else None; is_vat_inc_val = 1 if is_vat_inc else 0
                cur.execute("INSERT INTO purchase_invoice_lines (invoice_id, line_no, item_id, description, quantity, uom_id, unit_price, discount_percent, tax_id, tax_ids_json, tax_amount, total_before_tax, total_amount, is_vat_inclusive, analytic_account_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, ?)",
                    (rid, idx, l["item_id"], l.get("description", ""), qty, l.get("uom_id"), price, disc_pct, primary_tax_id, tax_ids_json, line_tax, line_net, line_total, is_vat_inc_val, l.get("analytic_account_id")))

            conn.commit(); conn.close()

            if status == "posted":
                try: post_purchase_invoice(rid, self.company_id); messagebox.showinfo("تم", "تم الحفظ والترحيل بنجاح", parent=self); self.destroy(); self.on_save(); return
                except Exception as e: messagebox.showerror("خطأ في الترحيل", f"تم الحفظ كمسودة لكن فشل الترحيل:\n{e}", parent=self); self.destroy(); self.on_save(); return
            messagebox.showinfo("تم", "تم الحفظ كمسودة", parent=self); self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)

class PurchaseInvoiceLineDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_map, uom_map, tax_map, on_save, edit_index=None, initial=None):
        super().__init__(parent)
        self.parent = parent; self.company_id = company_id; self.item_map = item_map; self.uom_map = uom_map
        self.tax_map = tax_map; self.on_save = on_save; self.edit_index = edit_index; self.initial = initial or {}

        c = get_colors()
        self.title("تعديل بند شراء" if edit_index is not None else "إضافة بند شراء")
        sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
        width = min(750, int(sw * 0.6)); height = min(600, int(sh * 0.7))
        self.geometry(f"{width}x{height}+{max(0,(sw-width)//2)}+{max(0,(sh-height)//2)}")
        self.configure(bg=c["bg"]); self.transient(parent); self.grab_set(); self.minsize(600, 500)

        self._build(c)
        if initial: self._load_initial()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15); r = 0
        tk.Label(f, text="الصنف *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=55)
        self.item_combo.set_items([(info["id"], label) for label, info in self.item_map.items()])
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self._on_item_change()); r += 1

        tk.Label(f, text="الوصف:", bg=c["bg"]).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.desc_text = tk.Text(f, width=55, height=2); self.desc_text.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        if self.initial.get("description"): self.desc_text.insert("1.0", self.initial["description"])
        r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("qty", 1))); tk.Entry(f, textvariable=self.qty_var, width=15).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        tk.Label(f, text="الوحدة:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.uom_var = tk.StringVar()
        self.uom_combo = ttk.Combobox(f, textvariable=self.uom_var, values=list(self.uom_map.keys()), width=22, state="readonly")
        self.uom_combo.grid(row=r, column=3, sticky="w", padx=5, pady=6)
        if self.initial.get("uom_id"):
            for k, v in self.uom_map.items():
                if v == self.initial["uom_id"]: self.uom_var.set(k); break
        r += 1

        tk.Label(f, text="السعر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.price_var = tk.StringVar(value=str(self.initial.get("price", 0))); tk.Entry(f, textvariable=self.price_var, width=15).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        tk.Label(f, text="الخصم %:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.disc_var = tk.StringVar(value=str(self.initial.get("disc_pct", 0))); tk.Entry(f, textvariable=self.disc_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=6)
        r += 1

        self.vat_inclusive_var = tk.IntVar(value=1 if self.initial.get("is_vat_inclusive") else 0)
        tk.Checkbutton(f, text="💰 السعر شامل الضريبة (VAT Inclusive)", variable=self.vat_inclusive_var, bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4); r += 1

        
        tk.Label(f, text="مركز التكلفة:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.analytic_var = tk.StringVar()
        self.analytic_combo = ttk.Combobox(f, textvariable=self.analytic_var, width=37)
        self.analytic_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        
        # === DIRECT DB FETCH (BULLETPROOF) ===
        self._analytic_map = {"": None}
        try:
            from core.db import get_conn
            _c = get_conn(); _cur = _c.cursor()
            _cur.execute("SELECT id, name FROM analytic_accounts WHERE company_id=1 AND is_deleted=0")
            _rows = _cur.fetchall()
            _c.close()
            _vals = [""]
            for _r in _rows:
                self._analytic_map[_r["name"]] = _r["id"]
                _vals.append(_r["name"])
            self.analytic_combo["values"] = _vals
        except Exception as e:
            print(f"[Analytic DB Error]: {e}")
        r += 1

        tk.Label(f, text="الضرائب (Taxes):", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.tax_listbox = tk.Listbox(f, selectmode="multiple", height=4, width=55, exportselection=False)
        self.tax_listbox.grid(row=r, column=1, columnspan=3, sticky="we", padx=5, pady=6)
        self._tax_items = []
        for tax_label, tax_info in self.tax_map.items():
            display = f"{tax_info['code']} ({tax_info['rate']}%) - {tax_label}"; self._tax_items.append((tax_info["id"], display)); self.tax_listbox.insert("end", display)
        r += 1

        btn = tk.Frame(f, bg=c["bg"]); btn.grid(row=r, column=0, columnspan=4, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10); make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_initial(self):
        if self.initial.get("item_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["item_id"]: self.item_combo.set(label); break
        for i, (tid, _) in enumerate(self._tax_items):
            if tid in set(self.initial.get("tax_ids", [])): self.tax_listbox.selection_set(i)
            
        # Load analytic account
        _aid = self.initial.get("analytic_account_id")
        if _aid and hasattr(self, "_analytic_map"):
            for _name, _id in self._analytic_map.items():
                if str(_id) == str(_aid):
                    self.analytic_var.set(_name)
                    break

    def _on_item_change(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id: return
        for info in self.item_map.values():
            if info["id"] == item_id:
                if not self.initial.get("price"): self.price_var.set(str(info["price"] or 0))
                if not self.initial.get("uom_id") and info["uom_id"]:
                    for k, v in self.uom_map.items():
                        if v == info["uom_id"]: self.uom_var.set(k); break
                if not self.initial.get("description"):
                    self.desc_text.delete("1.0", "end"); self.desc_text.insert("1.0", info["name"])
                break

    def _save(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id: return messagebox.showwarning("تنبيه", "اختر صنفاً صحيحاً", parent=self)
        try:
            qty = float(self.qty_var.get() or 0); price = float(self.price_var.get() or 0); disc = float(self.disc_var.get() or 0)
        except (ValueError, TypeError): return
        if qty <= 0: return messagebox.showwarning("تنبيه", "الكمية يجب أن تكون > 0", parent=self)
        selected_tax_ids = [self._tax_items[idx][0] for idx in self.tax_listbox.curselection()]
        item = next(info for info in self.item_map.values() if info["id"] == item_id)
        line_data = {
            "item_id": item["id"], "code": item["code"], "name": item["name"],
            "description": self.desc_text.get("1.0", "end").strip(), "qty": qty, "uom_id": self.uom_map.get(self.uom_var.get()),
            "price": price, "disc_pct": disc, "tax_ids": selected_tax_ids,
            "tax_ids_json": json.dumps(selected_tax_ids) if selected_tax_ids else None, "is_vat_inclusive": 1 if self.vat_inclusive_var.get() else 0,
            "analytic_account_id": getattr(self, "_analytic_map", {}).get(getattr(self, "analytic_var", tk.StringVar()).get()),
            "analytic_account_id": getattr(self, "_analytic_map", {}).get(getattr(self, "analytic_var", tk.StringVar()).get()),
            "analytic_account_id": getattr(self, "_analytic_map", {}).get(getattr(self, "analytic_var", tk.StringVar()).get()),
        }
        self.on_save(line_data, self.edit_index); self.destroy()
# ═══════════════════════════════════════════════════════════
# DIALOG: SUPPLIER PAYMENT
# ═══════════════════════════════════════════════════════════
class SupplierPaymentDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, payment_id=None, read_only=False):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save
        self.payment_id = payment_id
        self.read_only = read_only
        self._sup_map = {}; self._invoice_map = {}; self._journal_map = {}; self._bank_map = {}

        c = get_colors()
        self.title("مراجعة سداد مورد" if read_only else ("تعديل سداد مورد" if payment_id else "سداد مورد جديد"))
        sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
        self.geometry(f"{int(sw*0.85)}x{int(sh*0.85)}+{max(0,(sw-int(sw*0.85))//2)}+{max(0,(sh-int(sh*0.85))//2)}")
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._load_data(); self._build(c)
        if payment_id:
            self._load_payment(payment_id)
        if read_only:
            self._disable_for_readonly()

    def _load_payment(self, pid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM supplier_payments WHERE id=?", (pid,))
        p = cur.fetchone()
        if not p:
            conn.close(); return
        self.pay_no_var.set(p["payment_no"] or "")
        self.date_var.set(p["payment_date"] or "")
        self.amount_var.set(str(p["amount"] or 0))
        self.method_var.set(p["payment_method"] or "cash")
        self.ref_var.set(p["reference_no"] or "")
        self.notes_text.delete("1.0", "end")
        self.notes_text.insert("1.0", p["notes"] or "")
        
        if p["partner_id"]:
            try:
                self.sup_combo.set_selected_id(p["partner_id"])
                self._on_supplier_change()
            except Exception: pass
        if p["journal_id"]:
            for i, (k, v) in enumerate(self._journal_map.items()):
                if v == p["journal_id"]: 
                    self.journal_var.set(k); self.journal_combo.current(i); break
        if p["bank_id"]:
            for i, (k, v) in enumerate(self._bank_map.items()):
                if v == p["bank_id"]: 
                    self.bank_var.set(k); self.bank_combo.current(i); break
        if p["invoice_id"]:
            for label, iid in self._invoice_map.items():
                if iid == p["invoice_id"]: 
                    self.inv_var.set(label); break
        conn.close()

    def _on_supplier_change(self):
        sid = self.sup_combo.get_selected_id()
        if not sid: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, invoice_no, residual_amount FROM purchase_invoices WHERE company_id=? AND partner_id=? AND is_deleted=0 AND status='posted' AND residual_amount > 0.01 ORDER BY id DESC", (self.company_id, sid))
        self._invoice_map = {"": None}
        for r in cur.fetchall(): self._invoice_map[f"{r['invoice_no']} - المتبقي: {r['residual_amount']:,.2f}"] = r["id"]
        conn.close(); self.inv_combo["values"] = list(self._invoice_map.keys())

    def _on_invoice_change(self):
        iid = self._invoice_map.get(self.inv_var.get())
        if not iid: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT residual_amount FROM purchase_invoices WHERE id=?", (iid,))
        r = cur.fetchone(); conn.close()
        if r and r["residual_amount"]:
            self.amount_var.set(f"{r['residual_amount']:.2f}")

    def _disable_for_readonly(self):
        for widget in self.winfo_children(): self._dis_recursive(widget)

    def _dis_recursive(self, widget):
        try:
            cls = widget.winfo_class()
            if cls in ("Entry", "TEntry", "Text"): widget.configure(state="disabled", bg="#f0f0f0")
            elif cls == "TCombobox": widget.configure(state="disabled")
            elif cls == "Button":
                txt = str(widget.cget("text"))
                if any(k in txt for k in ["حفظ", "تأكيد", "Confirm", "Post", "💾", "✅"]):
                    widget.configure(state="disabled", bg="#CCCCCC", fg="#666666")
        except Exception: pass
        try:
            for child in widget.winfo_children(): self._dis_recursive(child)
        except Exception: pass

    def _load_data(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 AND is_active=1 AND type IN ('supplier', 'both') ORDER BY name", (self.company_id,))
        self._sup_map = {r["name"]: r["id"] for r in cur.fetchall()}
        cur.execute("SELECT id, code, name FROM journals WHERE company_id=? AND is_deleted=0 AND journal_type IN ('purchase', 'bank', 'cash', 'general') ORDER BY code", (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        cur.execute("SELECT id, name FROM banks WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY name", (self.company_id,))
        self._bank_map = {r["name"]: r["id"] for r in cur.fetchall()}
        conn.close()

    def _build(self, c):
        btn_frame = tk.Frame(self, bg=c["bg"], height=70); btn_frame.pack(side="bottom", fill="x", pady=10); btn_frame.pack_propagate(False)
        make_button(btn_frame, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
        make_button(btn_frame, "✅ تأكيد (Confirm)", lambda: self._save("posted"), "success", 16).pack(side="left", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 14).pack(side="left", padx=10)
        
        main = tk.Frame(self, bg=c["bg"]); main.pack(fill="both", expand=True, padx=10, pady=5)
        hf = tk.LabelFrame(main, text=" بيانات السداد ", bg=c["bg"], fg=c["primary"], padx=10, pady=8); hf.pack(fill="x", padx=10, pady=5)

        tk.Label(hf, text="رقم الدفعة:", bg=c["bg"]).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.pay_no_var = tk.StringVar(value=generate_code_safe("supplier_payments", "SPAY-", self.company_id, pad=4))
        tk.Entry(hf, textvariable=self.pay_no_var, width=20, state="readonly").grid(row=0, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="اليومية *:", bg=c["bg"]).grid(row=0, column=2, sticky="e", padx=5, pady=4)
        self.journal_var = tk.StringVar(); self.journal_combo = ttk.Combobox(hf, textvariable=self.journal_var, state="readonly", width=20)
        self.journal_combo["values"] = list(self._journal_map.keys()); self.journal_combo.grid(row=0, column=3, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المورد *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.sup_combo = SearchableCombobox(hf, width=32); self.sup_combo.set_items([(sid, name) for name, sid in self._sup_map.items()])
        self.sup_combo.grid(row=1, column=1, columnspan=2, sticky="w", padx=5, pady=4); self.sup_combo.bind("<<ComboboxSelected>>", lambda e: self._on_supplier_change())

        tk.Label(hf, text="الخزينة/البنك *:", bg=c["bg"]).grid(row=1, column=3, sticky="e", padx=5, pady=4)
        self.bank_var = tk.StringVar(); self.bank_combo = ttk.Combobox(hf, textvariable=self.bank_var, state="readonly", width=25)
        self.bank_combo["values"] = list(self._bank_map.keys()); self.bank_combo.grid(row=1, column=4, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المبلغ *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=2, column=0, sticky="e", padx=5, pady=4)
        self.amount_var = tk.StringVar(value="0"); tk.Entry(hf, textvariable=self.amount_var, width=20).grid(row=2, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=2, column=2, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(hf, textvariable=self.date_var, width=20).grid(row=2, column=3, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="الفاتورة المرتبطة:", bg=c["bg"]).grid(row=3, column=0, sticky="e", padx=5, pady=4)
        self.inv_var = tk.StringVar(); self.inv_combo = ttk.Combobox(hf, textvariable=self.inv_var, state="readonly", width=50)
        self.inv_combo.grid(row=3, column=1, columnspan=3, sticky="w", padx=5, pady=4)
        self.inv_combo.bind("<<ComboboxSelected>>", lambda e: self._on_invoice_change())

        tk.Label(hf, text="طريقة الدفع:", bg=c["bg"]).grid(row=4, column=0, sticky="e", padx=5, pady=4)
        self.method_var = tk.StringVar(value="cash"); ttk.Combobox(hf, textvariable=self.method_var, values=list(PAYMENT_METHODS.keys()), state="readonly", width=22).grid(row=4, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="المرجع:", bg=c["bg"]).grid(row=4, column=2, sticky="e", padx=5, pady=4)
        self.ref_var = tk.StringVar(); tk.Entry(hf, textvariable=self.ref_var, width=25).grid(row=4, column=3, columnspan=2, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="ملاحظات:", bg=c["bg"]).grid(row=5, column=0, sticky="ne", padx=5, pady=4)
        self.notes_text = tk.Text(hf, width=80, height=3); self.notes_text.grid(row=5, column=1, columnspan=4, sticky="w", padx=5, pady=4)

    def _save(self, status):
        if getattr(self, "read_only", False): return
        if status == "posted" and not messagebox.askyesno("تأكيد", "ترحيل السداد محاسبياً؟", parent=self): return
        sid = self.sup_combo.get_selected_id()
        if not sid: return messagebox.showwarning("تنبيه", "اختر المورد", parent=self)
        try: amount = float(self.amount_var.get() or 0)
        except ValueError: amount = 0
        if amount <= 0: return messagebox.showwarning("تنبيه", "المبلغ > 0", parent=self)

        iid = self._invoice_map.get(self.inv_var.get()); narration = self.notes_text.get("1.0", "end").strip()
        conn = get_conn(); cur = conn.cursor()
        try:
            if self.payment_id:
                cur.execute("UPDATE supplier_payments SET payment_date=?, partner_id=?, invoice_id=?, amount=?, payment_method=?, reference_no=?, notes=?, status='draft' WHERE id=?",
                    (self.date_var.get(), sid, iid, amount, self.method_var.get(), self.ref_var.get() or None, narration or None, self.payment_id))
            else:
                cur.execute("INSERT INTO supplier_payments (company_id, payment_no, payment_date, partner_id, invoice_id, amount, payment_method, reference_no, notes, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft')",
                    (self.company_id, self.pay_no_var.get(), self.date_var.get(), sid, iid, amount, self.method_var.get(), self.ref_var.get() or None, narration or None))
            _pay_id = self.payment_id if self.payment_id else cur.lastrowid
            conn.commit(); conn.close()
            if status == "posted":
                from core.accounting_engine import post_supplier_payment
                post_supplier_payment(_pay_id, self.company_id)
            self.destroy(); self.on_save()
        except Exception as e:
            conn.rollback(); conn.close(); messagebox.showerror("خطأ", str(e), parent=self)

class PurchaseReturnDialog(tk.Toplevel):
    def __init__(self, app, company_id, on_save, return_id=None, read_only=False):
        super().__init__(app)
        self.app = app; self.company_id = company_id; self.on_save = on_save
        self.return_id = return_id
        self.read_only = read_only
        self.lines = []; self._sup_map = {}; self._invoice_map = {}; self._journal_map = {}; self._item_map = {}; self._uom_map = {}; self._tax_map = {}; self._original_invoice_id = None

        c = get_colors()
        self.title("مراجعة مرتجع" if read_only else ("تعديل مرتجع" if return_id else "مرتجع مشتريات جديد"))
        sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
        self.geometry(f"{int(sw*0.92)}x{int(sh*0.88)}+{max(0,(sw-int(sw*0.92))//2)}+{max(0,(sh-int(sh*0.88))//2)}")
        self.configure(bg=c["bg"]); self.transient(app); self.grab_set()

        self._load_data(); self._build(c)
        if return_id:
            self._load_return(return_id)
        else:
            self._init_new()
        if read_only:
            self._disable_for_readonly()

    def _load_return(self, rid):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT * FROM purchase_returns WHERE id=?", (rid,))
        r = cur.fetchone()
        if not r:
            conn.close(); self.destroy(); return
        self.return_no_var.set(r["return_no"] or "")
        self.date_var.set(r["return_date"] or "")
        self._original_invoice_id = r["invoice_id"]
        if r["partner_id"]:
            try:
                self.sup_combo.set_selected_id(r["partner_id"])
                self._on_supplier_change()
            except Exception: pass
        if r["journal_id"]:
            for i, (k, v) in enumerate(self._journal_map.items()):
                if v == r["journal_id"]: 
                    self.journal_var.set(k); self.journal_combo.current(i); break
        if r["invoice_id"]:
            for label, iid in self._invoice_map.items():
                if iid == r["invoice_id"]: 
                    self.inv_var.set(label); break
        cur.execute("SELECT prl.*, i.code, i.name, i.uom_id FROM purchase_return_lines prl JOIN items i ON prl.item_id = i.id WHERE prl.return_id=? ORDER BY prl.line_no", (rid,))
        self.lines = []
        for row in cur.fetchall():
            tax_ids = []
            try:
                if "tax_ids_json" in row.keys() and row["tax_ids_json"]: tax_ids = json.loads(row["tax_ids_json"])
            except Exception: tax_ids = []
            if not tax_ids and row["tax_id"]: tax_ids = [row["tax_id"]]
            self.lines.append({
                "item_id": row["item_id"], "code": row["code"], "name": row["name"],
                "description": row["description"] if "description" in row.keys() else "",
                "qty": float(row["quantity"] or 0), "uom_id": row["uom_id"],
                "price": float(row["unit_price"] or 0), "disc_pct": float(row["discount_percent"] or 0),
                "tax_ids": tax_ids, "tax_ids_json": json.dumps(tax_ids) if tax_ids else None,
                "is_vat_inclusive": int(row["is_vat_inclusive"] or 0) if "is_vat_inclusive" in row.keys() else 0,
                "analytic_account_id": (row["analytic_account_id"] if "analytic_account_id" in row.keys() else None),
            })
        conn.close(); self._render_lines(); self._calc()

    def _disable_for_readonly(self):
        for widget in self.winfo_children(): self._dis_recursive(widget)

    def _dis_recursive(self, widget):
        try:
            cls = widget.winfo_class()
            if cls in ("Entry", "TEntry", "Text"): widget.configure(state="disabled", bg="#f0f0f0")
            elif cls == "TCombobox": widget.configure(state="disabled")
            elif cls == "Button":
                txt = str(widget.cget("text"))
                if any(k in txt for k in ["حفظ", "تأكيد", "Post", "إضافة", "تعديل", "حذف", "💾", "✅", "➕", "✏️", "🗑️"]):
                    widget.configure(state="disabled", bg="#CCCCCC", fg="#666666")
        except Exception: pass
        try:
            for child in widget.winfo_children(): self._dis_recursive(child)
        except Exception: pass

    def _load_data(self):
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM partners WHERE company_id=? AND is_deleted=0 AND is_active=1 AND type IN ('supplier', 'both') ORDER BY name", (self.company_id,))
        self._sup_map = {r["name"]: r["id"] for r in cur.fetchall()}
        cur.execute("SELECT id, code, name FROM journals WHERE company_id=? AND is_deleted=0 AND journal_type IN ('purchase', 'general') ORDER BY code", (self.company_id,))
        self._journal_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        cur.execute("SELECT id, code, name, has_serial, uom_id, price, tax_id FROM items WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY code", (self.company_id,))
        self._item_map = {f"{r['code']} - {r['name']}": {"id": r["id"], "code": r["code"], "name": r["name"], "has_serial": int(r["has_serial"] or 0), "uom_id": r["uom_id"], "price": float(r["price"] or 0), "default_tax_id": r["tax_id"]} for r in cur.fetchall()}
        cur.execute("SELECT id, code, name FROM uoms WHERE company_id=? AND is_deleted=0 ORDER BY id", (self.company_id,))
        self._uom_map = {f"{r['code']} - {r['name']}": r["id"] for r in cur.fetchall()}
        cur.execute("SELECT id, code, name, rate, tax_type FROM taxes WHERE company_id=? AND is_deleted=0 ORDER BY id", (self.company_id,))
        self._tax_map = {f"{r['name']} ({r['rate']}%)": {"id": r["id"], "code": r["code"], "rate": float(r["rate"]), "type": r["tax_type"]} for r in cur.fetchall()}
        conn.close()

    def _init_new(self):
        base_no = generate_code_safe("purchase_returns", "PRET-", self.company_id, pad=4)
        conn = get_conn(); cur = conn.cursor(); final_no = base_no; suffix = 0
        try:
            while True:
                cur.execute("SELECT 1 FROM purchase_returns WHERE company_id=? AND return_no=?", (self.company_id, final_no))
                if not cur.fetchone(): break
                suffix += 1; final_no = f"{base_no}-{suffix}"
        except Exception: pass
        finally: conn.close()
        self.return_no_var.set(final_no)

    def _build(self, c):
        btn_frame = tk.Frame(self, bg=c["bg"], height=70); btn_frame.pack(side="bottom", fill="x", pady=10); btn_frame.pack_propagate(False)
        make_button(btn_frame, "💾 حفظ كمسودة", lambda: self._save("draft"), "primary", 16).pack(side="left", padx=10)
        make_button(btn_frame, "✅ تأكيد (Post)", lambda: self._save("posted"), "success", 16).pack(side="left", padx=10)
        make_button(btn_frame, "❌ إلغاء", self.destroy, "danger", 14).pack(side="left", padx=10)

        main = tk.Frame(self, bg=c["bg"]); main.pack(fill="both", expand=True, padx=10, pady=5)
        hf = tk.LabelFrame(main, text=" بيانات المرتجع ", bg=c["bg"], fg=c["primary"], padx=10, pady=8); hf.pack(fill="x", padx=10, pady=5)

        tk.Label(hf, text="المورد *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", padx=5, pady=4)
        self.sup_combo = SearchableCombobox(hf, width=32); self.sup_combo.set_items([(sid, name) for name, sid in self._sup_map.items()])
        self.sup_combo.grid(row=0, column=1, columnspan=2, sticky="w", padx=5, pady=4); self.sup_combo.bind("<<ComboboxSelected>>", lambda e: self._on_supplier_change())

        tk.Label(hf, text="رقم المرتجع:", bg=c["bg"]).grid(row=0, column=3, sticky="e", padx=5, pady=4)
        self.return_no_var = tk.StringVar(); tk.Entry(hf, textvariable=self.return_no_var, width=18, state="readonly").grid(row=0, column=4, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="اليومية *:", bg=c["bg"]).grid(row=0, column=5, sticky="e", padx=5, pady=4)
        self.journal_var = tk.StringVar(); self.journal_combo = ttk.Combobox(hf, textvariable=self.journal_var, state="readonly", width=20)
        self.journal_combo["values"] = list(self._journal_map.keys()); self.journal_combo.grid(row=0, column=6, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="التاريخ *:", bg=c["bg"]).grid(row=1, column=0, sticky="e", padx=5, pady=4)
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); tk.Entry(hf, textvariable=self.date_var, width=18).grid(row=1, column=1, sticky="w", padx=5, pady=4)

        tk.Label(hf, text="الفاتورة الأصلية:", bg=c["bg"]).grid(row=1, column=2, sticky="e", padx=5, pady=4)
        self.inv_var = tk.StringVar(); self.inv_combo = ttk.Combobox(hf, textvariable=self.inv_var, state="readonly", width=35)
        self.inv_combo.grid(row=1, column=3, columnspan=3, sticky="w", padx=5, pady=4); self.inv_combo.bind("<<ComboboxSelected>>", lambda e: self._on_invoice_change())

        tb = tk.Frame(main, bg=c["bg"]); tb.pack(fill="x", padx=10, pady=5)
        make_button(tb, "➕ إضافة صنف", self._add_line, "success", 14).pack(side="left", padx=3)
        make_button(tb, "✏️ تعديل", self._edit_line, "warning", 12).pack(side="left", padx=3)
        make_button(tb, "🗑️ حذف", self._delete_line, "danger", 12).pack(side="left", padx=3)

        tree_frame = tk.Frame(main, bg=c["bg"]); tree_frame.pack(fill="both", expand=True, padx=10, pady=5)
        cols = ("#", "الصنف", "الكمية", "السعر", "الخصم %", "الضرائب", "شامل", "المجموع")
        self.tree = make_tree(tree_frame, cols, [35, 250, 70, 100, 70, 150, 50, 120], 6); self.tree.pack(fill="both", expand=True, side="right")
        self.tree.bind("<Double-1>", lambda e: self._edit_line())

        totals_frame = tk.Frame(main, bg=c["bg"]); totals_frame.pack(fill="x", padx=10, pady=5)
        tf = tk.LabelFrame(totals_frame, text=" الإجماليات ", bg=c["bg"], fg=c["primary"], padx=10, pady=5); tf.pack(side="right", fill="both", expand=True, padx=5)
        left_tf = tk.Frame(tf, bg=c["bg"]); left_tf.pack(side="right", fill="x", expand=True)
        self.lbl_untaxed = tk.Label(left_tf, text="قبل الضريبة: 0.00", bg=c["bg"], anchor="e"); self.lbl_untaxed.pack(fill="x", pady=1)
        self.lbl_tax = tk.Label(left_tf, text="Taxes: 0.00", bg=c["bg"], anchor="e"); self.lbl_tax.pack(fill="x", pady=1)
        self.lbl_total = tk.Label(left_tf, text="Total: 0.00", bg=c["bg"], font=("Arial", 14, "bold"), fg=c["primary"], anchor="e"); self.lbl_total.pack(fill="x", pady=4)

    def _on_supplier_change(self):
        sid = self.sup_combo.get_selected_id()
        if not sid: return
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT id, invoice_no, total_amount, invoice_date FROM purchase_invoices WHERE company_id=? AND partner_id=? AND is_deleted=0 AND status='posted' ORDER BY id DESC", (self.company_id, sid))
        self._invoice_map = {"": None}
        for r in cur.fetchall(): self._invoice_map[f"{r['invoice_no']} - {r['total_amount']:,.2f} ({r['invoice_date']})"] = r["id"]
        conn.close(); self.inv_combo["values"] = list(self._invoice_map.keys())

    def _on_invoice_change(self):
        iid = self._invoice_map.get(self.inv_var.get())
        if not iid: return
        if self.lines and not messagebox.askyesno("تأكيد", "استيراد السطور من الفاتورة؟", parent=self): self.inv_var.set(""); return
        self._original_invoice_id = iid
        conn = get_conn(); cur = conn.cursor()
        cur.execute("SELECT pil.item_id, pil.quantity, pil.unit_price, pil.tax_ids_json, pil.discount_percent, pil.is_vat_inclusive, i.code, i.name, i.uom_id, i.tax_id AS item_tax_id FROM purchase_invoice_lines pil JOIN items i ON pil.item_id = i.id WHERE pil.invoice_id=? ORDER BY pil.line_no", (iid,))
        self.lines = []
        for r in cur.fetchall():
            tax_ids = []
            if r["tax_ids_json"]:
                try: tax_ids = json.loads(r["tax_ids_json"])
                except Exception: pass
            if not tax_ids and r["item_tax_id"]: tax_ids = [r["item_tax_id"]]
            self.lines.append({"item_id": r["item_id"], "code": r["code"], "name": r["name"], "qty": float(r["quantity"] or 0), "uom_id": r["uom_id"], "price": float(r["unit_price"] or 0), "disc_pct": float(r["discount_percent"] or 0), "tax_ids": tax_ids, "tax_ids_json": json.dumps(tax_ids) if tax_ids else None, "is_vat_inclusive": int(r["is_vat_inclusive"] or 0)})
        conn.close(); self._render_lines(); self._calc()

    def _render_lines(self):
        for r in self.tree.get_children(): self.tree.delete(r)
        for idx, line in enumerate(self.lines, 1):
            tax_labels = "-"
            if line.get("tax_ids"):
                labels = []
                for tid in line["tax_ids"]:
                    for k, v in self._tax_map.items():
                        if v["id"] == tid: labels.append(v["code"]); break
                tax_labels = ", ".join(labels)
            base = line["qty"] * line["price"]; disc = base * (line.get("disc_pct", 0) / 100.0); total = base - disc
            inc_flag = "✓" if line.get("is_vat_inclusive") else ""
            self.tree.insert("", "end", iid=str(idx), values=(idx, line.get("name", ""), f"{line['qty']:,.2f}", f"{line['price']:,.2f}", f"{line.get('disc_pct', 0):.2f}%", tax_labels, inc_flag, f"{total:,.2f}"))

    def _add_line(self):
        if getattr(self, "read_only", False): return
        PurchaseReturnLineDialog(self, self.company_id, self._item_map, self._uom_map, self._tax_map, self._on_line_saved)

    def _on_line_saved(self, line_data, edit_index=None):
        if edit_index is not None: self.lines[edit_index] = line_data
        else: self.lines.append(line_data)
        self._render_lines(); self._calc()

    def _edit_line(self):
        if getattr(self, "read_only", False): return
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if 0 <= idx < len(self.lines): PurchaseReturnLineDialog(self, self.company_id, self._item_map, self._uom_map, self._tax_map, self._on_line_saved, edit_index=idx, initial=self.lines[idx])

    def _delete_line(self):
        if getattr(self, "read_only", False): return
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0]) - 1
        if not messagebox.askyesno("تأكيد", "حذف السطر؟", parent=self): return
        del self.lines[idx]; self._render_lines(); self._calc()

    def _calculate_totals(self):
        untaxed = 0.0; total_non_wh = 0.0
        for l in self.lines:
            qty = l["qty"]; price = l["price"]; disc_pct = l.get("disc_pct", 0)
            base = qty * price; net_with_disc = base - (base * (disc_pct / 100.0)); is_vat_inc = bool(l.get("is_vat_inclusive"))
            vat_rate = table_rate = 0.0; tax_infos = []
            for tid in l.get("tax_ids", []):
                for k, v in self._tax_map.items():
                    if v["id"] == tid:
                        tax_infos.append(v)
                        if v["type"] == "vat": vat_rate += v["rate"]
                        elif v["type"] == "table": table_rate += v["rate"]
                        break
            if is_vat_inc and (vat_rate + table_rate) > 0:
                factor = (1 + vat_rate / 100.0) * (1 + table_rate / 100.0); net_excl = net_with_disc / factor
            else: net_excl = net_with_disc
            untaxed += net_excl
            running_base = net_excl; vat_total = 0.0
            for info in tax_infos:
                if info["type"] == "vat": amt = running_base * (info["rate"] / 100.0); total_non_wh += amt; vat_total += amt
            running_base = net_excl + vat_total
            for info in tax_infos:
                if info["type"] == "table": amt = running_base * (info["rate"] / 100.0); total_non_wh += amt; running_base += amt
            for info in tax_infos:
                if info["type"] not in ("vat", "table", "withholding", "income"): total_non_wh += net_excl * (info["rate"] / 100.0)
        total_gross = untaxed + total_non_wh
        return untaxed, total_non_wh, total_gross

    def _calc(self):
        untaxed, total_tax, total = self._calculate_totals()
        self.lbl_untaxed.config(text=f"قبل الضريبة: {untaxed:,.2f}"); self.lbl_tax.config(text=f"Taxes: {total_tax:,.2f}"); self.lbl_total.config(text=f"Total: {total:,.2f}")

    def _save(self, status):
        if getattr(self, "read_only", False): return
        if status == "posted" and not messagebox.askyesno("تأكيد", "ترحيل المرتجع محاسبياً ومخزّنياً؟", parent=self): return
        sid = self.sup_combo.get_selected_id()
        if not sid: return messagebox.showwarning("تنبيه", "اختر المورد", parent=self)
        if not self.lines: return messagebox.showwarning("تنبيه", "أضف سطراً واحداً", parent=self)

        total_untaxed, total_tax, total_gross = self._calculate_totals(); iid = self._original_invoice_id
        conn = get_conn(); cur = conn.cursor()
        try:
            _wh_id = None
            if iid:
                cur.execute("SELECT warehouse_id FROM purchase_invoices WHERE id=?", (iid,)); inv_row = cur.fetchone()
                if inv_row and inv_row["warehouse_id"]: _wh_id = inv_row["warehouse_id"]
            if not _wh_id:
                cur.execute("SELECT id FROM warehouses WHERE company_id=? AND is_deleted=0 AND is_active=1 ORDER BY id LIMIT 1", (self.company_id,)); wh_row = cur.fetchone()
                if wh_row: _wh_id = wh_row["id"]

            if self.return_id:
                cur.execute("UPDATE purchase_returns SET return_date=?, partner_id=?, invoice_id=?, warehouse_id=?, net_amount=?, total_amount=?, tax_amount=?, status='draft' WHERE id=?",
                    (self.date_var.get(), sid, iid, _wh_id, total_untaxed, total_gross, total_tax, self.return_id))
                rid = self.return_id
                cur.execute("DELETE FROM purchase_return_lines WHERE return_id=?", (rid,))
            else:
                cur.execute("INSERT INTO purchase_returns (company_id, return_no, return_date, partner_id, invoice_id, warehouse_id, net_amount, total_amount, tax_amount, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft')",
                    (self.company_id, self.return_no_var.get(), self.date_var.get(), sid, iid, _wh_id, total_untaxed, total_gross, total_tax))
                rid = cur.lastrowid
                self.return_id = rid

            for idx, l in enumerate(self.lines, 1):
                qty = l["qty"]; price = l["price"]; disc_pct = l.get("disc_pct", 0)
                base = qty * price; net_with_disc = base - (base * (disc_pct / 100.0)); is_vat_inc = bool(l.get("is_vat_inclusive"))
                vat_rate = table_rate = 0.0; tax_infos = []
                for tid in l.get("tax_ids", []):
                    for k, v in self._tax_map.items():
                        if v["id"] == tid:
                            tax_infos.append(v)
                            if v["type"] == "vat": vat_rate += v["rate"]
                            elif v["type"] == "table": table_rate += v["rate"]
                            break
                if is_vat_inc and (vat_rate + table_rate) > 0:
                    factor = (1 + vat_rate / 100.0) * (1 + table_rate / 100.0); line_net = net_with_disc / factor
                else: line_net = net_with_disc
                line_tax = 0.0; running_base = line_net; vat_total = 0.0
                for info in tax_infos:
                    if info["type"] == "vat": amt = running_base * (info["rate"] / 100.0); line_tax += amt; vat_total += amt
                running_base = line_net + vat_total
                for info in tax_infos:
                    if info["type"] == "table": amt = running_base * (info["rate"] / 100.0); line_tax += amt; running_base += amt
                for info in tax_infos:
                    if info["type"] not in ("vat", "table", "withholding", "income"): line_tax += line_net * (info["rate"] / 100.0)
                line_total = line_net + line_tax
                tax_ids_json = json.dumps(l["tax_ids"]) if l.get("tax_ids") else None; primary_tax_id = l["tax_ids"][0] if l.get("tax_ids") else None
                cur.execute("INSERT INTO purchase_return_lines (return_id, line_no, item_id, description, quantity, unit_price, discount_percent, tax_id, tax_ids_json, tax_amount, total_before_tax, total_amount, line_total, is_vat_inclusive, analytic_account_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rid, idx, l["item_id"], l.get("description", ""), qty, price, disc_pct, primary_tax_id, tax_ids_json, line_tax, line_net, line_total, line_total, 1 if is_vat_inc else 0, l.get("analytic_account_id")))

            conn.commit()
            
            if status == "posted":
                from core.accounting_engine import post_purchase_return
                post_purchase_return(rid, self.company_id)
                
            conn.close()
            self.destroy(); self.on_save()
        except Exception as e:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
            messagebox.showerror("خطأ", str(e), parent=self)

class PurchaseReturnLineDialog(tk.Toplevel):
    def __init__(self, parent, company_id, item_map, uom_map, tax_map, on_save, edit_index=None, initial=None):
        super().__init__(parent)
        self.parent = parent; self.company_id = company_id; self.item_map = item_map; self.uom_map = uom_map
        self.tax_map = tax_map; self.on_save = on_save; self.edit_index = edit_index; self.initial = initial or {}

        c = get_colors()
        self.title("تعديل بند مرتجع" if edit_index is not None else "إضافة بند مرتجع")
        self.geometry("650x560"); self.configure(bg=c["bg"]); self.transient(parent); self.grab_set()

        self._build(c)
        if initial: self._load_initial()

    def _build(self, c):
        f = tk.Frame(self, bg=c["bg"]); f.pack(fill="both", expand=True, padx=20, pady=15); r = 0
        tk.Label(f, text="الصنف *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.item_combo = SearchableCombobox(f, width=45); self.item_combo.set_items([(info["id"], label) for label, info in self.item_map.items()])
        self.item_combo.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6); r += 1

        tk.Label(f, text="الكمية *:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.qty_var = tk.StringVar(value=str(self.initial.get("qty", 1))); tk.Entry(f, textvariable=self.qty_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6); r += 1

        tk.Label(f, text="السعر:", bg=c["bg"]).grid(row=r, column=0, sticky="e", padx=5, pady=6)
        self.price_var = tk.StringVar(value=str(self.initial.get("price", 0))); tk.Entry(f, textvariable=self.price_var, width=20).grid(row=r, column=1, sticky="w", padx=5, pady=6)
        tk.Label(f, text="الخصم %:", bg=c["bg"]).grid(row=r, column=2, sticky="e", padx=5, pady=6)
        self.disc_var = tk.StringVar(value=str(self.initial.get("disc_pct", 0))); tk.Entry(f, textvariable=self.disc_var, width=15).grid(row=r, column=3, sticky="w", padx=5, pady=6); r += 1

        self.vat_inclusive_var = tk.IntVar(value=1 if self.initial.get("is_vat_inclusive") else 0)
        tk.Checkbutton(f, text="💰 السعر شامل الضريبة (VAT Inclusive)", variable=self.vat_inclusive_var, bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=4); r += 1

        tk.Label(f, text="الضرائب (Taxes):", bg=c["bg"], font=("Arial", 10, "bold")).grid(row=r, column=0, sticky="ne", padx=5, pady=6)
        self.tax_listbox = tk.Listbox(f, selectmode="multiple", height=4, width=45, exportselection=False)
        self.tax_listbox.grid(row=r, column=1, columnspan=3, sticky="w", padx=5, pady=6)
        self._tax_items = []
        for tax_label, tax_info in self.tax_map.items():
            display = f"{tax_info['code']} ({tax_info['rate']}%)"; self._tax_items.append((tax_info["id"], display)); self.tax_listbox.insert("end", display)
        r += 1

        btn = tk.Frame(f, bg=c["bg"]); btn.grid(row=r, column=0, columnspan=4, pady=20)
        make_button(btn, "💾 حفظ", self._save, "success", 15).pack(side="right", padx=10); make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _load_initial(self):
        if self.initial.get("item_id"):
            for label, info in self.item_map.items():
                if info["id"] == self.initial["item_id"]: self.item_combo.set(label); break
        for i, (tid, _) in enumerate(self._tax_items):
            if tid in set(self.initial.get("tax_ids", [])): self.tax_listbox.selection_set(i)
            
        _aid = self.initial.get("analytic_account_id")
        if _aid and hasattr(self, "_analytic_map"):
            for _name, _id in self._analytic_map.items():
                if str(_id) == str(_aid):
                    self.analytic_var.set(_name)
                    break

    def _save(self):
        item_id = self.item_combo.get_selected_id()
        if not item_id: return messagebox.showwarning("تنبيه", "اختر صنفاً", parent=self)
        try:
            qty = float(self.qty_var.get() or 0); price = float(self.price_var.get() or 0); disc = float(self.disc_var.get() or 0)
        except (ValueError, TypeError): return
        if qty <= 0: return messagebox.showwarning("تنبيه", "الكمية يجب أن تكون > 0", parent=self)

        selected_tax_ids = [self._tax_items[idx][0] for idx in self.tax_listbox.curselection()]
        item = next(info for info in self.item_map.values() if info["id"] == item_id)
        line_data = {
            "item_id": item["id"], "code": item["code"], "name": item["name"], "description": "", "qty": qty, "uom_id": item["uom_id"],
            "price": price, "disc_pct": disc, "tax_ids": selected_tax_ids,
            "tax_ids_json": json.dumps(selected_tax_ids) if selected_tax_ids else None, "is_vat_inclusive": 1 if self.vat_inclusive_var.get() else 0,
            "analytic_account_id": getattr(self, "_analytic_map", {}).get(getattr(self, "analytic_var", tk.StringVar()).get()),
        }
        self.on_save(line_data, self.edit_index); self.destroy()