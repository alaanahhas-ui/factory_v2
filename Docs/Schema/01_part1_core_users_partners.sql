-- ============================================================
-- Factory v3 — Schema PART 1: Core + Users + Partners
-- ============================================================
-- Script: 01_part1_core_users_partners.sql
-- Odoo:   base, res.company, res.users, contacts
-- Date:   2026-10-23
-- Tables: 15
-- ============================================================
-- ⚠️ Dry-run — للمراجعة فقط
-- ⚠️ التنفيذ عبر script/01_build_full_schema.py --execute
-- ============================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;


-- ============================================================
-- SECTION 1: CORE / COMPANY (7 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 1.1 companies — الشركات
-- Odoo: res.company
-- SAP:  T001
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS companies (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    code                    TEXT NOT NULL UNIQUE,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    legal_name              TEXT,
    tax_id                  TEXT,
    tax_number              TEXT,
    commercial_register     TEXT,
    tax_card                TEXT,
    address                 TEXT,
    street                  TEXT,
    city                    TEXT,
    state                   TEXT,
    country_code            TEXT DEFAULT 'EG',
    zip                     TEXT,
    phone                   TEXT,
    phone2                  TEXT,
    fax                     TEXT,
    email                   TEXT,
    website                 TEXT,
    logo_path               TEXT,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    fiscal_year_start       TEXT NOT NULL DEFAULT '01-01',
    fiscal_year_end         TEXT NOT NULL DEFAULT '12-31',
    parent_company_id       INTEGER,
    default_header_id       INTEGER,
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
    FOREIGN KEY (parent_company_id) REFERENCES companies(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_companies_code ON companies(code);
CREATE INDEX IF NOT EXISTS idx_companies_active ON companies(is_active, is_deleted);

-- ------------------------------------------------------------
-- 1.2 branches — الفروع
-- Odoo: res.branch (OCA)
-- SAP:  T001W (Plant)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS branches (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    address                 TEXT,
    phone                   TEXT,
    email                   TEXT,
    manager_id              INTEGER,
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    deleted_at              TIMESTAMP,
    deleted_by              INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_branches_company ON branches(company_id);

-- ------------------------------------------------------------
-- 1.3 currencies — العملات
-- Odoo: res.currency
-- SAP:  TCURC
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS currencies (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    code                    TEXT NOT NULL UNIQUE,     -- ISO 4217: EGP, USD, EUR
    name                    TEXT NOT NULL,
    symbol                  TEXT,
    decimal_places          INTEGER NOT NULL DEFAULT 2,
    rounding                REAL NOT NULL DEFAULT 0.01,
    position                TEXT NOT NULL DEFAULT 'after',  -- before / after
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_currencies_code ON currencies(code);

-- ------------------------------------------------------------
-- 1.4 currencies_rate — أسعار الصرف
-- Odoo: res.currency.rate
-- SAP:  TCURR
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS currencies_rate (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    currency_id             INTEGER NOT NULL,
    company_id              INTEGER NOT NULL,
    rate_date               TEXT NOT NULL,
    rate                    REAL NOT NULL,            -- 1 company_currency = rate foreign_currency
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    FOREIGN KEY (currency_id) REFERENCES currencies(id) ON DELETE CASCADE,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(currency_id, company_id, rate_date)
);
CREATE INDEX IF NOT EXISTS idx_currencies_rate_date ON currencies_rate(currency_id, rate_date);

-- ------------------------------------------------------------
-- 1.5 settings — الإعدادات
-- Odoo: ir.config_parameter
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS settings (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER,
    setting_key             TEXT NOT NULL,
    setting_value           TEXT,
    setting_type            TEXT NOT NULL DEFAULT 'text',  -- text / int / float / bool / json
    description             TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, setting_key)
);
CREATE INDEX IF NOT EXISTS idx_settings_key ON settings(setting_key);

-- ------------------------------------------------------------
-- 1.6 company_letterheads — الترويسات
-- Odoo: (custom)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS company_letterheads (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    name                    TEXT NOT NULL,
    header_image            TEXT,
    footer_image            TEXT,
    footer_text             TEXT,
    is_default              INTEGER NOT NULL DEFAULT 0,
    is_active               INTEGER NOT NULL DEFAULT 1,
    -- Design options
    header_logo_size        TEXT DEFAULT 'medium',     -- small / medium / large
    header_alignment        TEXT DEFAULT 'center',     -- left / center / right
    footer_text_size        INTEGER DEFAULT 9,
    footer_text_alignment   TEXT DEFAULT 'center',
    signature_size          INTEGER DEFAULT 9,
    signature_alignment     TEXT DEFAULT 'center',
    signature_spacing       TEXT DEFAULT 'normal',     -- small / normal / large
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_letterheads_company ON company_letterheads(company_id);

-- ------------------------------------------------------------
-- 1.7 letterhead_modules — ربط الترويسات بالموديولات
-- Odoo: (custom)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS letterhead_modules (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    letterhead_id           INTEGER NOT NULL,
    module_key              TEXT NOT NULL,   -- purchase_invoice / sales_invoice / receipt_note / ...
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (letterhead_id) REFERENCES company_letterheads(id) ON DELETE CASCADE,
    UNIQUE(letterhead_id, module_key)
);
CREATE INDEX IF NOT EXISTS idx_lh_modules_key ON letterhead_modules(module_key);


-- ============================================================
-- SECTION 2: USERS & SECURITY (4 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 2.1 users — المستخدمين
-- Odoo: res.users
-- SAP:  USR02
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER,
    username                TEXT NOT NULL UNIQUE,
    password_hash           TEXT NOT NULL,
    full_name               TEXT NOT NULL,
    email                   TEXT,
    phone                   TEXT,
    role_id                 INTEGER,                  -- primary role
    is_active               INTEGER NOT NULL DEFAULT 1,
    last_login              TIMESTAMP,
    last_ip                 TEXT,
    failed_login_count      INTEGER NOT NULL DEFAULT 0,
    locked_until            TIMESTAMP,
    notes                   TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    deleted_at              TIMESTAMP,
    deleted_by              INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE SET NULL,
    FOREIGN KEY (role_id) REFERENCES user_roles(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active, is_deleted);

-- ------------------------------------------------------------
-- 2.2 user_roles — الأدوار
-- Odoo: res.groups
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_roles (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    code                    TEXT NOT NULL UNIQUE,      -- admin / manager / accountant / sales / user
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    description             TEXT,
    permissions_json        TEXT,                       -- JSON: {"purchase": {"create": true, "post": false}}
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_roles_code ON user_roles(code);

-- ------------------------------------------------------------
-- 2.3 user_role_assignments — ربط المستخدمين بالأدوار (M2M)
-- Odoo: res.groups.users
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_role_assignments (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                 INTEGER NOT NULL,
    role_id                 INTEGER NOT NULL,
    assigned_at             TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    assigned_by             INTEGER,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (role_id) REFERENCES user_roles(id) ON DELETE CASCADE,
    UNIQUE(user_id, role_id)
);
CREATE INDEX IF NOT EXISTS idx_ura_user ON user_role_assignments(user_id);
CREATE INDEX IF NOT EXISTS idx_ura_role ON user_role_assignments(role_id);

-- ------------------------------------------------------------
-- 2.4 audit_log — سجل التدقيق
-- Odoo: mail.tracking.value
-- SAP:  CDHDR / CDPOS
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER,
    user_id                 INTEGER,
    action                  TEXT NOT NULL,             -- create / update / delete / post / cancel / reverse / login / logout / print / export
    table_name              TEXT,
    record_id               INTEGER,
    old_values_json         TEXT,
    new_values_json         TEXT,
    ip_address              TEXT,
    user_agent              TEXT,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE SET NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_table ON audit_log(table_name, record_id);
CREATE INDEX IF NOT EXISTS idx_audit_date ON audit_log(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action);


-- ============================================================
-- SECTION 3: PARTNERS (4 tables) — customers + suppliers + sales_reps
-- ============================================================

-- ------------------------------------------------------------
-- 3.1 partners — العملاء + الموردين + المندوبين (موحد)
-- Odoo: res.partner
-- SAP:  KNA1 (customer) + LFA1 (vendor)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS partners (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    type                    TEXT NOT NULL DEFAULT 'customer',  -- customer / supplier / both / employee / sales_rep
    -- Basic info
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    -- Contact
    phone                   TEXT,
    phone2                  TEXT,
    fax                     TEXT,
    email                   TEXT,
    website                 TEXT,
    contact_person          TEXT,
    -- Address
    address                 TEXT,
    street                  TEXT,
    city                    TEXT,
    state                   TEXT,
    country_code            TEXT DEFAULT 'EG',
    zip                     TEXT,
    -- Legal
    tax_number              TEXT,
    commercial_register     TEXT,
    national_id             TEXT,                      -- for employees/sales_reps
    -- Business
    account_id              INTEGER,                  -- FK → chart_of_accounts (AR or AP)
    payment_term_id         INTEGER,                  -- FK → payment_terms
    currency                TEXT DEFAULT 'EGP',
    -- Credit (customers)
    credit_limit            REAL NOT NULL DEFAULT 0,
    credit_days             INTEGER NOT NULL DEFAULT 0,
    -- Balance
    balance                 REAL NOT NULL DEFAULT 0,
    -- Sales Rep specific
    commission_type         TEXT DEFAULT 'none',      -- none / percentage / per_item
    commission_rate         REAL NOT NULL DEFAULT 0,
    -- Employee specific
    department_id           INTEGER,
    job_title               TEXT,
    hire_date               TEXT,
    basic_salary            REAL NOT NULL DEFAULT 0,
    allowances              REAL NOT NULL DEFAULT 0,
    deductions              REAL NOT NULL DEFAULT 0,
    insurance_amount        REAL NOT NULL DEFAULT 0,
    insurance_number        TEXT,
    -- Meta
    start_date              TEXT,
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
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_partners_company ON partners(company_id);
CREATE INDEX IF NOT EXISTS idx_partners_type ON partners(type);
CREATE INDEX IF NOT EXISTS idx_partners_code ON partners(company_id, code);
CREATE INDEX IF NOT EXISTS idx_partners_name ON partners(name);
CREATE INDEX IF NOT EXISTS idx_partners_phone ON partners(phone);
CREATE INDEX IF NOT EXISTS idx_partners_tax ON partners(tax_number);

-- ------------------------------------------------------------
-- 3.2 partner_categories — تصنيفات الشركاء
-- Odoo: res.partner.category
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS partner_categories (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    parent_id               INTEGER,
    is_active               INTEGER NOT NULL DEFAULT 1,
    sort_order              INTEGER NOT NULL DEFAULT 0,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES partner_categories(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);

-- ------------------------------------------------------------
-- 3.3 partner_category_assignments — ربط الشركاء بالتصنيفات (M2M)
-- Odoo: res.partner.category (M2M)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS partner_category_assignments (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    partner_id              INTEGER NOT NULL,
    category_id             INTEGER NOT NULL,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES partner_categories(id) ON DELETE CASCADE,
    UNIQUE(partner_id, category_id)
);
CREATE INDEX IF NOT EXISTS idx_pca_partner ON partner_category_assignments(partner_id);
CREATE INDEX IF NOT EXISTS idx_pca_category ON partner_category_assignments(category_id);

-- ------------------------------------------------------------
-- 3.4 partner_bank_accounts — الحسابات البنكية للشركاء
-- Odoo: res.partner.bank
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS partner_bank_accounts (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    partner_id              INTEGER NOT NULL,
    bank_name               TEXT,
    account_number          TEXT,
    iban                    TEXT,
    swift                   TEXT,
    branch_name             TEXT,
    currency                TEXT DEFAULT 'EGP',
    is_default              INTEGER NOT NULL DEFAULT 0,
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_pba_partner ON partner_bank_accounts(partner_id);


-- ============================================================
-- END OF PART 1
-- ============================================================
-- Tables created: 15
-- Indexes created: 25+
-- Foreign keys: 20+
-- ============================================================