-- ============================================================
-- إضافة جدول إعادة تقييم الأصول الثابتة
-- ============================================================

-- جدول إعادة تقييم الأصول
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
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id) REFERENCES fixed_assets(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- فهرس للبحث السريع
CREATE INDEX IF NOT EXISTS idx_asset_revaluations_company ON asset_revaluations(company_id);
CREATE INDEX IF NOT EXISTS idx_asset_revaluations_asset ON asset_revaluations(asset_id);
CREATE INDEX IF NOT EXISTS idx_asset_revaluations_date ON asset_revaluations(revaluation_date);
CREATE INDEX IF NOT EXISTS idx_asset_revaluations_journal ON asset_revaluations(journal_entry_id);

-- عرض إعادة التقييم مع تفاصيل الأصل
CREATE VIEW IF NOT EXISTS v_revaluations_with_assets AS
SELECT
    ar.id,
    ar.revaluation_date,
    ar.old_value,
    ar.new_value,
    ar.difference,
    ar.notes,
    fa.code as asset_code,
    fa.name as asset_name,
    fac.name as category_name
FROM asset_revaluations ar
JOIN fixed_assets fa ON ar.asset_id = fa.id
LEFT JOIN fixed_asset_categories fac ON fa.category_id = fac.id;
