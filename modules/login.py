# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import messagebox
import hashlib
import os
from core.db import get_conn

class LoginWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Factory v3 - تسجيل الدخول")
        self.geometry("400x550")
        self.configure(bg="#F9FAFB")
        self.resizable(False, False)
        
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - 400) // 2
        y = (sh - 550) // 2
        self.geometry(f"400x550+{x}+{y}")

        self._build_ui()

    def _build_ui(self):
        company_name = "Factory v3"
        company_logo = ""
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT name, logo_path FROM companies WHERE id=1")
            row = cur.fetchone()
            if row:
                company_name = row["name"]
                company_logo = row["logo_path"]
            conn.close()
        except Exception:
            pass

        logo_frame = tk.Frame(self, bg="#F9FAFB")
        logo_frame.pack(pady=(30, 10))
        
        if company_logo and os.path.exists(company_logo):
            try:
                from PIL import Image, ImageTk
                img = Image.open(company_logo)
                img.thumbnail((120, 120))
                self._logo_img = ImageTk.PhotoImage(img)
                tk.Label(logo_frame, image=self._logo_img, bg="#F9FAFB").pack()
            except Exception:
                tk.Label(logo_frame, text="🏭", font=("Segoe UI Emoji", 40), bg="#F9FAFB").pack()
        else:
            tk.Label(logo_frame, text="🏭", font=("Segoe UI Emoji", 40), bg="#F9FAFB").pack()

        tk.Label(self, text=company_name, font=("Segoe UI", 18, "bold"), fg="#714B67", bg="#F9FAFB").pack(pady=(5, 0))
        tk.Label(self, text="نظام إدارة المصنع", font=("Segoe UI", 12), fg="#8B8B8B", bg="#F9FAFB").pack(pady=(0, 20))

        form = tk.Frame(self, bg="#FFFFFF", padx=20, pady=20, highlightbackground="#E0E0E0", highlightthickness=1)
        form.pack(padx=40, fill="x")

        tk.Label(form, text="اسم المستخدم", font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#4C4C4C").pack(anchor="e", pady=(0, 5))
        self.user_var = tk.StringVar(value="admin")
        tk.Entry(form, textvariable=self.user_var, font=("Segoe UI", 12), bg="#F9FAFB", relief="flat", highlightbackground="#E0E0E0", highlightthickness=1).pack(fill="x", ipady=5, pady=(0, 15))

        tk.Label(form, text="كلمة المرور", font=("Segoe UI", 10, "bold"), bg="#FFFFFF", fg="#4C4C4C").pack(anchor="e", pady=(0, 5))
        self.pass_var = tk.StringVar()
        tk.Entry(form, textvariable=self.pass_var, show="*", font=("Segoe UI", 12), bg="#F9FAFB", relief="flat", highlightbackground="#E0E0E0", highlightthickness=1).pack(fill="x", ipady=5, pady=(0, 20))

        btn = tk.Button(form, text="دخول", font=("Segoe UI", 12, "bold"), bg="#714B67", fg="white", relief="flat", cursor="hand2", command=self._login)
        btn.pack(fill="x", ipady=8)

        self.bind("<Return>", lambda e: self._login())

    def _login(self):
        user = self.user_var.get().strip()
        pwd = self.pass_var.get()
        
        if not user or not pwd:
            messagebox.showwarning("تنبيه", "أدخل اسم المستخدم وكلمة المرور")
            return

        pwd_hash = hashlib.sha256(pwd.encode()).hexdigest()
        
        conn = get_conn()
        cur = conn.cursor()
        
        # استعلام آمن: نحاول جلب permissions_json إذا كان موجوداً، وإلا نتجاهله
        try:
            cur.execute(
                "SELECT id, username, full_name, role, permissions_json FROM users WHERE username=? AND password_hash=? AND is_active=1",
                (user, pwd_hash)
            )
            row = cur.fetchone()
        except Exception:
            # إذا كان الحقل permissions_json غير موجود، نجلب بدونها
            cur.execute(
                "SELECT id, username, full_name, role FROM users WHERE username=? AND password_hash=? AND is_active=1",
                (user, pwd_hash)
            )
            row = cur.fetchone()
        
        conn.close()

        if row:
            user_data = dict(row)
            self.destroy()
            from core.app import MainApp
            app = MainApp(user_data=user_data)
            app.mainloop()
        else:
            messagebox.showerror("خطأ", "اسم المستخدم أو كلمة المرور غير صحيحة")