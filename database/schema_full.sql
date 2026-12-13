-- ============================================================
-- Factory v2 - Full Database Schema
-- يشمل كل الأعمدة (مستخدمة حالياً + مستقبلية)
-- ============================================================

PRAGMA foreign_keys = ON;

-- ============================================================
-- 1. الشركات والفروع
-- ============================================================
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    name_en TEXT,
    phone TEXT,
    phone2 TEXT,
    address TEXT,
    email TEXT,
    website TEXT,
    tax_number TEXT,
    commercial_register TEXT,
    logo_path TEXT,
    currency TEXT DEFAULT 'EGP',
    fiscal_year_start TEXT DEFAULT '01-01',
    fiscal_year_end TEXT DEFAULT '12-31',
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    address TEXT,
    phone TEXT,
    manager_name TEXT,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ============================================================
-- 2. الإدارات والأقسام والموظفين
-- ============================================================
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    manager_id INTEGER,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER NOT NULL,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    national_id TEXT,
    phone1 TEXT,
    phone2 TEXT,
    address TEXT,
    email TEXT,
    birth_date TEXT,
    hire_date TEXT,
    department_id INTEGER,
    section_id INTEGER,
    job_title TEXT,
    salary REAL DEFAULT 0,
    insurance_number TEXT,
    bank_account TEXT,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ============================================================
-- 3. المخازن والبنوك
-- ============================================================
CREATE TABLE IF NOT EXISTS warehouses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    branch_id INTEGER,
    parent_id INTEGER,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    warehouse_type TEXT DEFAULT 'main',  -- main/sub/returns/under_inspection
    location TEXT,
    manager_name TEXT,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES warehouses(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS banks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    bank_type TEXT DEFAULT 'bank',  -- bank/cash/treasury
    account_number TEXT,
    iban TEXT,
    branch_name TEXT,
    currency TEXT DEFAULT 'EGP',
    opening_balance REAL DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ============================================================
-- 4. دليل الحسابات
-- ============================================================
CREATE TABLE IF NOT EXISTS chart_of_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    parent_id INTEGER,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    name_en TEXT,
    account_type TEXT NOT NULL,  -- asset/liability/equity/revenue/expense
    account_nature TEXT,  -- debit/credit
    level INTEGER DEFAULT 1,
    is_group INTEGER DEFAULT 0,  -- 1 = مجموعة، 0 = قابل للترحيل
    is_active INTEGER DEFAULT 1,
    opening_balance REAL DEFAULT 0,
    opening_balance_type TEXT DEFAULT 'debit',
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS account_mapping (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    map_key TEXT NOT NULL,  -- inventory, cogs, sales, tax_output, ar, ap, cash...
    account_id INTEGER NOT NULL,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE CASCADE,
    UNIQUE(company_id, map_key)
);

-- ============================================================
-- 5. الوحدات والأنواع والضرائب
-- ============================================================
CREATE TABLE IF NOT EXISTS units (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS item_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS taxes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    tax_type TEXT NOT NULL,  -- vat/table/withholding/addition/income
    rate REAL NOT NULL DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, code)
);

-- ============================================================
-- 6. العملاء والموردين
-- ============================================================
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    name_en TEXT,
    phone1 TEXT,
    phone2 TEXT,
    address TEXT,
    email TEXT,
    contact_person TEXT,
    sales_rep TEXT,
    start_date TEXT,
    credit_limit REAL DEFAULT 0,
    credit_days INTEGER DEFAULT 0,
    customer_type TEXT,  -- retail/wholesale/distributor/vip/...
    tax_number TEXT,
    commercial_register TEXT,
    account_id INTEGER,
    is_active INTEGER DEFAULT 1,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    name_en TEXT,
    phone1 TEXT,
    phone2 TEXT,
    address TEXT,
    email TEXT,
    contact_person TEXT,
    sales_rep TEXT,
    start_date TEXT,
    credit_limit REAL DEFAULT 0,
    credit_days INTEGER DEFAULT 0,
    tax_number TEXT,
    commercial_register TEXT,
    account_id INTEGER,
    is_active INTEGER DEFAULT 1,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);

-- ============================================================
-- 7. الأصناف والمخزون
-- ============================================================
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    name_en TEXT,
    barcode TEXT,
    unit_id INTEGER,
    item_type_id INTEGER,
    cost REAL DEFAULT 0,
    price REAL DEFAULT 0,
    stock REAL DEFAULT 0,
    min_stock REAL DEFAULT 0,
    max_stock REAL DEFAULT 0,
    is_taxable INTEGER DEFAULT 0,
    tax_id INTEGER,
    inventory_account_id INTEGER,
    cogs_account_id INTEGER,
    sales_account_id INTEGER,
    has_serial INTEGER DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (unit_id) REFERENCES units(id) ON DELETE SET NULL,
    FOREIGN KEY (item_type_id) REFERENCES item_types(id) ON DELETE SET NULL,
    FOREIGN KEY (tax_id) REFERENCES taxes(id) ON DELETE SET NULL,
    UNIQUE(company_id, code)
);

CREATE TABLE IF NOT EXISTS bom (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    component_id INTEGER NOT NULL,
    quantity REAL NOT NULL DEFAULT 1,
    unit_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (component_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS stock_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    warehouse_id INTEGER,
    move_type TEXT NOT NULL,  -- in/out/transfer/adjust
    reference_type TEXT,  -- purchase/sale/return/opening/adjust
    reference_id INTEGER,
    quantity REAL NOT NULL,
    unit_cost REAL DEFAULT 0,
    total_cost REAL DEFAULT 0,
    move_date TEXT NOT NULL,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS item_serials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    serial_no TEXT NOT NULL,
    status TEXT DEFAULT 'in_stock',  -- in_stock/sold/returned/scrap
    receipt_id INTEGER,
    production_receipt_id INTEGER REFERENCES production_finish_receipts(id) ON DELETE SET NULL,
    invoice_id INTEGER,
    warehouse_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    UNIQUE(company_id, serial_no)
);

-- ============================================================
-- 8. المشتريات
-- ============================================================
CREATE TABLE IF NOT EXISTS purchase_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    invoice_no TEXT NOT NULL,
    supplier_invoice_no TEXT,
    invoice_date TEXT NOT NULL,
    supplier_id INTEGER NOT NULL,
    receipt_no TEXT,
    payment_method TEXT DEFAULT 'cash',  -- cash/credit
    warehouse_id INTEGER,
    total_amount REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    net_amount REAL DEFAULT 0,
    paid_amount REAL DEFAULT 0,
    status TEXT DEFAULT 'draft',  -- draft/posted/cancelled
    journal_entry_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id),
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id),
    UNIQUE(company_id, invoice_no)
);

CREATE TABLE IF NOT EXISTS purchase_invoice_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    discount_percent REAL DEFAULT 0,
    discount_value REAL DEFAULT 0,
    tax_id INTEGER,
    tax_amount REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    warehouse_id INTEGER,
    notes TEXT,
    FOREIGN KEY (invoice_id) REFERENCES purchase_invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE IF NOT EXISTS purchase_returns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    return_no TEXT NOT NULL,
    invoice_id INTEGER,
    return_date TEXT NOT NULL,
    supplier_id INTEGER NOT NULL,
    warehouse_id INTEGER,
    total_amount REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    net_amount REAL DEFAULT 0,
    status TEXT DEFAULT 'draft',
    journal_entry_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (invoice_id) REFERENCES purchase_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id),
    UNIQUE(company_id, return_no)
);

CREATE TABLE IF NOT EXISTS purchase_return_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    return_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    tax_id INTEGER,
    tax_amount REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    FOREIGN KEY (return_id) REFERENCES purchase_returns(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

-- ============================================================
-- 9. المبيعات
-- ============================================================
CREATE TABLE IF NOT EXISTS receipt_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    note_no TEXT NOT NULL,
    note_date TEXT NOT NULL,
    customer_id INTEGER NOT NULL,
    delivery_address TEXT,
    driver_name TEXT,
    receiver_name TEXT,
    warehouse_id INTEGER,
    status TEXT DEFAULT 'draft',  -- draft/delivered/invoiced/cancelled
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES customers(id),
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id),
    UNIQUE(company_id, note_no)
);

CREATE TABLE IF NOT EXISTS receipt_note_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    quantity REAL NOT NULL,
    serial_nos TEXT,  -- JSON array
    notes TEXT,
    FOREIGN KEY (note_id) REFERENCES receipt_notes(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE IF NOT EXISTS sales_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    invoice_no TEXT NOT NULL,
    invoice_date TEXT NOT NULL,
    customer_id INTEGER NOT NULL,
    receipt_id INTEGER,
    payment_type TEXT DEFAULT 'cash',  -- cash/credit
    warehouse_id INTEGER,
    total_amount REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    net_amount REAL DEFAULT 0,
    paid_amount REAL DEFAULT 0,
    status TEXT DEFAULT 'draft',
    journal_entry_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES customers(id),
    FOREIGN KEY (receipt_id) REFERENCES receipt_notes(id) ON DELETE SET NULL,
    UNIQUE(company_id, invoice_no)
);

CREATE TABLE IF NOT EXISTS sales_invoice_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    discount_percent REAL DEFAULT 0,
    discount_value REAL DEFAULT 0,
    tax_id INTEGER,
    tax_amount REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    cost_price REAL DEFAULT 0,
    serial_nos TEXT,
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE IF NOT EXISTS sales_returns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    return_no TEXT NOT NULL,
    invoice_id INTEGER,
    return_date TEXT NOT NULL,
    customer_id INTEGER NOT NULL,
    warehouse_id INTEGER,
    return_reason TEXT,
    total_amount REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    net_amount REAL DEFAULT 0,
    status TEXT DEFAULT 'draft',
    journal_entry_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(id),
    UNIQUE(company_id, return_no)
);

CREATE TABLE IF NOT EXISTS sales_return_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    return_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    serial_nos TEXT,
    total_amount REAL DEFAULT 0,
    FOREIGN KEY (return_id) REFERENCES sales_returns(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id)
);

-- ============================================================
-- 10. التحصيلات والمدفوعات والشيكات
-- ============================================================
CREATE TABLE IF NOT EXISTS collections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    collection_no TEXT NOT NULL,
    collection_date TEXT NOT NULL,
    customer_id INTEGER NOT NULL,
    invoice_id INTEGER,
    amount REAL NOT NULL,
    payment_method TEXT NOT NULL,  -- cash/bank/check/visa/wallet
    bank_id INTEGER,
    reference_no TEXT,
    notes TEXT,
    status TEXT DEFAULT 'draft',
    journal_entry_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES customers(id),
    FOREIGN KEY (invoice_id) REFERENCES sales_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE SET NULL,
    UNIQUE(company_id, collection_no)
);

CREATE TABLE IF NOT EXISTS supplier_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    payment_no TEXT NOT NULL,
    payment_date TEXT NOT NULL,
    supplier_id INTEGER NOT NULL,
    invoice_id INTEGER,
    amount REAL NOT NULL,
    payment_method TEXT NOT NULL,
    bank_id INTEGER,
    reference_no TEXT,
    notes TEXT,
    status TEXT DEFAULT 'draft',
    journal_entry_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id),
    FOREIGN KEY (invoice_id) REFERENCES purchase_invoices(id) ON DELETE SET NULL,
    FOREIGN KEY (bank_id) REFERENCES banks(id) ON DELETE SET NULL,
    UNIQUE(company_id, payment_no)
);

CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    check_no TEXT NOT NULL,
    bank_name TEXT,
    due_date TEXT,
    amount REAL NOT NULL,
    status TEXT DEFAULT 'under_collection',  -- under_collection/collected/returned/cancelled
    source_type TEXT,  -- collection/payment
    source_id INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);

-- ============================================================
-- 11. المحاسبة
-- ============================================================
CREATE TABLE IF NOT EXISTS journal_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    entry_no TEXT NOT NULL,
    entry_date TEXT NOT NULL,
    description TEXT,
    source_type TEXT DEFAULT 'manual',  -- manual/sales/purchase/collection/payment/opening
    source_id INTEGER,
    total_debit REAL DEFAULT 0,
    total_credit REAL DEFAULT 0,
    status TEXT DEFAULT 'draft',  -- draft/posted
    created_by INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, entry_no)
);

CREATE TABLE IF NOT EXISTS journal_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id INTEGER NOT NULL,
    account_id INTEGER NOT NULL,
    debit REAL DEFAULT 0,
    credit REAL DEFAULT 0,
    description TEXT,
    cost_center_id INTEGER,
    FOREIGN KEY (entry_id) REFERENCES journal_entries(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id)
);

CREATE TABLE IF NOT EXISTS opening_balances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    balance_type TEXT NOT NULL,  -- item/bank/customer/supplier/account
    reference_id INTEGER NOT NULL,
    debit REAL DEFAULT 0,
    credit REAL DEFAULT 0,
    quantity REAL DEFAULT 0,
    unit_cost REAL DEFAULT 0,
    notes TEXT,
    is_posted INTEGER DEFAULT 0,
    journal_entry_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);

-- ============================================================
-- 12. الإنتاج
-- ============================================================
CREATE TABLE IF NOT EXISTS production_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    order_no TEXT NOT NULL,
    order_date TEXT NOT NULL,
    product_id INTEGER NOT NULL,
    quantity REAL NOT NULL,
    warehouse_id INTEGER,
    status TEXT DEFAULT 'draft',  -- draft/in_progress/completed/cancelled
    start_date TEXT,
    end_date TEXT,
    total_cost REAL DEFAULT 0,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES items(id),
    UNIQUE(company_id, order_no)
);

-- ============================================================
-- 13. الصيانة
-- ============================================================
CREATE TABLE IF NOT EXISTS maintenance_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    customer_id INTEGER,
    device_name TEXT NOT NULL,
    serial_no TEXT,
    model TEXT,
    brand TEXT,
    problem_description TEXT,
    received_date TEXT,
    delivered_date TEXT,
    status TEXT DEFAULT 'received',  -- received/repairing/done/delivered
    total_cost REAL DEFAULT 0,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL
);

-- ============================================================
-- 14. الإعدادات والمستخدمين والسجلات
-- ============================================================
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER,
    setting_key TEXT NOT NULL,
    setting_value TEXT,
    setting_type TEXT DEFAULT 'text',
    notes TEXT,
    UNIQUE(company_id, setting_key)
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT,
    role TEXT DEFAULT 'user',  -- admin/manager/accountant/sales/user
    email TEXT,
    phone TEXT,
    is_active INTEGER DEFAULT 1,
    last_login TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER,
    user_id INTEGER,
    action TEXT NOT NULL,  -- create/update/delete/post/print
    table_name TEXT,
    record_id INTEGER,
    old_values TEXT,  -- JSON
    new_values TEXT,  -- JSON
    ip_address TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- 15. الفهارس (Indexes) لتحسين الأداء
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_customers_company ON customers(company_id);
CREATE INDEX IF NOT EXISTS idx_customers_code ON customers(company_id, code);
CREATE INDEX IF NOT EXISTS idx_suppliers_company ON suppliers(company_id);
CREATE INDEX IF NOT EXISTS idx_items_company ON items(company_id);
CREATE INDEX IF NOT EXISTS idx_items_barcode ON items(company_id, barcode);
CREATE INDEX IF NOT EXISTS idx_purchase_inv_company_date ON purchase_invoices(company_id, invoice_date);
CREATE INDEX IF NOT EXISTS idx_purchase_inv_supplier ON purchase_invoices(supplier_id);
CREATE INDEX IF NOT EXISTS idx_sales_inv_company_date ON sales_invoices(company_id, invoice_date);
CREATE INDEX IF NOT EXISTS idx_sales_inv_customer ON sales_invoices(customer_id);
CREATE INDEX IF NOT EXISTS idx_journal_entries_company_date ON journal_entries(company_id, entry_date);
CREATE INDEX IF NOT EXISTS idx_journal_lines_entry ON journal_lines(entry_id);
CREATE INDEX IF NOT EXISTS idx_journal_lines_account ON journal_lines(account_id);
CREATE INDEX IF NOT EXISTS idx_stock_moves_item ON stock_moves(item_id, move_date);
CREATE INDEX IF NOT EXISTS idx_collections_customer ON collections(customer_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_date ON audit_log(created_at);

-- ============================================================
-- 16. Views مفيدة للتقارير
-- ============================================================
CREATE VIEW IF NOT EXISTS v_customer_balances AS
SELECT 
    c.id AS customer_id,
    c.company_id,
    c.code,
    c.name,
    COALESCE(SUM(si.net_amount), 0) - COALESCE(SUM(col.amount), 0) AS balance
FROM customers c
LEFT JOIN sales_invoices si ON si.customer_id = c.id AND si.status = 'posted'
LEFT JOIN collections col ON col.customer_id = c.id AND col.status = 'posted'
GROUP BY c.id;

CREATE VIEW IF NOT EXISTS v_supplier_balances AS
SELECT 
    s.id AS supplier_id,
    s.company_id,
    s.code,
    s.name,
    COALESCE(SUM(pi.net_amount), 0) - COALESCE(SUM(sp.amount), 0) AS balance
FROM suppliers s
LEFT JOIN purchase_invoices pi ON pi.supplier_id = s.id AND pi.status = 'posted'
LEFT JOIN supplier_payments sp ON sp.supplier_id = s.id AND sp.status = 'posted'
GROUP BY s.id;