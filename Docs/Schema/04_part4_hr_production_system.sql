-- ============================================================
-- Factory v3 — Schema PART 4: HR + Production + Maintenance + System
-- ============================================================
-- Script: 04_part4_hr_production_system.sql
-- Odoo:   hr, mrp, maintenance, base
-- Date:   2026-10-23
-- Tables: 20
-- Views:  8
-- Triggers: 12
-- ============================================================
-- ⚠️ Dry-run — للمراجعة فقط
-- ============================================================

PRAGMA foreign_keys = ON;


-- ============================================================
-- SECTION 9: HR (7 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 9.1 departments — الإدارات
-- Odoo: hr.department
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS departments (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    branch_id               INTEGER,
    parent_id               INTEGER,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    manager_id              INTEGER,                   -- FK → employees
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL,
    FOREIGN KEY (parent_id) REFERENCES departments(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_dept_company ON departments(company_id);
CREATE INDEX IF NOT EXISTS idx_dept_parent ON departments(parent_id);

-- ------------------------------------------------------------
-- 9.2 sections — الأقسام (sub-department)
-- Odoo: (custom)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sections (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    department_id           INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    manager_id              INTEGER,                   -- FK → employees
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_sections_dept ON sections(department_id);

-- ------------------------------------------------------------
-- 9.3 employees — الموظفين
-- Odoo: hr.employee
-- SAP:  PA0001
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS employees (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    department_id           INTEGER,
    section_id              INTEGER,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    national_id             TEXT,
    birth_date              TEXT,
    gender                  TEXT,                      -- male / female
    marital_status          TEXT,                      -- single / married / divorced / widowed
    -- Contact
    phone                   TEXT,
    phone2                  TEXT,
    email                   TEXT,
    address                 TEXT,
    emergency_contact       TEXT,
    emergency_phone         TEXT,
    -- Job
    job_title               TEXT,
    hire_date               TEXT,
    contract_type           TEXT DEFAULT 'full_time',  -- full_time / part_time / contract
    contract_end_date       TEXT,
    -- Salary
    basic_salary            REAL NOT NULL DEFAULT 0,
    allowances              REAL NOT NULL DEFAULT 0,
    deductions              REAL NOT NULL DEFAULT 0,
    insurance_amount        REAL NOT NULL DEFAULT 0,
    insurance_number        TEXT,
    -- Bank
    bank_account            TEXT,
    bank_id                 INTEGER,
    -- Status
    is_active               INTEGER NOT NULL DEFAULT 1,
    resignation_date        TEXT,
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
    FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL,
    FOREIGN KEY (section_id) REFERENCES sections(id) ON DELETE SET NULL,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_emp_company ON employees(company_id);
CREATE INDEX IF NOT EXISTS idx_emp_code ON employees(company_id, code);
CREATE INDEX IF NOT EXISTS idx_emp_dept ON employees(department_id);
CREATE INDEX IF NOT EXISTS idx_emp_national ON employees(national_id);
CREATE INDEX IF NOT EXISTS idx_emp_active ON employees(is_active, is_deleted);

-- ------------------------------------------------------------
-- 9.4 attendance — الحضور والانصراف
-- Odoo: hr.attendance
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS attendance (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    employee_id             INTEGER NOT NULL,
    attendance_date         TEXT NOT NULL,
    check_in                TEXT,                      -- HH:MM
    check_out               TEXT,                      -- HH:MM
    worked_hours            REAL NOT NULL DEFAULT 0,
    overtime_hours          REAL NOT NULL DEFAULT 0,
    status                  TEXT NOT NULL DEFAULT 'present',  -- present / absent / leave / holiday / weekend
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE,
    UNIQUE(employee_id, attendance_date)
);
CREATE INDEX IF NOT EXISTS idx_att_emp_date ON attendance(employee_id, attendance_date);
CREATE INDEX IF NOT EXISTS idx_att_company_date ON attendance(company_id, attendance_date);

-- ------------------------------------------------------------
-- 9.5 leaves — الإجازات
-- Odoo: hr.leave
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS leaves (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    employee_id             INTEGER NOT NULL,
    leave_type              TEXT NOT NULL DEFAULT 'annual',  -- annual / sick / unpaid / maternity / paternity / emergency
    start_date              TEXT NOT NULL,
    end_date                TEXT NOT NULL,
    days_count              REAL NOT NULL DEFAULT 1,
    reason                  TEXT,
    status                  TEXT NOT NULL DEFAULT 'pending',  -- pending / approved / rejected / cancelled
    approved_by             INTEGER,                   -- FK → users
    approved_at             TIMESTAMP,
    rejection_reason        TEXT,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_leaves_emp ON leaves(employee_id);
CREATE INDEX IF NOT EXISTS idx_leaves_dates ON leaves(company_id, start_date, end_date);
CREATE INDEX IF NOT EXISTS idx_leaves_status ON leaves(status);

-- ------------------------------------------------------------
-- 9.6 payroll — الرواتب
-- Odoo: hr.payslip
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS payroll (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    payroll_no              TEXT NOT NULL,
    employee_id             INTEGER NOT NULL,
    payroll_month           TEXT NOT NULL,             -- MM/YYYY
    payroll_year            INTEGER NOT NULL,
    payroll_month_num       INTEGER NOT NULL,
    -- Amounts
    basic_salary            REAL NOT NULL DEFAULT 0,
    allowances              REAL NOT NULL DEFAULT 0,
    overtime_amount         REAL NOT NULL DEFAULT 0,
    deductions              REAL NOT NULL DEFAULT 0,
    insurance_amount        REAL NOT NULL DEFAULT 0,
    loans_deduction         REAL NOT NULL DEFAULT 0,
    net_salary              REAL NOT NULL DEFAULT 0,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / posted / paid / cancelled
    payment_date            TEXT,
    -- Accounting
    journal_entry_id        INTEGER,
    -- Notes
    notes                   TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE RESTRICT,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, payroll_no),
    UNIQUE(employee_id, payroll_year, payroll_month_num)
);
CREATE INDEX IF NOT EXISTS idx_payroll_emp ON payroll(employee_id);
CREATE INDEX IF NOT EXISTS idx_payroll_period ON payroll(company_id, payroll_year, payroll_month_num);
CREATE INDEX IF NOT EXISTS idx_payroll_status ON payroll(status);

-- ------------------------------------------------------------
-- 9.7 loans — السلف
-- Odoo: hr.loan (OCA)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS loans (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    employee_id             INTEGER NOT NULL,
    loan_no                 TEXT NOT NULL,
    loan_date               TEXT NOT NULL,
    loan_amount             REAL NOT NULL,
    installment_amount      REAL NOT NULL DEFAULT 0,
    installments_count      INTEGER NOT NULL DEFAULT 1,
    paid_amount             REAL NOT NULL DEFAULT 0,
    remaining_amount        REAL NOT NULL DEFAULT 0,
    start_date              TEXT,
    end_date                TEXT,
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / active / paid / cancelled
    approved_by             INTEGER,
    approved_at             TIMESTAMP,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE RESTRICT,
    UNIQUE(company_id, loan_no)
);
CREATE INDEX IF NOT EXISTS idx_loans_emp ON loans(employee_id);
CREATE INDEX IF NOT EXISTS idx_loans_status ON loans(status);


-- ============================================================
-- SECTION 10: PRODUCTION (3 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 10.1 boms — قوائم المكونات (BOM)
-- Odoo: mrp.bom
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS boms (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    product_id              INTEGER NOT NULL,          -- finished product
    code                    TEXT NOT NULL,
    name                    TEXT,
    quantity                REAL NOT NULL DEFAULT 1,   -- quantity produced by this BOM
    uom_id                  INTEGER,
    bom_type                TEXT NOT NULL DEFAULT 'normal',  -- normal / kit / phantom
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_bom_product ON boms(product_id);

-- ------------------------------------------------------------
-- 10.2 bom_lines — سطور قوائم المكونات
-- Odoo: mrp.bom.line
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bom_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    bom_id                  INTEGER NOT NULL,
    component_id            INTEGER NOT NULL,
    quantity                REAL NOT NULL DEFAULT 1,
    uom_id                  INTEGER,
    scrap_percent           REAL NOT NULL DEFAULT 0,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (bom_id) REFERENCES boms(id) ON DELETE CASCADE,
    FOREIGN KEY (component_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_bom_line_bom ON bom_lines(bom_id);
CREATE INDEX IF NOT EXISTS idx_bom_line_component ON bom_lines(component_id);

-- ------------------------------------------------------------
-- 10.3 production_orders — أوامر الإنتاج
-- Odoo: mrp.production
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS production_orders (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    order_no                TEXT NOT NULL,
    order_date              TEXT NOT NULL,
    product_id              INTEGER NOT NULL,
    bom_id                  INTEGER,
    quantity                REAL NOT NULL,
    uom_id                  INTEGER,
    warehouse_id            INTEGER,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / confirmed / in_progress / done / cancelled
    -- Dates
    start_date              TEXT,
    end_date                TEXT,
    -- Cost
    total_cost              REAL NOT NULL DEFAULT 0,
    -- Accounting
    journal_entry_id        INTEGER,
    -- Notes
    notes                   TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES items(id) ON DELETE RESTRICT,
    FOREIGN KEY (bom_id) REFERENCES boms(id) ON DELETE SET NULL,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, order_no)
);
CREATE INDEX IF NOT EXISTS idx_po_product ON production_orders(product_id);
CREATE INDEX IF NOT EXISTS idx_po_status ON production_orders(status);
CREATE INDEX IF NOT EXISTS idx_po_dates ON production_orders(company_id, order_date);


-- ============================================================
-- SECTION 11: MAINTENANCE (2 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 11.1 maintenance_devices — الأجهزة
-- Odoo: maintenance.equipment
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS maintenance_devices (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    device_name             TEXT NOT NULL,
    serial_no               TEXT,
    model                   TEXT,
    brand                   TEXT,
    category                TEXT,
    purchase_date           TEXT,
    warranty_end_date       TEXT,
    location                TEXT,
    partner_id              INTEGER,                   -- customer/owner
    status                  TEXT NOT NULL DEFAULT 'active',  -- active / in_repair / retired
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_md_company ON maintenance_devices(company_id);
CREATE INDEX IF NOT EXISTS idx_md_serial ON maintenance_devices(serial_no);
CREATE INDEX IF NOT EXISTS idx_md_partner ON maintenance_devices(partner_id);

-- ------------------------------------------------------------
-- 11.2 maintenance_requests — طلبات الصيانة
-- Odoo: maintenance.request
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS maintenance_requests (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    request_no              TEXT NOT NULL,
    request_date            TEXT NOT NULL,
    device_id               INTEGER,
    partner_id              INTEGER,                   -- customer
    problem_description     TEXT,
    received_date           TEXT,
    delivered_date          TEXT,
    technician_id           INTEGER,                   -- employee
    status                  TEXT NOT NULL DEFAULT 'received',  -- received / diagnosing / repairing / done / delivered / cancelled
    total_cost              REAL NOT NULL DEFAULT 0,
    paid_amount             REAL NOT NULL DEFAULT 0,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (device_id) REFERENCES maintenance_devices(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (technician_id) REFERENCES employees(id) ON DELETE SET NULL,
    UNIQUE(company_id, request_no)
);
CREATE INDEX IF NOT EXISTS idx_mr_device ON maintenance_requests(device_id);
CREATE INDEX IF NOT EXISTS idx_mr_status ON maintenance_requests(status);
CREATE INDEX IF NOT EXISTS idx_mr_partner ON maintenance_requests(partner_id);


-- ============================================================
-- SECTION 12: SYSTEM / UTILITY (8 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 12.1 sequences — الأرقام التسلسلية
-- Odoo: ir.sequence
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sequences (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,             -- purchase_invoice / sales_invoice / journal_entry / ...
    prefix                  TEXT NOT NULL DEFAULT '',
    suffix                  TEXT NOT NULL DEFAULT '',
    padding                 INTEGER NOT NULL DEFAULT 5,
    next_number             INTEGER NOT NULL DEFAULT 1,
    increment_by            INTEGER NOT NULL DEFAULT 1,
    year_based              INTEGER NOT NULL DEFAULT 1,
    current_year            INTEGER,
    reset_monthly           INTEGER NOT NULL DEFAULT 0,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_seq_code ON sequences(company_id, code);

-- ------------------------------------------------------------
-- 12.2 document_sequences — per-journal sequences
-- Odoo: (custom per-journal)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS document_sequences (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    document_type           TEXT NOT NULL,
    year                    INTEGER NOT NULL,
    month                   INTEGER,
    last_number             INTEGER NOT NULL DEFAULT 0,
    updated_at              TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_id) REFERENCES journals(id) ON DELETE CASCADE,
    UNIQUE(company_id, journal_id, document_type, year, month)
);
CREATE INDEX IF NOT EXISTS idx_doc_seq ON document_sequences(company_id, document_type, year);

-- ------------------------------------------------------------
-- 12.3 attachments — المرفقات
-- Odoo: ir.attachment
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS attachments (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    record_type             TEXT NOT NULL,             -- purchase_invoice / sales_invoice / partner / item / ...
    record_id               INTEGER NOT NULL,
    name                    TEXT NOT NULL,
    file_path               TEXT NOT NULL,
    file_size               INTEGER,
    mime_type               TEXT,
    description             TEXT,
    uploaded_by             INTEGER,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_att_record ON attachments(record_type, record_id);

-- ------------------------------------------------------------
-- 12.4 schema_migrations — سجل الـ migrations
-- Odoo: ir.module.module
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_migrations (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    script_name             TEXT UNIQUE NOT NULL,
    version                 TEXT NOT NULL,
    status                  TEXT NOT NULL DEFAULT 'success',  -- success / failed / rolled_back
    applied_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    rolled_back_at          TIMESTAMP,
    notes                   TEXT
);
CREATE INDEX IF NOT EXISTS idx_sm_script ON schema_migrations(script_name);

-- ------------------------------------------------------------
-- 12.5 incoterms — شروط التسليم
-- Odoo: account.incoterms
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS incoterms (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    code                    TEXT NOT NULL UNIQUE,      -- FOB, CIF, EXW, ...
    name                    TEXT NOT NULL,
    description             TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0
);

-- ------------------------------------------------------------
-- 12.6 cost_centers — مراكز التكلفة
-- Odoo: account.analytic.account
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cost_centers (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    parent_id               INTEGER,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES cost_centers(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_cc_company ON cost_centers(company_id);

-- ------------------------------------------------------------
-- 12.7 countries — الدول
-- Odoo: res.country
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS countries (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    code                    TEXT NOT NULL UNIQUE,      -- ISO 3166-1 alpha-2: EG, SA, AE, ...
    name                    TEXT NOT NULL,
    name_ar                 TEXT,
    phone_code              TEXT,
    currency_code           TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ------------------------------------------------------------
-- 12.8 cities — المدن
-- Odoo: res.city
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cities (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    country_id              INTEGER NOT NULL,
    name                    TEXT NOT NULL,
    name_ar                 TEXT,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (country_id) REFERENCES countries(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_cities_country ON cities(country_id);


-- ============================================================
-- SECTION 13: VIEWS (8 views)
-- ============================================================

-- ------------------------------------------------------------
-- 13.1 v_partner_balances — أرصدة الشركاء
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_partner_balances AS
SELECT
    p.id AS partner_id,
    p.company_id,
    p.code,
    p.name,
    p.type,
    p.account_id,
    p.balance,
    COALESCE(SUM(CASE WHEN je.status = 'posted' THEN jl.debit ELSE 0 END), 0) AS total_debit,
    COALESCE(SUM(CASE WHEN je.status = 'posted' THEN jl.credit ELSE 0 END), 0) AS total_credit,
    COALESCE(SUM(CASE WHEN je.status = 'posted' THEN jl.debit - jl.credit ELSE 0 END), 0) AS gl_balance
FROM partners p
LEFT JOIN journal_lines jl ON jl.partner_id = p.id
LEFT JOIN journal_entries je ON jl.entry_id = je.id
GROUP BY p.id;

-- ------------------------------------------------------------
-- 13.2 v_purchase_invoice_summary — ملخص فواتير الشراء
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_purchase_invoice_summary AS
SELECT
    pi.id,
    pi.company_id,
    pi.invoice_no,
    pi.invoice_date,
    pi.partner_id,
    p.name AS supplier_name,
    pi.status,
    pi.payment_state,
    pi.untaxed_amount,
    pi.tax_amount,
    pi.total_amount,
    pi.paid_amount,
    pi.residual_amount,
    pi.currency,
    pi.extra_expenses,
    pi.expense_bearer
FROM purchase_invoices pi
LEFT JOIN partners p ON pi.partner_id = p.id
WHERE pi.is_deleted = 0;

-- ------------------------------------------------------------
-- 13.3 v_sales_invoice_summary — ملخص فواتير البيع
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_sales_invoice_summary AS
SELECT
    si.id,
    si.company_id,
    si.invoice_no,
    si.invoice_date,
    si.partner_id,
    p.name AS customer_name,
    si.status,
    si.payment_state,
    si.total_before_tax,
    si.total_tax,
    si.total_amount,
    si.paid_amount,
    si.remaining_amount,
    si.currency
FROM sales_invoices si
LEFT JOIN partners p ON si.partner_id = p.id
WHERE si.is_deleted = 0;

-- ------------------------------------------------------------
-- 13.4 v_trial_balance — ميزان المراجعة
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_trial_balance AS
SELECT
    coa.id AS account_id,
    coa.company_id,
    coa.code,
    coa.name,
    coa.account_type,
    coa.parent_id,
    COALESCE(SUM(jl.debit), 0) AS total_debit,
    COALESCE(SUM(jl.credit), 0) AS total_credit,
    COALESCE(SUM(jl.debit - jl.credit), 0) AS balance
FROM chart_of_accounts coa
LEFT JOIN journal_lines jl ON jl.account_id = coa.id
LEFT JOIN journal_entries je ON jl.entry_id = je.id AND je.status = 'posted'
WHERE coa.is_active = 1
GROUP BY coa.id;

-- ------------------------------------------------------------
-- 13.5 v_stock_on_hand — المخزون الحالي
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_stock_on_hand AS
SELECT
    i.id AS item_id,
    i.company_id,
    i.code,
    i.name,
    i.uom_id,
    i.stock AS current_stock,
    i.cost AS current_cost,
    i.min_stock,
    i.max_stock,
    (i.stock * i.cost) AS stock_value,
    i.has_serial
FROM items i
WHERE i.is_deleted = 0 AND i.is_active = 1;

-- ------------------------------------------------------------
-- 13.6 v_supplier_payment_summary — ملخص مدفوعات الموردين
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_supplier_payment_summary AS
SELECT
    sp.id,
    sp.company_id,
    sp.payment_no,
    sp.payment_date,
    sp.partner_id,
    p.name AS supplier_name,
    sp.invoice_id,
    pi.invoice_no AS invoice_no,
    sp.amount,
    sp.currency,
    sp.payment_method,
    sp.status
FROM supplier_payments sp
LEFT JOIN partners p ON sp.partner_id = p.id
LEFT JOIN purchase_invoices pi ON sp.invoice_id = pi.id
WHERE sp.is_deleted = 0;

-- ------------------------------------------------------------
-- 13.7 v_collection_summary — ملخص التحصيلات
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_collection_summary AS
SELECT
    c.id,
    c.company_id,
    c.collection_no,
    c.collection_date,
    c.partner_id,
    p.name AS customer_name,
    c.invoice_id,
    si.invoice_no AS invoice_no,
    c.amount,
    c.currency,
    c.payment_type,
    c.status
FROM collections c
LEFT JOIN partners p ON c.partner_id = p.id
LEFT JOIN sales_invoices si ON c.invoice_id = si.id
WHERE c.is_deleted = 0;

-- ------------------------------------------------------------
-- 13.8 v_dashboard_stats — إحصائيات لوحة التحكم
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_dashboard_stats AS
SELECT
    c.id AS company_id,
    c.name AS company_name,
    (SELECT COALESCE(SUM(total_amount), 0) FROM sales_invoices WHERE company_id = c.id AND status = 'posted' AND is_deleted = 0) AS total_sales,
    (SELECT COALESCE(SUM(total_amount), 0) FROM purchase_invoices WHERE company_id = c.id AND status = 'posted' AND is_deleted = 0) AS total_purchases,
    (SELECT COALESCE(SUM(current_balance), 0) FROM banks WHERE company_id = c.id AND is_active = 1 AND is_deleted = 0) AS total_cash,
    (SELECT COUNT(*) FROM partners WHERE company_id = c.id AND type IN ('customer', 'both') AND is_deleted = 0 AND is_active = 1) AS total_customers,
    (SELECT COUNT(*) FROM partners WHERE company_id = c.id AND type IN ('supplier', 'both') AND is_deleted = 0 AND is_active = 1) AS total_suppliers,
    (SELECT COUNT(*) FROM items WHERE company_id = c.id AND is_deleted = 0 AND is_active = 1) AS total_items
FROM companies c
WHERE c.is_active = 1 AND c.is_deleted = 0;


-- ============================================================
-- SECTION 14: TRIGGERS (12 triggers — updated_at auto-update)
-- ============================================================

-- تحديث updated_at تلقائياً عند أي UPDATE
CREATE TRIGGER IF NOT EXISTS trg_companies_update_ts
AFTER UPDATE ON companies
BEGIN
    UPDATE companies SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_partners_update_ts
AFTER UPDATE ON partners
BEGIN
    UPDATE partners SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_items_update_ts
AFTER UPDATE ON items
BEGIN
    UPDATE items SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_purchase_invoices_update_ts
AFTER UPDATE ON purchase_invoices
BEGIN
    UPDATE purchase_invoices SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_sales_invoices_update_ts
AFTER UPDATE ON sales_invoices
BEGIN
    UPDATE sales_invoices SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_purchase_returns_update_ts
AFTER UPDATE ON purchase_returns
BEGIN
    UPDATE purchase_returns SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_sales_returns_update_ts
AFTER UPDATE ON sales_returns
BEGIN
    UPDATE sales_returns SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_supplier_payments_update_ts
AFTER UPDATE ON supplier_payments
BEGIN
    UPDATE supplier_payments SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_collections_update_ts
AFTER UPDATE ON collections
BEGIN
    UPDATE collections SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_journal_entries_update_ts
AFTER UPDATE ON journal_entries
BEGIN
    UPDATE journal_entries SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_employees_update_ts
AFTER UPDATE ON employees
BEGIN
    UPDATE employees SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_warehouses_update_ts
AFTER UPDATE ON warehouses
BEGIN
    UPDATE warehouses SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;


-- ============================================================
-- END OF PART 4
-- ============================================================
-- Tables: 20
-- Views: 8
-- Triggers: 12
-- Total in Part 4: 20 tables
-- ============================================================