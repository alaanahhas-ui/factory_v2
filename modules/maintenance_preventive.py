# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, make_tree, generate_code_safe

class PreventiveMaintenanceTab:
    def __init__(self, app, company_id, parent):
        self.app = app
        self.company_id = company_id
        self.parent = parent
        self.tree = None

    def build(self):
        c = get_colors()
        tb = tk.Frame(self.parent, bg=c["bg"])
        tb.pack(fill="x", padx=10, pady=8)
        
        tk.Label(tb, text="💡 الأجهزة التي وصلت لتاريخ الصيانة الوقائية:", bg=c["bg"], fg=c["text_muted"], font=("Arial", 10, "bold")).pack(side="right", padx=5)
        
        make_button(tb, "🔄 تحديث القائمة", self._refresh, "primary", 15).pack(side="left", padx=5)
        make_button(tb, "⚙️ توليد طلبات صيانة", self._generate_requests, "success", 20).pack(side="left", padx=5)
        make_button(tb, "✏️ تعديل جهاز", self._edit_device, "warning", 15).pack(side="right", padx=5)
        make_button(tb, "🖨️ طباعة", self._print, "info", 12).pack(side="right", padx=5)

        cols = ("ID", "كود الجهاز", "اسم الجهاز", "الدورية (أيام)", "آخر صيانة", "الصيانة القادمة", "الحالة")
        widths = [50, 100, 250, 80, 100, 100, 150]
        self.tree = make_tree(self.parent, cols, widths, 20)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10, side="right")

        self._refresh()

    def _refresh(self):
        if not self.tree: return
        for r in self.tree.get_children(): self.tree.delete(r)
        
        conn = get_conn(); cur = conn.cursor()
        today = datetime.now().strftime("%Y-%m-%d")
        
        # جلب كل الأجهزة عشان تظهر في الجدول
        cur.execute("""
            SELECT id, code, device_name, last_preventive_date, next_preventive_date, preventive_frequency_days
            FROM maintenance_devices
            WHERE company_id=? AND is_deleted=0
        """, (self.company_id,))
        
        rows = cur.fetchall()
        conn.close()

        for row in rows:
            freq = row["preventive_frequency_days"] or 0
            next_date = row["next_preventive_date"]
            
            if freq <= 0:
                status = "⏸️ غير مفعل"
                tag = "muted"
            elif not next_date:
                status = "⚠️ غير مجدول"
                tag = "warning"
            elif next_date <= today:
                status = "🔴 مستحق للصيانة"
                tag = "danger"
            else:
                status = "🟢 مجدول"
                tag = "success"

            self.tree.insert("", "end", iid=row["id"], values=(
                row["id"], row["code"], row["device_name"],
                freq,
                row["last_preventive_date"] or "-",
                next_date or "-",
                status
            ), tags=(tag,))
            
        self.tree.tag_configure("danger", foreground="red")
        self.tree.tag_configure("warning", foreground="orange")
        self.tree.tag_configure("success", foreground="green")
        self.tree.tag_configure("muted", foreground="gray")

    def _edit_device(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showinfo("تنبيه", "اختر جهازاً أولاً", parent=self.app)
        device_id = int(sel[0])
        from modules.maintenance import DeviceDialog
        DeviceDialog(self.app, self.company_id, self._refresh, device_id=device_id)

    def _print(self):
        from printing.report_base import export_tree_to_pdf
        export_tree_to_pdf(self.tree, "الصيانة الوقائية", "preventive_maintenance", self.company_id)

    def _generate_requests(self):
        today = datetime.now().strftime("%Y-%m-%d")
        conn = get_conn(); cur = conn.cursor()
        
        # جلب الأجهزة المفعلة فقط والتي استحقت الصيانة
        cur.execute("""
            SELECT id, code, device_name, preventive_frequency_days
            FROM maintenance_devices
            WHERE company_id=? AND is_deleted=0 AND preventive_frequency_days > 0
              AND (next_preventive_date <= ? OR next_preventive_date IS NULL)
        """, (self.company_id, today))
        
        devices = cur.fetchall()
        if not devices:
            conn.close()
            return messagebox.showinfo("تنبيه", "لا توجد أجهزة مستحقة للصيانة الوقائية حالياً (تأكد من تفعيل دورية الصيانة في شاشة الجهاز).", parent=self.app)

        if not messagebox.askyesno("تأكيد", f"تم العثور على {len(devices)} جهاز مستحق. هل تريد توليد طلبات صيانة لهم؟", parent=self.app):
            conn.close()
            return

        try:
            for d in devices:
                req_no = generate_code_safe("maintenance_requests", "REQ-", self.company_id, 4)
                cur.execute("""
                    INSERT INTO maintenance_requests
                    (company_id, request_no, request_date, device_id, status, problem_description, request_type)
                    VALUES (?, ?, ?, ?, 'received', 'صيانة وقائية دورية', 'preventive')
                """, (self.company_id, req_no, today, d["id"]))
                
                next_date = (datetime.now() + timedelta(days=d["preventive_frequency_days"])).strftime("%Y-%m-%d")
                cur.execute("""
                    UPDATE maintenance_devices 
                    SET last_preventive_date=?, next_preventive_date=?
                    WHERE id=?
                """, (today, next_date, d["id"]))
                
            conn.commit()
            messagebox.showinfo("تم", f"تم توليد {len(devices)} طلب صيانة بنجاح.", parent=self.app)
            self._refresh()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self.app)
        finally:
            conn.close()