-- ============================================================
-- Factory v3 — Schema PART 2: Products + Inventory + Accounting
-- ============================================================
-- Script: 02_part2_products_inventory_accounting.sql
-- Odoo:   product, stock, account
-- Date:   2026-10-23
-- Tables: 25
-- ============================================================
-- ⚠️ Dry-run — للمراجعة فقط
-- ============================================================

PRAGMA foreign_keys = ON;


-- ============================================================
-- SECTION 4: PRODUCTS & INVENTORY (12 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 4.1 uom_categories — تصنيفات وحدات القياس
-- Odoo: uom.category
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uom_categories (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ------------------------------------------------------------
-- 4.2 uoms — وحدات القياس
-- Odoo: uom.uom
-- SAP:  T006
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uoms (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    category_id             INTEGER NOT NULL,
    code                    TEXT NOT NULL,             -- PCS, KG, L, M, BOX, ...
    name                    TEXT NOT NULL,             -- قطعة، كيلو، لتر، متر، كرتونة
    name_en                 TEXT,
    rounding                REAL NOT NULL DEFAULT 0.01,
    uom_type                TEXT NOT NULL DEFAULT 'reference',  -- reference / bigger / smaller
    factor                  REAL NOT NULL DEFAULT 1.0,  -- ratio to reference uom
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES uom_categories(id) ON DELETE CASCADE,
    UNIQUE(company_id, category_id, code)
);
CREATE INDEX IF NOT EXISTS idx_uoms_category ON uoms(category_id);
CREATE INDEX IF NOT EXISTS idx_uoms_code ON uoms(company_id, code);

-- ------------------------------------------------------------
-- 4.3 item_categories — تصنيفات الأصناف
-- Odoo: product.category
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS item_categories (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    parent_id               INTEGER,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    -- Default accounts (override account_mapping)
    inventory_account_id    INTEGER,
    cogs_account_id         INTEGER,
    sales_account_id        INTEGER,
    stock_input_account_id  INTEGER,
    stock_output_account_id INTEGER,
    notes                   TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES item_categories(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_item_categories_parent ON item_categories(parent_id);

-- ------------------------------------------------------------
-- 4.4 items — الأصناف
-- Odoo: product.template
-- SAP:  MARA
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS items (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    category_id             INTEGER,
    code                    TEXT NOT NULL,
    barcode                 TEXT,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    description             TEXT,
    item_type               TEXT NOT NULL DEFAULT 'finished',  -- raw / semi / finished / service / consumable
    -- UoM
    uom_id                  INTEGER,                  -- default UoM
    purchase_uom_id         INTEGER,                  -- for purchases
    sale_uom_id             INTEGER,                  -- for sales
    -- Pricing
    cost                    REAL NOT NULL DEFAULT 0,
    price                   REAL NOT NULL DEFAULT 0,
    price_currency          TEXT DEFAULT 'EGP',
    -- Tax
    is_taxable              INTEGER NOT NULL DEFAULT 0,
    tax_id                  INTEGER,
    default_tax_rate        REAL NOT NULL DEFAULT 0,
    -- Inventory
    stock                   REAL NOT NULL DEFAULT 0,
    min_stock               REAL NOT NULL DEFAULT 0,
    max_stock               REAL NOT NULL DEFAULT 0,
    reorder_level           REAL NOT NULL DEFAULT 0,
    has_serial              INTEGER NOT NULL DEFAULT 0,
    track_inventory         INTEGER NOT NULL DEFAULT 1,
    valuation_method        TEXT NOT NULL DEFAULT 'fifo',  -- fifo / average / standard
    -- Default accounts (override category / mapping)
    inventory_account_id    INTEGER,
    cogs_account_id         INTEGER,
    sales_account_id        INTEGER,
    -- Default supplier
    default_supplier_id     INTEGER,
    -- Shipping
    weight                  REAL NOT NULL DEFAULT 0,
    weight_uom_id           INTEGER,
    hs_code                 TEXT,                      -- harmonized system code
    origin_country          TEXT,
    -- Manufacturing
    is_manufactured         INTEGER NOT NULL DEFAULT 0,
    -- Media
    image_path              TEXT,
    -- Meta
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    deleted_at              TIMESTAMP,
    deleted_by              INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES item_categories(id) ON DELETE SET NULL,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (purchase_uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (sale_uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (tax_id) REFERENCES taxes(id) ON DELETE SET NULL,
    FOREIGN KEY (default_supplier_id) REFERENCES partners(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_items_company ON items(company_id);
CREATE INDEX IF NOT EXISTS idx_items_code ON items(company_id, code);
CREATE INDEX IF NOT EXISTS idx_items_barcode ON items(company_id, barcode);
CREATE INDEX IF NOT EXISTS idx_items_category ON items(category_id);
CREATE INDEX IF NOT EXISTS idx_items_type ON items(item_type);
CREATE INDEX IF NOT EXISTS idx_items_name ON items(name);

-- ------------------------------------------------------------
-- 4.5 item_suppliers — موردي الأصناف (vendor pricelist)
-- Odoo: product.supplierinfo
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS item_suppliers (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    item_id                 INTEGER NOT NULL,
    partner_id              INTEGER NOT NULL,           -- supplier
    supplier_item_code      TEXT,
    supplier_item_name      TEXT,
    price                   REAL NOT NULL DEFAULT 0,
    currency                TEXT DEFAULT 'EGP',
    min_qty                 REAL NOT NULL DEFAULT 1,
    lead_time_days          INTEGER NOT NULL DEFAULT 0,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_item_suppliers_item ON item_suppliers(item_id);
CREATE INDEX IF NOT EXISTS idx_item_suppliers_partner ON item_suppliers(partner_id);

-- ------------------------------------------------------------
-- 4.6 warehouses — المخازن
-- Odoo: stock.warehouse
-- SAP:  T001L (Storage Location)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS warehouses (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    branch_id               INTEGER,
    parent_id               INTEGER,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    warehouse_type          TEXT NOT NULL DEFAULT 'main',  -- main / sub / returns / under_inspection
    location                TEXT,
    address                 TEXT,
    phone                   TEXT,
    manager_id              INTEGER,                   -- FK → partners (employee)
    -- Default accounts
    inventory_account_id    INTEGER,
    stock_input_account_id  INTEGER,
    stock_output_account_id INTEGER,
    -- Meta
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL,
    FOREIGN KEY (parent_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_warehouses_company ON warehouses(company_id);
CREATE INDEX IF NOT EXISTS idx_warehouses_parent ON warehouses(parent_id);
CREATE INDEX IF NOT EXISTS idx_warehouses_type ON warehouses(warehouse_type);

-- ------------------------------------------------------------
-- 4.7 stock_locations — المواقع التفصيلية داخل المخازن
-- Odoo: stock.location
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_locations (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    warehouse_id            INTEGER NOT NULL,
    parent_id               INTEGER,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    location_type           TEXT NOT NULL DEFAULT 'internal',  -- internal / supplier / customer / inventory / production / scrap / transit
    barcode                 TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES stock_locations(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_stock_locations_warehouse ON stock_locations(warehouse_id);

-- ------------------------------------------------------------
-- 4.8 stock_moves — حركات المخزون
-- Odoo: stock.move
-- SAP:  MSEG
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_moves (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    item_id                 INTEGER NOT NULL,
    warehouse_id            INTEGER,
    from_location_id        INTEGER,
    to_location_id          INTEGER,
    move_type               TEXT NOT NULL,             -- in / out / transfer / adjust
    reference_type          TEXT,                      -- purchase / sale / return / opening / adjust / receipt_note / production / maintenance
    reference_id            INTEGER,
    reference_no            TEXT,
    quantity                REAL NOT NULL,
    uom_id                  INTEGER,
    unit_cost               REAL NOT NULL DEFAULT 0,
    total_cost              REAL NOT NULL DEFAULT 0,
    currency                TEXT DEFAULT 'EGP',
    move_date               TEXT NOT NULL,
    state                   TEXT NOT NULL DEFAULT 'draft',  -- draft / done / cancel
    journal_entry_id        INTEGER,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (from_location_id) REFERENCES stock_locations(id) ON DELETE SET NULL,
    FOREIGN KEY (to_location_id) REFERENCES stock_locations(id) ON DELETE SET NULL,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_stock_moves_item ON stock_moves(item_id, move_date);
CREATE INDEX IF NOT EXISTS idx_stock_moves_warehouse ON stock_moves(warehouse_id);
CREATE INDEX IF NOT EXISTS idx_stock_moves_ref ON stock_moves(reference_type, reference_id);
CREATE INDEX IF NOT EXISTS idx_stock_moves_date ON stock_moves(company_id, move_date);

-- ------------------------------------------------------------
-- 4.9 stock_move_lines — تفاصيل حركات المخزون (للـ serial/lot)
-- Odoo: stock.move.line
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_move_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    move_id                 INTEGER NOT NULL,
    item_id                 INTEGER NOT NULL,
    serial_id               INTEGER,                   -- FK → item_serials
    quantity                REAL NOT NULL,
    uom_id                  INTEGER,
    location_id             INTEGER,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (move_id) REFERENCES stock_moves(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (serial_id) REFERENCES item_serials(id) ON DELETE SET NULL,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (location_id) REFERENCES stock_locations(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_stock_move_lines_move ON stock_move_lines(move_id);
CREATE INDEX IF NOT EXISTS idx_stock_move_lines_serial ON stock_move_lines(serial_id);

-- ------------------------------------------------------------
-- 4.10 item_serials — السيريالات / اللوطات
-- Odoo: stock.lot (serial/lot)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS item_serials (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    item_id                 INTEGER NOT NULL,
    serial_no               TEXT NOT NULL,
    lot_no                  TEXT,
    status                  TEXT NOT NULL DEFAULT 'in_stock',  -- in_stock / sold / returned / scrap / delivered / reserved
    warehouse_id            INTEGER,
    purchase_invoice_id     INTEGER,
    sales_invoice_id        INTEGER,
    receipt_note_id         INTEGER,
    purchase_return_id      INTEGER,
    sales_return_id         INTEGER,
    unit_cost               REAL NOT NULL DEFAULT 0,
    expiry_date             TEXT,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    UNIQUE(company_id, serial_no)
);
CREATE INDEX IF NOT EXISTS idx_item_serials_item ON item_serials(item_id);
CREATE INDEX IF NOT EXISTS idx_item_serials_status ON item_serials(status);
CREATE INDEX IF NOT EXISTS idx_item_serials_serial ON item_serials(company_id, serial_no);

-- ------------------------------------------------------------
-- 4.11 inventory_transactions — حركات المخزون اليدوية (جرد / تسوية)
-- Odoo: stock.picking
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_transactions (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    trans_no                TEXT NOT NULL,
    trans_date              TEXT NOT NULL,
    trans_type              TEXT NOT NULL,             -- in / out / transfer / adjust
    warehouse_id            INTEGER,
    to_warehouse_id         INTEGER,
    reference_type          TEXT,
    reference_id            INTEGER,
    reference_no            TEXT,
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / posted / cancelled
    journal_entry_id        INTEGER,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (to_warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    UNIQUE(company_id, trans_no)
);
CREATE INDEX IF NOT EXISTS idx_inv_trans_date ON inventory_transactions(company_id, trans_date);
CREATE INDEX IF NOT EXISTS idx_inv_trans_type ON inventory_transactions(trans_type);
CREATE INDEX IF NOT EXISTS idx_inv_trans_status ON inventory_transactions(status);

-- ------------------------------------------------------------
-- 4.12 inventory_transaction_lines — تفاصيل حركات المخزون
-- Odoo: stock.move
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_transaction_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id          INTEGER NOT NULL,
    item_id                 INTEGER NOT NULL,
    uom_id                  INTEGER,
    quantity                REAL NOT NULL,
    unit_cost               REAL NOT NULL DEFAULT 0,
    total_cost              REAL NOT NULL DEFAULT 0,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (transaction_id) REFERENCES inventory_transactions(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_inv_lines_trans ON inventory_transaction_lines(transaction_id);
CREATE INDEX IF NOT EXISTS idx_inv_lines_item ON inventory_transaction_lines(item_id);


-- ============================================================
-- SECTION 5: ACCOUNTING (13 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 5.1 chart_of_accounts — دليل الحسابات
-- Odoo: account.account
-- SAP:  SKA1 / SKB1
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS chart_of_accounts (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    parent_id               INTEGER,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    account_type            TEXT NOT NULL,             -- asset / liability / equity / revenue / expense
    account_nature          TEXT NOT NULL DEFAULT 'debit',  -- debit / credit
    level                   INTEGER NOT NULL DEFAULT 1,
    is_group                INTEGER NOT NULL DEFAULT 0,  -- 1=group (no posting), 0=postable
    reconcile               INTEGER NOT NULL DEFAULT 0,
    deprecated              INTEGER NOT NULL DEFAULT 0,
    currency                TEXT DEFAULT 'EGP',
    opening_balance         REAL NOT NULL DEFAULT 0,
    opening_balance_type    TEXT DEFAULT 'debit',
    notes                   TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_coa_company ON chart_of_accounts(company_id);
CREATE INDEX IF NOT EXISTS idx_coa_code ON chart_of_accounts(company_id, code);
CREATE INDEX IF NOT EXISTS idx_coa_type ON chart_of_accounts(account_type);
CREATE INDEX IF NOT EXISTS idx_coa_parent ON chart_of_accounts(parent_id);

-- ------------------------------------------------------------
-- 5.2 account_groups — مجموعات الحسابات
-- Odoo: account.group
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS account_groups (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    parent_id               INTEGER,
    code_prefix_start       TEXT,
    code_prefix_end         TEXT,
    name                    TEXT NOT NULL,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES account_groups(id) ON DELETE SET NULL
);

-- ------------------------------------------------------------
-- 5.3 account_mapping — خريطة الحسابات
-- Odoo: (custom)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS account_mapping (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    mapping_key             TEXT NOT NULL,             -- inventory_account, cogs_account, ...
    account_id              INTEGER NOT NULL,
    description             TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE CASCADE,
    UNIQUE(company_id, mapping_key)
);
CREATE INDEX IF NOT EXISTS idx_mapping_key ON account_mapping(company_id, mapping_key);

-- ------------------------------------------------------------
-- 5.4 journals — الدفاتر اليومية
-- Odoo: account.journal
-- SAP:  (Customizing)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS journals (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    journal_type            TEXT NOT NULL,             -- sale / purchase / cash / bank / general / opening
    default_account_id      INTEGER,
    currency                TEXT DEFAULT 'EGP',
    sequence_id             INTEGER,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (default_account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_journals_type ON journals(journal_type);

-- ------------------------------------------------------------
-- 5.5 fiscal_years — السنوات المالية
-- Odoo: account.fiscal.year
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fiscal_years (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    name                    TEXT NOT NULL,
    start_date              TEXT NOT NULL,
    end_date                TEXT NOT NULL,
    status                  TEXT NOT NULL DEFAULT 'open',  -- open / closed / locked
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_fiscal_years_dates ON fiscal_years(company_id, start_date, end_date);

-- ------------------------------------------------------------
-- 5.6 periods — الفترات المحاسبية
-- Odoo: account.period
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS periods (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    fiscal_year_id          INTEGER NOT NULL,
    name                    TEXT NOT NULL,
    start_date              TEXT NOT NULL,
    end_date                TEXT NOT NULL,
    status                  TEXT NOT NULL DEFAULT 'open',  -- open / closed / locked
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (fiscal_year_id) REFERENCES fiscal_years(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_periods_dates ON periods(company_id, start_date, end_date);

-- ------------------------------------------------------------
-- 5.7 taxes — الضرائب
-- Odoo: account.tax
-- SAP:  (Customizing)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS taxes (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    tax_type                TEXT NOT NULL,             -- vat / table / withholding / addition / income
    rate                    REAL NOT NULL DEFAULT 0,
    include_in_price        INTEGER NOT NULL DEFAULT 0,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_taxes_type ON taxes(tax_type);
CREATE INDEX IF NOT EXISTS idx_taxes_code ON taxes(company_id, code);

-- ------------------------------------------------------------
-- 5.8 tax_groups — مجموعات الضرائب
-- Odoo: account.tax.group
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tax_groups (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    sequence                INTEGER NOT NULL DEFAULT 0,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ------------------------------------------------------------
-- 5.9 tax_accounts — حسابات الضرائب (repartition lines)
-- Odoo: account.tax.repartition.line
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tax_accounts (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    tax_id                  INTEGER NOT NULL,
    account_id              INTEGER,                   -- GL account for this tax
    refund_account_id       INTEGER,                   -- for refunds
    factor_percent          REAL NOT NULL DEFAULT 100,
    repartition_type        TEXT NOT NULL DEFAULT 'tax',  -- base / tax
    document_type           TEXT NOT NULL DEFAULT 'invoice',  -- invoice / refund
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tax_id) REFERENCES taxes(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (refund_account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_tax_accounts_tax ON tax_accounts(tax_id);

-- ------------------------------------------------------------
-- 5.10 journal_entries — القيود اليومية
-- Odoo: account.move
-- SAP:  BKPF
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS journal_entries (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    fiscal_year_id          INTEGER,
    period_id               INTEGER,
    entry_no                TEXT NOT NULL,
    entry_date              TEXT NOT NULL,
    description             TEXT,
    -- Source
    source_type             TEXT NOT NULL DEFAULT 'manual',  -- manual / purchase_invoice / sales_invoice / collection / supplier_payment / opening / inventory / payroll / cash_receipt / cash_payment / cash_transfer
    source_id               INTEGER,
    source_ref              TEXT,
    -- Amounts
    total_debit             REAL NOT NULL DEFAULT 0,
    total_credit            REAL NOT NULL DEFAULT 0,
    currency                TEXT DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / posted / cancelled / reversed
    is_posted               INTEGER NOT NULL DEFAULT 0,
    posted_at               TIMESTAMP,
    posted_by               INTEGER,
    -- Reversal
    reversed_entry_id       INTEGER,
    reversal_reason         TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    deleted_at              TIMESTAMP,
    deleted_by              INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_id) REFERENCES journals(id) ON DELETE SET NULL,
    FOREIGN KEY (fiscal_year_id) REFERENCES fiscal_years(id) ON DELETE SET NULL,
    FOREIGN KEY (period_id) REFERENCES periods(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, entry_no)
);
CREATE INDEX IF NOT EXISTS idx_je_company_date ON journal_entries(company_id, entry_date);
CREATE INDEX IF NOT EXISTS idx_je_source ON journal_entries(source_type, source_id);
CREATE INDEX IF NOT EXISTS idx_je_status ON journal_entries(status);
CREATE INDEX IF NOT EXISTS idx_je_journal ON journal_entries(journal_id);

-- ------------------------------------------------------------
-- 5.11 journal_lines — سطور القيود
-- Odoo: account.move.line
-- SAP:  BSEG
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS journal_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id                INTEGER NOT NULL,
    account_id              INTEGER NOT NULL,
    partner_id              INTEGER,                   -- for AR/AP reconciliation
    debit                   REAL NOT NULL DEFAULT 0,
    credit                  REAL NOT NULL DEFAULT 0,
    balance                 REAL NOT NULL DEFAULT 0,   -- debit - credit
    currency                TEXT DEFAULT 'EGP',
    amount_currency         REAL NOT NULL DEFAULT 0,
    description             TEXT,
    -- Reconciliation
    full_reconcile_id       INTEGER,
    -- Tax
    tax_line_id             INTEGER,
    tax_ids_json            TEXT,                      -- JSON array of tax ids
    -- Analytic
    analytic_account_id     INTEGER,                   -- FK → cost_centers
    -- Meta
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (entry_id) REFERENCES journal_entries(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE RESTRICT,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (tax_line_id) REFERENCES taxes(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_jl_entry ON journal_lines(entry_id);
CREATE INDEX IF NOT EXISTS idx_jl_account ON journal_lines(account_id);
CREATE INDEX IF NOT EXISTS idx_jl_partner ON journal_lines(partner_id);

-- ------------------------------------------------------------
-- 5.12 opening_balances — أرصدة أول المدة
-- Odoo: (custom)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS opening_balances (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    fiscal_year_id          INTEGER NOT NULL,
    balance_date            TEXT NOT NULL,
    balance_type            TEXT NOT NULL DEFAULT 'general',  -- general / inventory / partners / accounts
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / posted / cancelled
    journal_entry_id        INTEGER,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (fiscal_year_id) REFERENCES fiscal_years(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_ob_company ON opening_balances(company_id, fiscal_year_id);
CREATE INDEX IF NOT EXISTS idx_ob_status ON opening_balances(status);

-- ------------------------------------------------------------
-- 5.13 opening_balance_lines — تفاصيل أرصدة أول المدة
-- Odoo: (custom)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS opening_balance_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    opening_balance_id      INTEGER NOT NULL,
    account_id              INTEGER,
    partner_id              INTEGER,
    item_id                 INTEGER,
    warehouse_id            INTEGER,
    bank_id                 INTEGER,
    debit                   REAL NOT NULL DEFAULT 0,
    credit                  REAL NOT NULL DEFAULT 0,
    quantity                REAL NOT NULL DEFAULT 0,
    unit_cost               REAL NOT NULL DEFAULT 0,
    description             TEXT,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (opening_balance_id) REFERENCES opening_balances(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE SET NULL,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_obl_ob ON opening_balance_lines(opening_balance_id);


-- ============================================================
-- END OF PART 2
-- ============================================================
-- Tables created: 25
-- Indexes created: 50+
-- ============================================================