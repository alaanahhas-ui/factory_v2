"""
شاشة معاينة الطباعة (Preview) - زي Yoken
=========================================
- تعرض PDF كصورة داخل النافذة
- تكبير/تصغير
- أزرار طباعة وحفظ
"""
import os
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# استخدام pymupdf بدلاً من fitz لتجنب التحذيرات
try:
    import pymupdf
    FITZ_AVAILABLE = True
except ImportError:
    FITZ_AVAILABLE = False

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


class PrintPreviewWindow(tk.Toplevel):
    def __init__(self, parent, pdf_path=None, title="معاينة الطباعة",
                 on_print=None, on_export_excel=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.on_print_callback = on_print
        self.on_export_excel_callback = on_export_excel
        self._zoom = 1.0
        self._current_page = 0
        self._doc = None
        self._tk_img = None

        self.title(title)
        self.transient(parent)
        self.grab_set()
        try:
            self.state("zoomed")
        except tk.TclError:
            self.geometry("1200x800")

        self._build_ui()
        self._load_pdf()

    def _build_ui(self):
        # Toolbar
        toolbar = tk.Frame(self, bg="#2c3e50", height=52)
        toolbar.pack(side="top", fill="x")

        btn = {"font": ("Cairo", 11, "bold"), "fg": "white", "bd": 0,
               "padx": 14, "pady": 8, "cursor": "hand2",
               "activebackground": "#1a252f", "activeforeground": "white"}

        tk.Button(toolbar, text="🖨️ طباعة", bg="#27ae60", command=self._do_print, **btn).pack(side="left", padx=4, pady=6)
        tk.Button(toolbar, text="💾 حفظ PDF", bg="#2980b9", command=self._save_pdf, **btn).pack(side="left", padx=4, pady=6)
        
        if self.on_export_excel_callback:
            tk.Button(toolbar, text="📊 تصدير Excel", bg="#8e44ad", command=self._export_excel, **btn).pack(side="left", padx=4, pady=6)

        tk.Button(toolbar, text="🔍+", bg="#34495e", command=lambda: self._zoom_by(1.2), **btn).pack(side="left", padx=4, pady=6)
        tk.Button(toolbar, text="🔍-", bg="#34495e", command=lambda: self._zoom_by(0.8), **btn).pack(side="left", padx=4, pady=6)
        tk.Button(toolbar, text="↩️", bg="#34495e", command=self._reset_zoom, **btn).pack(side="left", padx=4, pady=6)

        tk.Button(toolbar, text="❌ إغلاق", bg="#c0392b", command=self.destroy, **btn).pack(side="right", padx=4, pady=6)

        # [P03-PREVIEW] Navigation buttons
        tk.Button(toolbar, text="▶️", bg="#34495e", command=self._next_page, **btn).pack(side="right", padx=2, pady=6)
        self.page_label = tk.Label(toolbar, text="", bg="#2c3e50", fg="white", font=("Cairo", 11, "bold"))
        self.page_label.pack(side="right", padx=10)
        tk.Button(toolbar, text="◀️", bg="#34495e", command=self._prev_page, **btn).pack(side="right", padx=2, pady=6)

        # Canvas
        canvas_frame = tk.Frame(self, bg="#7f8c8d")
        canvas_frame.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(canvas_frame, bg="#7f8c8d", highlightthickness=0)
        v_scroll = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        h_scroll = ttk.Scrollbar(canvas_frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        
        v_scroll.pack(side="right", fill="y")
        h_scroll.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.canvas.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
        self.bind("<Escape>", lambda e: self.destroy())

        # Status
        self.status = tk.Label(self, text="جاهز", anchor="w", bg="#ecf0f1", font=("Cairo", 10), padx=10)
        self.status.pack(side="bottom", fill="x")

    def _load_pdf(self):
        if not self.pdf_path or not os.path.exists(self.pdf_path):
            self._show_message("⚠️ لا يوجد ملف PDF للمعاينة")
            return

        if not FITZ_AVAILABLE or not PIL_AVAILABLE:
            self._show_message("⚠️ مكتبة PyMuPDF أو Pillow غير مثبتة.\nشغّل: pip install pymupdf Pillow")
            return

        try:
            self._doc = pymupdf.open(self.pdf_path)
            self._render_page()
        except Exception as e:
            self._show_message(f"خطأ في فتح PDF:\n{e}")

    def _render_page(self):
        if not self._doc:
            return
        try:
            self.canvas.delete("all")
            page = self._doc[self._current_page]
            mat = pymupdf.Matrix(self._zoom * 1.5, self._zoom * 1.5)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            self._tk_img = ImageTk.PhotoImage(img)
            self.canvas.create_image(20, 20, anchor="nw", image=self._tk_img)
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self.page_label.config(text=f"صفحة {self._current_page + 1} / {len(self._doc)}")
        except Exception as e:
            self._show_message(f"خطأ في العرض: {e}")

    def _next_page(self):
        if self._doc and self._current_page < len(self._doc) - 1:
            self._current_page += 1
            self._render_page()

    def _prev_page(self):
        if self._doc and self._current_page > 0:
            self._current_page -= 1
            self._render_page()

    def _zoom_by(self, factor):
        self._zoom = max(0.2, min(4.0, self._zoom * factor))
        self._render_page()

    def _reset_zoom(self):
        self._zoom = 1.0
        self._render_page()

    def _on_ctrl_wheel(self, event):
        self._zoom_by(1.1 if event.delta > 0 else 0.9)

    def _do_print(self):
        if self.pdf_path and os.path.exists(self.pdf_path):
            try:
                if self.on_print_callback:
                    self.on_print_callback()
                else:
                    os.startfile(self.pdf_path, "print")
            except Exception as e:
                messagebox.showerror("خطأ", str(e), parent=self)

    def _save_pdf(self):
        if self.pdf_path and os.path.exists(self.pdf_path):
            dest = filedialog.asksaveasfilename(parent=self, defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
            if dest:
                shutil.copy2(self.pdf_path, dest)
                messagebox.showinfo("تم", "تم حفظ الملف", parent=self)

    def _export_excel(self):
        if self.on_export_excel_callback:
            self.on_export_excel_callback()

    def _show_message(self, msg):
        self.canvas.delete("all")
        self.canvas.create_text(500, 300, text=msg, font=("Cairo", 14), fill="#2c3e50", width=700, justify="center")

    def destroy(self):
        if self._doc:
            self._doc.close()
        super().destroy()
