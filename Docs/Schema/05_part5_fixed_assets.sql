-- ============================================================
-- Factory v3 - جداول الأصول الثابتة (Fixed Assets)
-- الإصدار: 9.1.0
-- التاريخ: 2026-11-01
-- المعيار: Odoo 17.0 + SAP S/4HANA
-- ============================================================

-- جدول فئات الأصول الثابتة
CREATE TABLE IF NOT EXISTS fixed_asset_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    depreciation_method TEXT NOT NULL DEFAULT 'straight_line', -- straight_line, declining_balance
    useful_life INTEGER NOT NULL DEFAULT 5, -- بالسنوات
    depreciation_rate REAL DEFAULT 20.0, -- نسبة الإهلاك السنوية للقسط المتناقص
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    updated_at TIMESTAMP,
    updated_by INTEGER,
    is_deleted INTEGER DEFAULT 0,
    deleted_at TIMESTAMP,
    deleted_by INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id),
    FOREIGN KEY (updated_by) REFERENCES users(id),
    FOREIGN KEY (deleted_by) REFERENCES users(id)
);

-- جدول الأصول الثابتة
CREATE TABLE IF NOT EXISTS fixed_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    category_id INTEGER,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    serial_number TEXT,
    cost REAL NOT NULL DEFAULT 0.0,
    accumulated_depreciation REAL DEFAULT 0.0,
    net_book_value REAL DEFAULT 0.0,
    purchase_date DATE,
    put_in_service_date DATE,
    location TEXT,
    supplier_id INTEGER,
    account_id INTEGER, -- حساب الأصل الثابت في شجرة الحسابات
    depreciation_account_id INTEGER, -- حساب الإهلاك
    accumulated_depreciation_account_id INTEGER, -- حساب مجمع الإهلاك
    status TEXT DEFAULT 'active', -- active, inactive, disposed, sold
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    updated_at TIMESTAMP,
    updated_by INTEGER,
    is_deleted INTEGER DEFAULT 0,
    deleted_at TIMESTAMP,
    deleted_by INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES fixed_asset_categories(id) ON DELETE SET NULL,
    FOREIGN KEY (supplier_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (depreciation_account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (accumulated_depreciation_account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users(id),
    FOREIGN KEY (updated_by) REFERENCES users(id),
    FOREIGN KEY (deleted_by) REFERENCES users(id)
);

-- جدول سجل الإهلاك
CREATE TABLE IF NOT EXISTS depreciation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    asset_id INTEGER NOT NULL,
    depreciation_date DATE NOT NULL,
    amount REAL NOT NULL DEFAULT 0.0,
    accumulated_depreciation REAL NOT NULL DEFAULT 0.0,
    net_book_value REAL NOT NULL DEFAULT 0.0,
    depreciation_method TEXT,
    journal_entry_id INTEGER, -- ربط بالقيد المحاسبي
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES fixed_assets(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- جدول تحويلات الأصول
CREATE TABLE IF NOT EXISTS asset_transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    asset_id INTEGER NOT NULL,
    from_location TEXT NOT NULL,
    to_location TEXT NOT NULL,
    transfer_date DATE NOT NULL,
    transfer_type TEXT DEFAULT 'internal', -- internal, external
    reason TEXT,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES fixed_assets(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- جدول التخلص من الأصول
CREATE TABLE IF NOT EXISTS asset_disposal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    asset_id INTEGER NOT NULL,
    disposal_date DATE NOT NULL,
    disposal_type TEXT NOT NULL, -- sale, scrap, donation, loss
    sale_amount REAL DEFAULT 0.0,
    accumulated_depreciation REAL DEFAULT 0.0,
    net_book_value REAL DEFAULT 0.0,
    gain_loss REAL DEFAULT 0.0, -- ربح أو خسارة
    buyer_id INTEGER, -- معرف المشتري (إذا كان بيع)
    journal_entry_id INTEGER, -- ربط بالقيد المحاسبي
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES fixed_assets(id) ON DELETE CASCADE,
    FOREIGN KEY (buyer_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- ============================================================
-- Indexes (الفهارس)
-- ============================================================

-- فهارس لفئات الأصول
CREATE INDEX IF NOT EXISTS idx_fixed_asset_categories_company ON fixed_asset_categories(company_id);
CREATE INDEX IF NOT EXISTS idx_fixed_asset_categories_code ON fixed_asset_categories(code);

-- فهارس للأصول الثابتة
CREATE INDEX IF NOT EXISTS idx_fixed_assets_company ON fixed_assets(company_id);
CREATE INDEX IF NOT EXISTS idx_fixed_assets_category ON fixed_assets(category_id);
CREATE INDEX IF NOT EXISTS idx_fixed_assets_code ON fixed_assets(code);
CREATE INDEX IF NOT EXISTS idx_fixed_assets_purchase_date ON fixed_assets(purchase_date);
CREATE INDEX IF NOT EXISTS idx_fixed_assets_supplier ON fixed_assets(supplier_id);
CREATE INDEX IF NOT EXISTS idx_fixed_assets_status ON fixed_assets(status);

-- فهارس لسجل الإهلاك
CREATE INDEX IF NOT EXISTS idx_depreciation_history_company ON depreciation_history(company_id);
CREATE INDEX IF NOT EXISTS idx_depreciation_history_asset ON depreciation_history(asset_id);
CREATE INDEX IF NOT EXISTS idx_depreciation_history_date ON depreciation_history(depreciation_date);
CREATE INDEX IF NOT EXISTS idx_depreciation_history_journal ON depreciation_history(journal_entry_id);

-- فهارس لتحويلات الأصول
CREATE INDEX IF NOT EXISTS idx_asset_transfers_company ON asset_transfers(company_id);
CREATE INDEX IF NOT EXISTS idx_asset_transfers_asset ON asset_transfers(asset_id);
CREATE INDEX IF NOT EXISTS idx_asset_transfers_date ON asset_transfers(transfer_date);

-- فهارس للتخلص من الأصول
CREATE INDEX IF NOT EXISTS idx_asset_disposal_company ON asset_disposal(company_id);
CREATE INDEX IF NOT EXISTS idx_asset_disposal_asset ON asset_disposal(asset_id);
CREATE INDEX IF NOT EXISTS idx_asset_disposal_date ON asset_disposal(disposal_date);
CREATE INDEX IF NOT EXISTS idx_asset_disposal_journal ON asset_disposal(journal_entry_id);

-- ============================================================
-- Views (الطرق)
-- ============================================================

-- عرض ملخص الأصول الثابتة
CREATE VIEW IF NOT EXISTS v_fixed_assets_summary AS
SELECT
    fa.id,
    fa.code,
    fa.name,
    fac.name as category_name,
    fa.cost,
    fa.accumulated_depreciation,
    fa.net_book_value,
    fa.purchase_date,
    fa.status,
    fa.location,
    p.name as supplier_name
FROM fixed_assets fa
LEFT JOIN fixed_asset_categories fac ON fa.category_id = fac.id
LEFT JOIN partners p ON fa.supplier_id = p.id
WHERE fa.is_deleted = 0;

-- عرض سجل الإهلاك مع تفاصيل الأصل
CREATE VIEW IF NOT EXISTS v_depreciation_with_assets AS
SELECT
    dh.id,
    dh.depreciation_date,
    dh.amount,
    dh.accumulated_depreciation,
    dh.net_book_value,
    fa.code as asset_code,
    fa.name as asset_name,
    fac.name as category_name
FROM depreciation_history dh
JOIN fixed_assets fa ON dh.asset_id = fa.id
LEFT JOIN fixed_asset_categories fac ON fa.category_id = fac.id;

-- عرض تحويلات الأصول مع تفاصيل الأصل
CREATE VIEW IF NOT EXISTS v_transfers_with_assets AS
SELECT
    at.id,
    at.transfer_date,
    at.from_location,
    at.to_location,
    at.transfer_type,
    fa.code as asset_code,
    fa.name as asset_name
FROM asset_transfers at
JOIN fixed_assets fa ON at.asset_id = fa.id;

-- عرض التخلص من الأصول مع تفاصيل الأصل
CREATE VIEW IF NOT EXISTS v_disposal_with_assets AS
SELECT
    ad.id,
    ad.disposal_date,
    ad.disposal_type,
    ad.sale_amount,
    ad.gain_loss,
    fa.code as asset_code,
    fa.name as asset_name,
    p.name as buyer_name
FROM asset_disposal ad
JOIN fixed_assets fa ON ad.asset_id = fa.id
LEFT JOIN partners p ON ad.buyer_id = p.id;

-- ============================================================
-- Triggers (المشغلات)
-- ============================================================

-- تحديث updated_at تلقائياً لفئات الأصول
CREATE TRIGGER IF NOT EXISTS trg_fixed_asset_categories_update_timestamp
AFTER UPDATE ON fixed_asset_categories
FOR EACH ROW
BEGIN
    UPDATE fixed_asset_categories SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- تحديث updated_at تلقائياً للأصول الثابتة
CREATE TRIGGER IF NOT EXISTS trg_fixed_assets_update_timestamp
AFTER UPDATE ON fixed_assets
FOR EACH ROW
BEGIN
    UPDATE fixed_assets SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- تحديث القيمة الدفترية تلقائياً عند تحديث الإهلاك
CREATE TRIGGER IF NOT EXISTS trg_fixed_assets_update_net_book_value
AFTER UPDATE OF accumulated_depreciation ON fixed_assets
FOR EACH ROW
BEGIN
    UPDATE fixed_assets SET net_book_value = cost - accumulated_depreciation WHERE id = NEW.id;
END;

-- ============================================================
-- بيانات أولية (Seed Data)
-- ============================================================

-- إضافة فئات أصول افتراضية للشركة 1
INSERT OR IGNORE INTO fixed_asset_categories (company_id, code, name, depreciation_method, useful_life, depreciation_rate, notes, created_by)
VALUES
(1, 'BULD', 'مباني', 'straight_line', 50, 2.0, 'المباني والمنشآت', 1),
(1, 'LAND', 'أراضي', 'straight_line', 0, 0.0, 'الأراضي (لا تُهلك)', 1),
(1, 'MACH', 'معدات وآلات', 'straight_line', 10, 10.0, 'المعدات والآلات الصناعية', 1),
(1, 'VEHI', 'مركبات', 'straight_line', 5, 20.0, 'السيارات والمركبات', 1),
(1, 'COMP', 'حاسبات ومعدات مكتبية', 'straight_line', 3, 33.33, 'الحاسبات والطابعات والأثاث', 1),
(1, 'FURN', 'أثاث وتجهيزات', 'straight_line', 5, 20.0, 'الأثاث والتجهيزات المكتبية', 1);

-- ============================================================
-- ملاحظات مهمة
-- ============================================================
-- 1. يجب إنشاء الجداول بالترتيب: companies -> partners -> users -> chart_of_accounts -> journal_entries -> fixed_asset_categories -> fixed_assets -> depreciation_history -> asset_transfers -> asset_disposal
-- 2. يمكن ربط الأصول بالقيود المحاسبية عبر journal_entry_id
-- 3. الإهلاك يتم حسابه بناءً على طريقة الإهلاك المحددة في الفئة
-- 4. القيمة الدفترية = التكلفة - مجمع الإهلاك
-- 5. حالات الأصل: active (نشط), inactive (غير نشط), disposed (متخلص منه), sold (تم بيعه)
-- 6. أنواع التخلص: sale (بيع), scrap (تخريد), donation (تبرع), loss (فقدان)
