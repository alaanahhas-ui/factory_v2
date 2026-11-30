-- ============================================================
-- Script 37: Add Invoice Details to Sales Return Lines
-- ============================================================
-- إضافة أعمدة رقم وتاريخ الفاتورة الأصلية لجدول سطور المرتجعات
-- ============================================================

ALTER TABLE sales_return_lines ADD COLUMN invoice_no TEXT;
ALTER TABLE sales_return_lines ADD COLUMN invoice_date TEXT;