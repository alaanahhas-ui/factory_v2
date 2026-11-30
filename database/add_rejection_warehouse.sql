-- إضافة مخزن مرفوضات للكميات المرفوضة من فحص الجودة
-- يُستخدم لتخزين المنتجات المرفوضة من الفحص الجودة بشكل منفصل عن المخزن الرئيسي

-- حذف أي مخزن مرفوضات موجود (إذا كان) لإعادة إنشائه
DELETE FROM warehouses WHERE company_id = 1 AND warehouse_type = 'rejection';

-- إضافة مخزن المرفوضات
INSERT INTO warehouses (company_id, code, name, name_en, warehouse_type, location, is_active, is_deleted, created_at)
VALUES (
    1,
    'REJ-001',
    'مخزن المرفوضات',
    'Rejection Warehouse',
    'rejection',
    'مخزن مخصص للمنتجات المرفوضة من فحص الجودة',
    1,
    0,
    CURRENT_TIMESTAMP
);

-- عرض للمخزن المضاف
SELECT '✅ تم إضافة مخزن المرفوضات بنجاح' AS result;
