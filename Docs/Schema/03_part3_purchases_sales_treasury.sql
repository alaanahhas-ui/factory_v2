-- ============================================================
-- Factory v3 — Schema PART 3: Purchases + Sales + Treasury
-- ============================================================
-- Script: 03_part3_purchases_sales_treasury.sql
-- Odoo:   purchase, sale, account.payment
-- Date:   2026-10-23
-- Tables: 20
-- ============================================================
-- ⚠️ Dry-run — للمراجعة فقط
-- ============================================================

PRAGMA foreign_keys = ON;


-- ============================================================
-- SECTION 6: PURCHASES (6 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 6.1 payment_terms — شروط الدفع
-- Odoo: account.payment.term
-- SAP:  T052
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS payment_terms (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    days                    INTEGER NOT NULL DEFAULT 0,
    days_after_end_of_month INTEGER NOT NULL DEFAULT 0,
    discount_percent        REAL NOT NULL DEFAULT 0,
    discount_days           INTEGER NOT NULL DEFAULT 0,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ------------------------------------------------------------
-- 6.2 purchase_invoices — فواتير الشراء
-- Odoo: account.move (type='in_invoice')
-- SAP:  RBKP / EKBE
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_invoices (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    -- Numbers
    invoice_no              TEXT NOT NULL,             -- internal number
    supplier_ref            TEXT,                      -- vendor invoice number
    receipt_no              TEXT,                      -- goods receipt number
    add_permit_no           TEXT,
    sequence_no             TEXT,
    -- Dates
    invoice_date            TEXT NOT NULL,
    due_date                TEXT,
    delivery_date           TEXT,
    confirmed_at            TIMESTAMP,
    approved_at             TIMESTAMP,
    posted_at               TIMESTAMP,
    cancelled_at            TIMESTAMP,
    -- Partner
    partner_id              INTEGER NOT NULL,          -- supplier
    -- Currency
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    -- Terms
    payment_term_id         INTEGER,
    incoterm_id             INTEGER,
    payment_type            TEXT DEFAULT 'credit',     -- cash / credit
    payment_method          TEXT,                      -- cash / bank_transfer / check / visa / wallet
    -- Warehouse
    warehouse_id            INTEGER,
    -- Amounts
    untaxed_amount          REAL NOT NULL DEFAULT 0,   -- before tax
    total_discount          REAL NOT NULL DEFAULT 0,
    tax_amount              REAL NOT NULL DEFAULT 0,
    total_amount            REAL NOT NULL DEFAULT 0,   -- including tax
    paid_amount             REAL NOT NULL DEFAULT 0,
    residual_amount         REAL NOT NULL DEFAULT 0,
    -- Extra expenses (NOT part of invoice total per business rule)
    extra_expenses          REAL NOT NULL DEFAULT 0,
    expense_bearer          TEXT DEFAULT 'company',    -- company / supplier
    expenses_payment_type   TEXT DEFAULT 'cash',       -- cash / credit
    -- Tax flags
    apply_tax               INTEGER NOT NULL DEFAULT 1,
    is_vat_inclusive        INTEGER NOT NULL DEFAULT 0,
    price_includes_vat      INTEGER NOT NULL DEFAULT 0,
    price_includes_withholding INTEGER NOT NULL DEFAULT 0,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / confirmed / approved / posted / cancelled / reversed
    payment_state           TEXT NOT NULL DEFAULT 'not_paid',  -- not_paid / partial / paid / in_payment
    -- Accounting
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    cancel_reason           TEXT,
    -- Transport
    transport_type          TEXT,
    transport_supplier_id   INTEGER,
    -- Notes
    notes                   TEXT,
    internal_note           TEXT,
    origin                  TEXT,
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
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE RESTRICT,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (payment_term_id) REFERENCES payment_terms(id) ON DELETE SET NULL,
    FOREIGN KEY (incoterm_id) REFERENCES incoterms(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, invoice_no)
);
CREATE INDEX IF NOT EXISTS idx_pi_company_date ON purchase_invoices(company_id, invoice_date);
CREATE INDEX IF NOT EXISTS idx_pi_partner ON purchase_invoices(partner_id);
CREATE INDEX IF NOT EXISTS idx_pi_status ON purchase_invoices(status);
CREATE INDEX IF NOT EXISTS idx_pi_payment_state ON purchase_invoices(payment_state);
CREATE INDEX IF NOT EXISTS idx_pi_supplier_ref ON purchase_invoices(supplier_ref);
CREATE INDEX IF NOT EXISTS idx_pi_warehouse ON purchase_invoices(warehouse_id);

-- ------------------------------------------------------------
-- 6.3 purchase_invoice_lines — سطور فواتير الشراء
-- Odoo: account.move.line
-- SAP:  RSEG
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_invoice_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id              INTEGER NOT NULL,
    line_no                 INTEGER NOT NULL DEFAULT 1,
    item_id                 INTEGER NOT NULL,
    description             TEXT,
    -- Quantities
    quantity                REAL NOT NULL DEFAULT 0,
    uom_id                  INTEGER,
    -- Pricing
    unit_price              REAL NOT NULL DEFAULT 0,
    discount_percent        REAL NOT NULL DEFAULT 0,
    discount_value          REAL NOT NULL DEFAULT 0,
    price_unit_after_discount REAL NOT NULL DEFAULT 0,
    -- Taxes
    tax_id                  INTEGER,
    tax_ids_json            TEXT,                      -- JSON array for multiple taxes
    tax_amount              REAL NOT NULL DEFAULT 0,
    vat_amount              REAL NOT NULL DEFAULT 0,
    table_tax_amount        REAL NOT NULL DEFAULT 0,
    withholding_amount      REAL NOT NULL DEFAULT 0,
    -- Totals
    total_before_tax        REAL NOT NULL DEFAULT 0,
    total_amount            REAL NOT NULL DEFAULT 0,   -- after tax
    -- Warehouse
    warehouse_id            INTEGER,
    -- Accounting override
    account_id              INTEGER,                   -- override default
    -- Meta
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (invoice_id) REFERENCES purchase_invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE RESTRICT,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (tax_id) REFERENCES taxes(id) ON DELETE SET NULL,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_pil_invoice ON purchase_invoice_lines(invoice_id);
CREATE INDEX IF NOT EXISTS idx_pil_item ON purchase_invoice_lines(item_id);

-- ------------------------------------------------------------
-- 6.4 purchase_returns — مرتجعات الشراء
-- Odoo: account.move (type='in_refund')
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_returns (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    return_no               TEXT NOT NULL,
    return_date             TEXT NOT NULL,
    invoice_id              INTEGER,                   -- original invoice
    partner_id              INTEGER NOT NULL,          -- supplier
    warehouse_id            INTEGER,
    return_reason           TEXT,
    -- Currency
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    -- Amounts
    untaxed_amount          REAL NOT NULL DEFAULT 0,
    discount_amount         REAL NOT NULL DEFAULT 0,
    tax_amount              REAL NOT NULL DEFAULT 0,
    net_amount              REAL NOT NULL DEFAULT 0,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',
    payment_state           TEXT NOT NULL DEFAULT 'not_paid',
    -- Accounting
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    -- Notes
    notes                   TEXT,
    internal_note           TEXT,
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
    FOREIGN KEY (invoice_id) REFERENCES purchase_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE RESTRICT,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, return_no)
);
CREATE INDEX IF NOT EXISTS idx_pr_company_date ON purchase_returns(company_id, return_date);
CREATE INDEX IF NOT EXISTS idx_pr_partner ON purchase_returns(partner_id);
CREATE INDEX IF NOT EXISTS idx_pr_invoice ON purchase_returns(invoice_id);
CREATE INDEX IF NOT EXISTS idx_pr_status ON purchase_returns(status);

-- ------------------------------------------------------------
-- 6.5 purchase_return_lines — سطور مرتجعات الشراء
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_return_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    return_id               INTEGER NOT NULL,
    line_no                 INTEGER NOT NULL DEFAULT 1,
    item_id                 INTEGER NOT NULL,
    description             TEXT,
    quantity                REAL NOT NULL DEFAULT 0,
    uom_id                  INTEGER,
    unit_price              REAL NOT NULL DEFAULT 0,
    discount_percent        REAL NOT NULL DEFAULT 0,
    discount_value          REAL NOT NULL DEFAULT 0,
    tax_id                  INTEGER,
    tax_ids_json            TEXT,
    tax_amount              REAL NOT NULL DEFAULT 0,
    total_before_tax        REAL NOT NULL DEFAULT 0,
    total_amount            REAL NOT NULL DEFAULT 0,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (return_id) REFERENCES purchase_returns(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE RESTRICT,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (tax_id) REFERENCES taxes(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_prl_return ON purchase_return_lines(return_id);

-- ------------------------------------------------------------
-- 6.6 supplier_payments — مدفوعات الموردين
-- Odoo: account.payment
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS supplier_payments (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    payment_no              TEXT NOT NULL,
    payment_date            TEXT NOT NULL,
    partner_id              INTEGER NOT NULL,          -- supplier
    invoice_id              INTEGER,                   -- optional link to invoice
    -- Amount
    amount                  REAL NOT NULL,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    -- Method
    payment_method          TEXT NOT NULL DEFAULT 'cash',  -- cash / bank_transfer / check / visa / wallet
    bank_id                 INTEGER,                   -- treasury
    partner_bank_account_id INTEGER,                   -- destination bank
    -- References
    reference_no            TEXT,
    check_id                INTEGER,
    transfer_ref            TEXT,
    transfer_bank           TEXT,
    transfer_date           TEXT,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / posted / cancelled / reversed
    -- Accounting
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    -- Notes
    notes                   TEXT,
    internal_note           TEXT,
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
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE RESTRICT,
    FOREIGN KEY (invoice_id) REFERENCES purchase_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_bank_account_id) REFERENCES partner_bank_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, payment_no)
);
CREATE INDEX IF NOT EXISTS idx_sp_company_date ON supplier_payments(company_id, payment_date);
CREATE INDEX IF NOT EXISTS idx_sp_partner ON supplier_payments(partner_id);
CREATE INDEX IF NOT EXISTS idx_sp_invoice ON supplier_payments(invoice_id);
CREATE INDEX IF NOT EXISTS idx_sp_status ON supplier_payments(status);


-- ============================================================
-- SECTION 7: SALES (8 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 7.1 receipt_notes — أذون التسليم
-- Odoo: stock.picking (outgoing)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS receipt_notes (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    note_no                 TEXT NOT NULL,
    note_date               TEXT NOT NULL,
    partner_id              INTEGER NOT NULL,          -- customer
    warehouse_id            INTEGER,
    delivery_address        TEXT,
    driver_name             TEXT,
    driver_phone            TEXT,
    vehicle_no              TEXT,
    receiver_name           TEXT,
    delivery_date           TEXT,
    sales_rep_id            INTEGER,                   -- partners (sales_rep)
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / posted / invoiced / cancelled
    -- Accounting
    journal_entry_id        INTEGER,
    -- Notes
    notes                   TEXT,
    internal_note           TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    deleted_at              TIMESTAMP,
    deleted_by              INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE RESTRICT,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (sales_rep_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, note_no)
);
CREATE INDEX IF NOT EXISTS idx_rn_company_date ON receipt_notes(company_id, note_date);
CREATE INDEX IF NOT EXISTS idx_rn_partner ON receipt_notes(partner_id);
CREATE INDEX IF NOT EXISTS idx_rn_status ON receipt_notes(status);

-- ------------------------------------------------------------
-- 7.2 receipt_note_lines — سطور أذون التسليم
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS receipt_note_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id                 INTEGER NOT NULL,
    line_no                 INTEGER NOT NULL DEFAULT 1,
    item_id                 INTEGER NOT NULL,
    description             TEXT,
    quantity                REAL NOT NULL DEFAULT 0,
    uom_id                  INTEGER,
    unit_price              REAL NOT NULL DEFAULT 0,
    total_amount            REAL NOT NULL DEFAULT 0,
    serial_nos              TEXT,                      -- newline-separated serials
    warehouse_id            INTEGER,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (note_id) REFERENCES receipt_notes(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE RESTRICT,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_rnl_note ON receipt_note_lines(note_id);

-- ------------------------------------------------------------
-- 7.3 sales_invoices — فواتير البيع
-- Odoo: account.move (type='out_invoice')
-- SAP:  VBRK / VBRP
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sales_invoices (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    -- Numbers
    invoice_no              TEXT NOT NULL,
    receipt_id              INTEGER,                   -- link to receipt note
    sequence_no             TEXT,
    -- Dates
    invoice_date            TEXT NOT NULL,
    due_date                TEXT,
    confirmed_at            TIMESTAMP,
    approved_at             TIMESTAMP,
    posted_at               TIMESTAMP,
    cancelled_at            TIMESTAMP,
    -- Partner
    partner_id              INTEGER NOT NULL,          -- customer
    -- Currency
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    -- Terms
    payment_term_id         INTEGER,
    payment_type            TEXT DEFAULT 'cash',       -- cash / credit
    payment_method          TEXT,
    -- Warehouse
    warehouse_id            INTEGER,
    -- Sales rep
    sales_rep_id            INTEGER,
    -- Amounts
    total_before_discount   REAL NOT NULL DEFAULT 0,
    discount_type           TEXT DEFAULT 'value',      -- value / percent
    discount_value          REAL NOT NULL DEFAULT 0,
    discount_total          REAL NOT NULL DEFAULT 0,
    total_before_tax        REAL NOT NULL DEFAULT 0,
    vat_amount              REAL NOT NULL DEFAULT 0,
    table_tax_amount        REAL NOT NULL DEFAULT 0,
    withholding_amount      REAL NOT NULL DEFAULT 0,
    total_tax               REAL NOT NULL DEFAULT 0,
    total_after_tax         REAL NOT NULL DEFAULT 0,
    paid_amount             REAL NOT NULL DEFAULT 0,
    remaining_amount        REAL NOT NULL DEFAULT 0,
    -- Cost
    total_cost              REAL NOT NULL DEFAULT 0,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',
    payment_state           TEXT NOT NULL DEFAULT 'not_paid',
    -- Accounting
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    cancel_reason           TEXT,
    -- Notes
    notes                   TEXT,
    internal_note           TEXT,
    origin                  TEXT,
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
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE RESTRICT,
    FOREIGN KEY (receipt_id) REFERENCES receipt_notes(id) ON DELETE SET NULL,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (sales_rep_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (payment_term_id) REFERENCES payment_terms(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, invoice_no)
);
CREATE INDEX IF NOT EXISTS idx_si_company_date ON sales_invoices(company_id, invoice_date);
CREATE INDEX IF NOT EXISTS idx_si_partner ON sales_invoices(partner_id);
CREATE INDEX IF NOT EXISTS idx_si_status ON sales_invoices(status);
CREATE INDEX IF NOT EXISTS idx_si_payment_state ON sales_invoices(payment_state);
CREATE INDEX IF NOT EXISTS idx_si_receipt ON sales_invoices(receipt_id);
CREATE INDEX IF NOT EXISTS idx_si_sales_rep ON sales_invoices(sales_rep_id);

-- ------------------------------------------------------------
-- 7.4 sales_invoice_lines — سطور فواتير البيع
-- Odoo: account.move.line
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sales_invoice_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id              INTEGER NOT NULL,
    line_no                 INTEGER NOT NULL DEFAULT 1,
    item_id                 INTEGER NOT NULL,
    description             TEXT,
    -- Quantities
    quantity                REAL NOT NULL DEFAULT 0,
    uom_id                  INTEGER,
    -- Pricing
    unit_price              REAL NOT NULL DEFAULT 0,
    cost_price              REAL NOT NULL DEFAULT 0,
    discount_type           TEXT DEFAULT 'value',
    discount_percent        REAL NOT NULL DEFAULT 0,
    discount_value          REAL NOT NULL DEFAULT 0,
    -- Taxes
    tax_id                  INTEGER,
    tax_ids_json            TEXT,
    tax_amount              REAL NOT NULL DEFAULT 0,
    vat_amount              REAL NOT NULL DEFAULT 0,
    table_tax_amount        REAL NOT NULL DEFAULT 0,
    withholding_amount      REAL NOT NULL DEFAULT 0,
    -- Totals
    line_total              REAL NOT NULL DEFAULT 0,   -- after discount before tax
    total_amount            REAL NOT NULL DEFAULT 0,   -- after tax
    -- Inventory
    warehouse_id            INTEGER,
    serial_nos              TEXT,
    batch_no                TEXT,
    -- Accounting override
    account_id              INTEGER,
    -- Meta
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE RESTRICT,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (tax_id) REFERENCES taxes(id) ON DELETE SET NULL,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_sil_invoice ON sales_invoice_lines(invoice_id);
CREATE INDEX IF NOT EXISTS idx_sil_item ON sales_invoice_lines(item_id);

-- ------------------------------------------------------------
-- 7.5 sales_returns — مرتجعات البيع
-- Odoo: account.move (type='out_refund')
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sales_returns (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    return_no               TEXT NOT NULL,
    return_date             TEXT NOT NULL,
    invoice_id              INTEGER,                   -- original invoice
    partner_id              INTEGER NOT NULL,          -- customer
    warehouse_id            INTEGER,                   -- returns warehouse
    return_reason           TEXT,
    -- Currency
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    -- Amounts
    total_amount            REAL NOT NULL DEFAULT 0,
    discount_amount         REAL NOT NULL DEFAULT 0,
    tax_amount              REAL NOT NULL DEFAULT 0,
    net_amount              REAL NOT NULL DEFAULT 0,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',  -- draft / posted / cancelled / reversed
    payment_state           TEXT NOT NULL DEFAULT 'not_paid',
    -- Accounting
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    -- Notes
    notes                   TEXT,
    internal_note           TEXT,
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
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE RESTRICT,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, return_no)
);
CREATE INDEX IF NOT EXISTS idx_sr_company_date ON sales_returns(company_id, return_date);
CREATE INDEX IF NOT EXISTS idx_sr_partner ON sales_returns(partner_id);
CREATE INDEX IF NOT EXISTS idx_sr_invoice ON sales_returns(invoice_id);
CREATE INDEX IF NOT EXISTS idx_sr_status ON sales_returns(status);

-- ------------------------------------------------------------
-- 7.6 sales_return_lines — سطور مرتجعات البيع
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sales_return_lines (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    return_id               INTEGER NOT NULL,
    line_no                 INTEGER NOT NULL DEFAULT 1,
    item_id                 INTEGER NOT NULL,
    description             TEXT,
    quantity                REAL NOT NULL DEFAULT 0,
    uom_id                  INTEGER,
    unit_price              REAL NOT NULL DEFAULT 0,
    discount_percent        REAL NOT NULL DEFAULT 0,
    discount_value          REAL NOT NULL DEFAULT 0,
    tax_id                  INTEGER,
    tax_ids_json            TEXT,
    tax_amount              REAL NOT NULL DEFAULT 0,
    total_before_tax        REAL NOT NULL DEFAULT 0,
    total_amount            REAL NOT NULL DEFAULT 0,
    serial_nos              TEXT,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (return_id) REFERENCES sales_returns(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE RESTRICT,
    FOREIGN KEY (uom_id) REFERENCES uoms(id) ON DELETE SET NULL,
    FOREIGN KEY (tax_id) REFERENCES taxes(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_srl_return ON sales_return_lines(return_id);

-- ------------------------------------------------------------
-- 7.7 collections — التحصيلات
-- Odoo: account.payment (inbound)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS collections (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    collection_no           TEXT NOT NULL,
    collection_date         TEXT NOT NULL,
    partner_id              INTEGER NOT NULL,          -- customer
    invoice_id              INTEGER,                   -- optional link
    -- Amount
    amount                  REAL NOT NULL,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    -- Method
    payment_type            TEXT NOT NULL DEFAULT 'cash',  -- cash / bank_transfer / check / visa / wallet / bank_deposit
    payment_method          TEXT,                      -- legacy field
    bank_id                 INTEGER,                   -- treasury
    -- References
    reference_no            TEXT,
    -- Check
    check_id                INTEGER,
    check_no                TEXT,
    check_bank              TEXT,
    check_date              TEXT,
    check_status            TEXT,
    check_total             REAL NOT NULL DEFAULT 0,
    -- Transfer
    transfer_ref            TEXT,
    transfer_bank           TEXT,
    transfer_date           TEXT,
    -- Deposit
    depositor_name          TEXT,
    deposit_date            TEXT,
    maturity_date           TEXT,
    -- Wallet
    wallet_name             TEXT,
    wallet_phone            TEXT,
    wallet_ref              TEXT,
    -- Visa
    visa_last4              TEXT,
    visa_approval           TEXT,
    visa_date               TEXT,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',
    collection_type         TEXT DEFAULT 'general',    -- general / invoice
    -- Accounting
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    -- Notes
    notes                   TEXT,
    internal_note           TEXT,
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
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE RESTRICT,
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, collection_no)
);
CREATE INDEX IF NOT EXISTS idx_col_company_date ON collections(company_id, collection_date);
CREATE INDEX IF NOT EXISTS idx_col_partner ON collections(partner_id);
CREATE INDEX IF NOT EXISTS idx_col_invoice ON collections(invoice_id);
CREATE INDEX IF NOT EXISTS idx_col_status ON collections(status);

-- ------------------------------------------------------------
-- 7.8 sales_rep_commissions — عمولات المندوبين
-- Odoo: (custom)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sales_rep_commissions (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    sales_rep_id            INTEGER NOT NULL,          -- partners (sales_rep)
    item_id                 INTEGER,                   -- null = applies to all items
    commission_type         TEXT NOT NULL DEFAULT 'per_item',  -- percentage / per_item
    commission_value        REAL NOT NULL DEFAULT 0,
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (sales_rep_id) REFERENCES partners(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_src_rep ON sales_rep_commissions(sales_rep_id);
CREATE INDEX IF NOT EXISTS idx_src_item ON sales_rep_commissions(item_id);


-- ============================================================
-- SECTION 8: TREASURY (6 tables)
-- ============================================================

-- ------------------------------------------------------------
-- 8.1 banks — الخزائن والبنوك
-- Odoo: account.journal (type=bank/cash)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS banks (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    account_id              INTEGER,                   -- GL account
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    bank_type               TEXT NOT NULL DEFAULT 'bank',  -- bank / cash / treasury
    account_number          TEXT,
    iban                    TEXT,
    swift                   TEXT,
    branch_name             TEXT,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    opening_balance         REAL NOT NULL DEFAULT 0,
    current_balance         REAL NOT NULL DEFAULT 0,
    is_active               INTEGER NOT NULL DEFAULT 1,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);
CREATE INDEX IF NOT EXISTS idx_banks_company ON banks(company_id);
CREATE INDEX IF NOT EXISTS idx_banks_type ON banks(bank_type);
CREATE INDEX IF NOT EXISTS idx_banks_code ON banks(company_id, code);

-- ------------------------------------------------------------
-- 8.2 payment_methods — طرق الدفع
-- Odoo: account.payment.method
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS payment_methods (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    code                    TEXT NOT NULL,
    name                    TEXT NOT NULL,
    name_en                 TEXT,
    method_type             TEXT NOT NULL DEFAULT 'cash',  -- cash / bank_transfer / check / visa / wallet / bank_deposit
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ------------------------------------------------------------
-- 8.3 cash_receipts — إيصالات القبض
-- Odoo: account.payment (inbound)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cash_receipts (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    receipt_no              TEXT NOT NULL,
    receipt_date            TEXT NOT NULL,
    bank_id                 INTEGER NOT NULL,          -- treasury account
    amount                  REAL NOT NULL,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    payment_method          TEXT NOT NULL DEFAULT 'cash',
    payment_type            TEXT DEFAULT 'cash',
    account_id              INTEGER,                   -- credit account (revenue/other)
    partner_id              INTEGER,                   -- optional
    -- References
    reference_no            TEXT,
    check_id                INTEGER,
    -- Status
    status                  TEXT NOT NULL DEFAULT 'draft',
    -- Accounting
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    -- Notes
    description             TEXT,
    notes                   TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_id) REFERENCES journals(id) ON DELETE SET NULL,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE RESTRICT,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, receipt_no)
);
CREATE INDEX IF NOT EXISTS idx_cr_company_date ON cash_receipts(company_id, receipt_date);
CREATE INDEX IF NOT EXISTS idx_cr_bank ON cash_receipts(bank_id);
CREATE INDEX IF NOT EXISTS idx_cr_status ON cash_receipts(status);

-- ------------------------------------------------------------
-- 8.4 cash_payments — أذون الصرف
-- Odoo: account.payment (outbound)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cash_payments (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    payment_no              TEXT NOT NULL,
    payment_date            TEXT NOT NULL,
    bank_id                 INTEGER NOT NULL,
    amount                  REAL NOT NULL,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    payment_method          TEXT NOT NULL DEFAULT 'cash',
    payment_type            TEXT DEFAULT 'cash',
    account_id              INTEGER,                   -- debit account (expense/other)
    partner_id              INTEGER,                   -- optional
    reference_no            TEXT,
    check_id                INTEGER,
    status                  TEXT NOT NULL DEFAULT 'draft',
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    description             TEXT,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_id) REFERENCES journals(id) ON DELETE SET NULL,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE RESTRICT,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, payment_no)
);
CREATE INDEX IF NOT EXISTS idx_cp_company_date ON cash_payments(company_id, payment_date);
CREATE INDEX IF NOT EXISTS idx_cp_bank ON cash_payments(bank_id);
CREATE INDEX IF NOT EXISTS idx_cp_status ON cash_payments(status);

-- ------------------------------------------------------------
-- 8.5 cash_transfers — التحويلات الداخلية
-- Odoo: account.internal.transfer
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cash_transfers (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    journal_id              INTEGER,
    transfer_no             TEXT NOT NULL,
    transfer_date           TEXT NOT NULL,
    from_bank_id            INTEGER NOT NULL,
    to_bank_id              INTEGER NOT NULL,
    amount                  REAL NOT NULL,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    exchange_rate           REAL NOT NULL DEFAULT 1.0,
    status                  TEXT NOT NULL DEFAULT 'draft',
    journal_entry_id        INTEGER,
    reversed_entry_id       INTEGER,
    description             TEXT,
    notes                   TEXT,
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (journal_id) REFERENCES journals(id) ON DELETE SET NULL,
    FOREIGN KEY (from_bank_id) REFERENCES banks(id) ON DELETE RESTRICT,
    FOREIGN KEY (to_bank_id) REFERENCES banks(id) ON DELETE RESTRICT,
    FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    FOREIGN KEY (reversed_entry_id) REFERENCES journal_entries(id) ON DELETE SET NULL,
    UNIQUE(company_id, transfer_no)
);
CREATE INDEX IF NOT EXISTS idx_ct_company_date ON cash_transfers(company_id, transfer_date);
CREATE INDEX IF NOT EXISTS idx_ct_from_bank ON cash_transfers(from_bank_id);
CREATE INDEX IF NOT EXISTS idx_ct_to_bank ON cash_transfers(to_bank_id);

-- ------------------------------------------------------------
-- 8.6 checks — الشيكات
-- Odoo: account.payment (check)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS checks (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id              INTEGER NOT NULL,
    check_no                TEXT NOT NULL,
    check_type              TEXT NOT NULL DEFAULT 'incoming',  -- incoming / outgoing
    bank_name               TEXT,
    bank_id                 INTEGER,
    due_date                TEXT,
    amount                  REAL NOT NULL,
    currency                TEXT NOT NULL DEFAULT 'EGP',
    -- Status
    status                  TEXT NOT NULL DEFAULT 'under_collection',  -- under_collection / collected / returned / cancelled
    -- Source
    source_type             TEXT,                      -- collection / payment / supplier_payment
    source_id               INTEGER,
    -- Links
    collection_id           INTEGER,
    payment_id              INTEGER,
    partner_id              INTEGER,                   -- customer or supplier
    -- References
    notes                   TEXT,
    -- Audit
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by              INTEGER,
    updated_at              TIMESTAMP,
    updated_by              INTEGER,
    is_deleted              INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE SET NULL,
    FOREIGN KEY (collection_id) REFERENCES collections(id) ON DELETE SET NULL,
    FOREIGN KEY (payment_id) REFERENCES cash_payments(id) ON DELETE SET NULL,
    FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_checks_company ON checks(company_id);
CREATE INDEX IF NOT EXISTS idx_checks_status ON checks(status);
CREATE INDEX IF NOT EXISTS idx_checks_due_date ON checks(due_date);
CREATE INDEX IF NOT EXISTS idx_checks_partner ON checks(partner_id);
CREATE INDEX IF NOT EXISTS idx_checks_collection ON checks(collection_id);


-- ============================================================
-- END OF PART 3
-- ============================================================
-- Tables created: 20
-- Indexes created: 40+
-- ============================================================