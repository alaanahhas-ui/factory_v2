# -*- coding: utf-8 -*-
from tkinter import filedialog, messagebox
from openpyxl import Workbook

def export_tree_to_excel(tree, title, filename_prefix):
    try:
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=f"{filename_prefix}.xlsx",
            filetypes=[("Excel Files", "*.xlsx")]
        )
        if not path: return False

        wb = Workbook()
        ws = wb.active
        ws.title = title[:30] # حد أقصى 31 حرف

        cols = tree["columns"]
        headers = [tree.heading(c)["text"] for c in cols]
        if "tree" in tree["show"]:
            headers = ["#"] + headers
        ws.append(headers)

        for child in tree.get_children():
            values = tree.item(child)["values"]
            if "tree" in tree["show"]:
                ws.append([tree.item(child)["text"]] + list(values))
            else:
                ws.append(list(values))

        # تنسيق الرؤوس
        for cell in ws[1]:
            cell.font = cell.font.copy(bold=True)

        wb.save(path)
        messagebox.showinfo("تم", "تم تصدير ملف Excel (XLSX) بنجاح!")
        return True
    except Exception as e:
        messagebox.showerror("خطأ", f"فشل التصدير: {str(e)}")
        return False
