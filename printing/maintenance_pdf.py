# -*- coding: utf-8 -*-
"""Factory v3 — Maintenance PDF (v3.0)"""
import os
from core.db import get_conn
from printing.pdf_base import build_document, get_company_info, get_letterhead, fmt_num, fmt_date

def preview_maintenance_request(request_id, company_id=1):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("""
        SELECT r.*, d.device_name, d.serial_no, d.brand, d.model,
               p.name AS partner_name, p.phone AS partner_phone,
               e.name AS technician_name
        FROM maintenance_requests r
        LEFT JOIN maintenance_devices d ON r.device_id = d.id
        LEFT JOIN partners p ON d.partner_id = p.id
        LEFT JOIN employees e ON r.technician_id = e.id
        WHERE r.id=?
    """, (request_id,))
    req = cur.fetchone()
    if not req:
        conn.close()
        raise Exception("إذن الصيانة غير موجود")
    req = dict(req)

    info = get_company_info(company_id, conn)
    letterhead = get_letterhead(company_id, "maintenance_request", conn)
    conn.close()

    prio_ar = {"low": "منخفضة", "normal": "عادية", "high": "عالية", "urgent": "عاجلة"}
    status_ar = {"received": "مستلم", "diagnosing": "فحص", "repairing": "تحت الإصلاح", "done": "منتهي", "delivered": "تم التسليم", "cancelled": "ملغى"}

    header_fields = [
        ("رقم الطلب", req.get("request_no", "-")), ("التاريخ", fmt_date(req.get("request_date"))),
        ("الجهاز", req.get("device_name", "-")), ("السيريال", req.get("serial_no", "-")),
        ("الماركة/الموديل", f"{req.get('brand') or '-'} / {req.get('model') or '-'}"),
        ("العميل", req.get("partner_name", "-")), ("الهاتف", req.get("partner_phone", "-")),
        ("الفني", req.get("technician_name", "-")), ("الأولوية", prio_ar.get(req.get("priority"), req.get("priority", "-"))),
        ("الحالة", status_ar.get(req.get("status"), req.get("status", "-"))),
        ("التسليم المتوقع", fmt_date(req.get("estimated_delivery_date"))), ("التكلفة", fmt_num(req.get("total_cost"))),
    ]

    lines_data = [{"#": 1, "desc": req.get("problem_description", "-"), "notes": req.get("notes", "-")}]
    columns = [("#", "#", 6, "CENTER"), ("desc", "وصف المشكلة", 60, "RIGHT"), ("notes", "ملاحظات", 34, "RIGHT")]

    pdf_path = build_document(
        company_info=info, doc_title=f"إذن صيانة - {req.get('request_no')}",
        doc_header_fields=header_fields, lines_data=lines_data, lines_columns=columns,
        totals_data=None, signatures=["الفني", "مدير الصيانة", "العميل"],
        notes=req.get("notes") or "", qr_data=f"MAINT:{req.get('request_no')}",
        orientation="portrait", letterhead=letterhead
    )

    if pdf_path:
        from core.ui_helpers import show_preview
        show_preview(None, pdf_path, f"إذن صيانة {req.get('request_no')}")
    return pdf_path
