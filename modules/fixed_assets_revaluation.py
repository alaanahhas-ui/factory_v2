# -*- coding: utf-8 -*-
"""
Factory v3 — Asset Revaluation Module
=====================================
إعادة تقييم الأصول الثابتة
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from core.db import get_conn
from core.ui_helpers import get_colors, make_button, setup_dynamic_window
from core.accounting_engine import post_entry, get_mapping


class AssetRevaluationDialog(tk.Toplevel):
    """نافذة إعادة تقييم الأصل"""
    
    def __init__(self, parent, company_id, asset_id, on_save):
        super().__init__(parent)
        self.parent = parent
        self.company_id = company_id
        self.asset_id = asset_id
        self.on_save = on_save
        
        c = get_colors()
        setup_dynamic_window(self, "إعادة تقييم أصل", 500, 400)
        self.configure(bg=c["bg"])
        self.transient(parent)
        self.grab_set()

        self._load_asset()
        self._build(c)

    def _load_asset(self):
        """تحميل بيانات الأصل"""
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT code, name, purchase_value, current_book_value, account_asset_id "
            "FROM fixed_assets WHERE id=?",
            (self.asset_id,)
        )
        self.asset = cur.fetchone()
        conn.close()
        
        if not self.asset:
            messagebox.showerror("خطأ", "الأصل غير موجود", parent=self)
            self.destroy()
            return

    def _build(self, c):
        """بناء الواجهة"""
        f = tk.Frame(self, bg=c["bg"])
        f.pack(fill="both", expand=True, padx=20, pady=15)
        
        # عرض معلومات الأصل
        tk.Label(
            f, text=f"الأصل: {self.asset['code']} - {self.asset['name']}",
            bg=c["bg"], font=("Arial", 11, "bold"), fg=c["primary"]
        ).grid(row=0, column=0, columnspan=2, pady=10)
        
        # القيمة الدفترية الحالية
        tk.Label(f, text="القيمة الدفترية الحالية:", bg=c["bg"], font=("Arial", 10)).grid(
            row=1, column=0, sticky="e", padx=5, pady=6
        )
        book_val = self.asset['current_book_value'] if self.asset['current_book_value'] else 0
        tk.Label(
            f, text=f"{float(book_val):,.2f}",
            bg=c["bg"], font=("Arial", 10, "bold")
        ).grid(row=1, column=1, sticky="w", padx=5, pady=6)

        # القيمة الجديدة
        tk.Label(f, text="القيمة الجديدة *:", bg=c["bg"], font=("Arial", 10, "bold")).grid(
            row=2, column=0, sticky="e", padx=5, pady=6
        )
        self.new_val_var = tk.StringVar(value=str(book_val))
        tk.Entry(f, textvariable=self.new_val_var, width=20).grid(
            row=2, column=1, sticky="w", padx=5, pady=6
        )

        # تاريخ التقييم
        tk.Label(f, text="تاريخ التقييم *:", bg=c["bg"]).grid(
            row=3, column=0, sticky="e", padx=5, pady=6
        )
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(f, textvariable=self.date_var, width=20).grid(
            row=3, column=1, sticky="w", padx=5, pady=6
        )

        # الملاحظات
        tk.Label(f, text="ملاحظات:", bg=c["bg"]).grid(
            row=4, column=0, sticky="ne", padx=5, pady=6
        )
        self.notes_text = tk.Text(f, width=30, height=3)
        self.notes_text.grid(row=4, column=1, sticky="w", padx=5, pady=6)

        # الأزرار
        btn = tk.Frame(f, bg=c["bg"])
        btn.grid(row=5, column=0, columnspan=2, pady=20)
        make_button(btn, "💾 حفظ التقييم", self._save, "success", 15).pack(side="right", padx=10)
        make_button(btn, "❌ إلغاء", self.destroy, "danger", 15).pack(side="right", padx=10)

    def _save(self):
        """حفظ إعادة التقييم"""
        try:
            new_val = float(self.new_val_var.get() or 0)
        except ValueError:
            return messagebox.showwarning("تنبيه", "أدخل قيمة صحيحة", parent=self)

        old_val = float(self.asset['current_book_value'])
        if abs(new_val - old_val) < 0.01:
            return messagebox.showwarning("تنبيه", "القيمة الجديدة مطابقة للقيمة الحالية", parent=self)

        diff = new_val - old_val
        notes = self.notes_text.get("1.0", "end").strip()
        date_str = self.date_var.get()

        conn = get_conn()
        cur = conn.cursor()
        try:
            # 1. التحقق من وجود الجدول وإنشاؤه إذا لم يكن موجوداً
            cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='asset_revaluations'"
            )
            if not cur.fetchone():
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS asset_revaluations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        company_id INTEGER NOT NULL,
                        asset_id INTEGER NOT NULL,
                        revaluation_date TEXT NOT NULL,
                        old_value REAL NOT NULL,
                        new_value REAL NOT NULL,
                        difference REAL NOT NULL,
                        journal_entry_id INTEGER,
                        notes TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                conn.commit()

            # 2. الحصول على حساب الأصل
            asset_acc = self.asset['account_asset_id'] if self.asset['account_asset_id'] else get_mapping(
                "fixed_assets_account", self.company_id
            )
            if not asset_acc:
                asset_acc = get_mapping("inventory_account", self.company_id)
            if not asset_acc:
                return messagebox.showerror(
                    "خطأ",
                    "حساب الأصل غير معرف في account_mapping.\n"
                    "يرجى تعيين fixed_assets_account أو inventory_account",
                    parent=self
                )

            # 3. إعداد القيد المحاسبي
            if diff > 0:
                # زيادة: مدين الأصل، دائن احتياطي إعادة التقييم
                surplus_acc = get_mapping("revaluation_surplus_account", self.company_id)
                if not surplus_acc:
                    surplus_acc = get_mapping("equity_account", self.company_id)
                if not surplus_acc:
                    return messagebox.showerror(
                        "خطأ",
                        "حساب احتياطي إعادة التقييم غير معرف.\n"
                        "يرجى تعيين revaluation_surplus_account في account_mapping",
                        parent=self
                    )
                je_lines = [
                    {
                        "account_id": asset_acc,
                        "debit": diff,
                        "credit": 0,
                        "description": f"إعادة تقييم - {self.asset['name']}"
                    },
                    {
                        "account_id": surplus_acc,
                        "debit": 0,
                        "credit": diff,
                        "description": f"احتياطي إعادة التقييم - {self.asset['name']}"
                    }
                ]
            else:
                # نقص: مدين خسارة إعادة التقييم، دائن الأصل
                deficit_acc = get_mapping("revaluation_deficit_account", self.company_id)
                if not deficit_acc:
                    deficit_acc = get_mapping("loss_account", self.company_id)
                if not deficit_acc:
                    return messagebox.showerror(
                        "خطأ",
                        "حساب خسارة إعادة التقييم غير معرف.\n"
                        "يرجى تعيين revaluation_deficit_account في account_mapping",
                        parent=self
                    )
                je_lines = [
                    {
                        "account_id": deficit_acc,
                        "debit": abs(diff),
                        "credit": 0,
                        "description": f"خسارة إعادة التقييم - {self.asset['name']}"
                    },
                    {
                        "account_id": asset_acc,
                        "debit": 0,
                        "credit": abs(diff),
                        "description": f"تخفيض قيمة الأصل - {self.asset['name']}"
                    }
                ]

            # 4. إنشاء القيد المحاسبي
            entry_id = post_entry(
                company_id=self.company_id,
                description=f"إعادة تقييم أصل {self.asset['code']}",
                lines=je_lines,
                source_type="asset_revaluation",
                source_id=self.asset_id,
                entry_date=date_str,
                conn=conn
            )

            # 5. تحديث الأصل
            cur.execute("""
                UPDATE fixed_assets 
                SET purchase_value = purchase_value + ?, 
                    current_book_value = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id=?
            """, (diff, new_val, self.asset_id))

            # 6. تسجيل في جدول السجل
            cur.execute("""
                INSERT INTO asset_revaluations 
                (company_id, asset_id, revaluation_date, old_value, new_value, 
                 difference, journal_entry_id, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (self.company_id, self.asset_id, date_str, old_val, new_val, 
                  diff, entry_id, notes))

            conn.commit()
            messagebox.showinfo(
                "تم",
                "تم إعادة التقييم بنجاح وإنشاء قيد محاسبي.",
                parent=self
            )
            self.destroy()
            self.on_save()
        except Exception as e:
            conn.rollback()
            messagebox.showerror("خطأ", str(e), parent=self)
        finally:
            conn.close()
