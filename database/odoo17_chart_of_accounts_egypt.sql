-- ============================================================
-- Odoo 17 Chart of Accounts - Egypt (EGP)
-- مطابقة 100% لـ Odoo 17
-- ============================================================
-- Structure based on Odoo 17 standard Egyptian chart of accounts
-- Account types: asset, liability, equity, revenue, expense
-- Account nature: debit, credit
-- Level hierarchy: Level 1-5
-- ============================================================

-- Clear existing chart of accounts for company_id=1
DELETE FROM chart_of_accounts WHERE company_id=1;
DELETE FROM account_mapping WHERE company_id=1;

-- ============================================================
-- 1. ASSETS (الأصول) - Code: 1
-- ============================================================

-- Level 1: Root Asset Account
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, NULL, '1', 'الأصول', 'Assets', 'asset', 'debit', 1, 1);

-- Level 2: Current Assets (الأصول المتداولة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 1, '11', 'الأصول المتداولة', 'Current Assets', 'asset', 'debit', 2, 1);

-- Level 3: Cash & Bank (النقدية والبنوك)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='11' AND company_id=1), '110', 'النقدية والبنوك', 'Cash & Bank', 'asset', 'debit', 3, 1);

-- Level 4: Cash
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='110' AND company_id=1), '1100', 'الصندوق', 'Cash', 'asset', 'debit', 4, 0);

-- Level 4: Bank
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='110' AND company_id=1), '1101', 'البنك', 'Bank', 'asset', 'debit', 4, 0);

-- Level 3: Receivables (الذمم المدينة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='11' AND company_id=1), '120', 'الذمم المدينة', 'Receivables', 'asset', 'debit', 3, 1);

-- Level 4: Accounts Receivable
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group, reconcile) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1200', 'العملاء - الذمم المدينة', 'Accounts Receivable', 'asset', 'debit', 4, 0, 1);

-- Level 4: Advances to Employees
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1201', 'سلف الموظفين', 'Advances to Employees', 'asset', 'debit', 4, 0);

-- Level 3: Inventory (المخزون)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='11' AND company_id=1), '130', 'المخزون', 'Inventory', 'asset', 'debit', 3, 1);

-- Level 4: Raw Materials
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='130' AND company_id=1), '1300', 'المواد الخام', 'Raw Materials', 'asset', 'debit', 4, 0);

-- Level 4: Finished Goods
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='130' AND company_id=1), '1301', 'المنتجات التامة', 'Finished Goods', 'asset', 'debit', 4, 0);

-- Level 4: Work in Progress
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='130' AND company_id=1), '1302', 'الإنتاج تحت التشغيل', 'Work in Progress', 'asset', 'debit', 4, 0);

-- Level 3: VAT Receivable (ضريبة القيمة المضافة مستردة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='11' AND company_id=1), '140', 'ضريبة القيمة المضافة مستردة', 'VAT Receivable', 'asset', 'debit', 3, 0);

-- Level 2: Non-Current Assets (الأصول غير المتداولة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 1, '12', 'الأصول غير المتداولة', 'Non-Current Assets', 'asset', 'debit', 2, 1);

-- Level 3: Fixed Assets (الأصول الثابتة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='12' AND company_id=1), '120', 'الأصول الثابتة', 'Fixed Assets', 'asset', 'debit', 3, 1);

-- Level 4: Buildings
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1200', 'المباني', 'Buildings', 'asset', 'debit', 4, 0);

-- Level 4: Equipment
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1201', 'المعدات والأجهزة', 'Equipment', 'asset', 'debit', 4, 0);

-- Level 4: Vehicles
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1202', 'السيارات', 'Vehicles', 'asset', 'debit', 4, 0);

-- Level 4: Computers
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1203', 'أجهزة الكمبيوتر', 'Computers', 'asset', 'debit', 4, 0);

-- Level 4: Furniture
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1204', 'الأثاث', 'Furniture', 'asset', 'debit', 4, 0);

-- Level 4: Accumulated Depreciation
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='120' AND company_id=1), '1205', 'مجمع الإهلاك', 'Accumulated Depreciation', 'asset', 'credit', 4, 0);

-- Level 3: Prepayments (مقدمات)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='12' AND company_id=1), '130', 'مقدمات', 'Prepayments', 'asset', 'debit', 3, 1);

-- Level 4: Prepaid Expenses
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='130' AND company_id=1), '1300', 'مصروفات مسبقة الدفع', 'Prepaid Expenses', 'asset', 'debit', 4, 0);

-- ============================================================
-- 2. LIABILITIES (الالتزامات) - Code: 2
-- ============================================================

-- Level 1: Root Liability Account
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, NULL, '2', 'الالتزامات', 'Liabilities', 'liability', 'credit', 1, 1);

-- Level 2: Current Liabilities (الالتزامات المتداولة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 2, '21', 'الالتزامات المتداولة', 'Current Liabilities', 'liability', 'credit', 2, 1);

-- Level 3: Payables (الذمم الدائنة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='21' AND company_id=1), '210', 'الذمم الدائنة', 'Payables', 'liability', 'credit', 3, 1);

-- Level 4: Accounts Payable
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group, reconcile) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='210' AND company_id=1), '2100', 'الموردين - الذمم الدائنة', 'Accounts Payable', 'liability', 'credit', 4, 0, 1);

-- Level 4: Employee Payable
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='210' AND company_id=1), '2101', 'الرواتب المستحقة', 'Employee Payable', 'liability', 'credit', 4, 0);

-- Level 3: VAT Payable (ضريبة القيمة المضافة مستحقة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='21' AND company_id=1), '211', 'ضريبة القيمة المضافة مستحقة', 'VAT Payable', 'liability', 'credit', 3, 1);

-- Level 4: VAT Output (14%)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='211' AND company_id=1), '2110', 'ضريبة القيمة المضافة - مخرجات', 'VAT Output (14%)', 'liability', 'credit', 4, 0);

-- Level 4: Withholding Tax Payable
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='211' AND company_id=1), '2111', 'ضريبة استقطاع - مستحقة', 'Withholding Tax Payable', 'liability', 'credit', 4, 0);

-- Level 4: Table Tax Payable
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='211' AND company_id=1), '2112', 'ضريبة الجداول - مستحقة', 'Table Tax Payable', 'liability', 'credit', 4, 0);

-- Level 3: Tax Payable (ضرائب أخرى)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='21' AND company_id=1), '212', 'ضرائب أخرى', 'Other Taxes Payable', 'liability', 'credit', 3, 1);

-- Level 4: Income Tax Payable
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='212' AND company_id=1), '2120', 'ضريبة الدخل', 'Income Tax Payable', 'liability', 'credit', 4, 0);

-- Level 2: Non-Current Liabilities (الالتزامات غير المتداولة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 2, '22', 'الالتزامات غير المتداولة', 'Non-Current Liabilities', 'liability', 'credit', 2, 1);

-- Level 3: Long-term Loans (القروض طويلة الأجل)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='22' AND company_id=1), '220', 'القروض طويلة الأجل', 'Long-term Loans', 'liability', 'credit', 3, 1);

-- ============================================================
-- 3. EQUITY (حقوق الملكية) - Code: 3
-- ============================================================

-- Level 1: Root Equity Account
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, NULL, '3', 'حقوق الملكية', 'Equity', 'equity', 'credit', 1, 1);

-- Level 2: Capital (رأس المال)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 3, '31', 'رأس المال', 'Capital', 'equity', 'credit', 2, 1);

-- Level 3: Share Capital
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='31' AND company_id=1), '310', 'رأس المال', 'Share Capital', 'equity', 'credit', 3, 0);

-- Level 2: Retained Earnings (أرباح محتجزة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 3, '32', 'أرباح محتجزة', 'Retained Earnings', 'equity', 'credit', 2, 1);

-- Level 3: Current Year Earnings
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='32' AND company_id=1), '320', 'أرباح السنة الحالية', 'Current Year Earnings', 'equity', 'credit', 3, 0);

-- Level 2: Opening Balance (أرصدة افتتاحية)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 3, '33', 'أرصدة افتتاحية', 'Opening Balance', 'equity', 'credit', 2, 1);

-- Level 3: Profit/Loss from Previous Years
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='33' AND company_id=1), '330', 'أرباح/خسائر السنوات السابقة', 'Profit/Loss from Previous Years', 'equity', 'credit', 3, 0);

-- ============================================================
-- 4. REVENUE (الإيرادات) - Code: 4
-- ============================================================

-- Level 1: Root Revenue Account
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, NULL, '4', 'الإيرادات', 'Revenue', 'revenue', 'credit', 1, 1);

-- Level 2: Sales Revenue (إيرادات المبيعات)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 4, '41', 'إيرادات المبيعات', 'Sales Revenue', 'revenue', 'credit', 2, 1);

-- Level 3: Domestic Sales
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='41' AND company_id=1), '410', 'مبيعات محلية', 'Domestic Sales', 'revenue', 'credit', 3, 0);

-- Level 3: Export Sales
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='41' AND company_id=1), '411', 'مبيعات تصدير', 'Export Sales', 'revenue', 'credit', 3, 0);

-- Level 2: Other Revenue (إيرادات أخرى)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 4, '42', 'إيرادات أخرى', 'Other Revenue', 'revenue', 'credit', 2, 1);

-- Level 3: Service Revenue
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='42' AND company_id=1), '420', 'إيرادات الخدمات', 'Service Revenue', 'revenue', 'credit', 3, 0);

-- Level 3: Interest Income
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='42' AND company_id=1), '421', 'إيرادات الفوائد', 'Interest Income', 'revenue', 'credit', 3, 0);

-- ============================================================
-- 5. EXPENSES (المصروفات) - Code: 5
-- ============================================================

-- Level 1: Root Expense Account
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, NULL, '5', 'المصروفات', 'Expenses', 'expense', 'debit', 1, 1);

-- Level 2: Cost of Goods Sold (تكلفة المبيعات)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 5, '51', 'تكلفة المبيعات', 'Cost of Goods Sold', 'expense', 'debit', 2, 1);

-- Level 3: Raw Materials Cost
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='51' AND company_id=1), '510', 'تكلفة المواد الخام', 'Raw Materials Cost', 'expense', 'debit', 3, 0);

-- Level 3: Finished Goods Cost
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='51' AND company_id=1), '511', 'تكلفة المنتجات التامة', 'Finished Goods Cost', 'expense', 'debit', 3, 0);

-- Level 2: Salaries & Wages (الرواتب والأجور)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 5, '52', 'الرواتب والأجور', 'Salaries & Wages', 'expense', 'debit', 2, 1);

-- Level 3: Salaries
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='52' AND company_id=1), '520', 'الرواتب الأساسية', 'Salaries', 'expense', 'debit', 3, 0);

-- Level 3: Wages
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='52' AND company_id=1), '521', 'الأجور الإضافية', 'Wages', 'expense', 'debit', 3, 0);

-- Level 3: Bonuses
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='52' AND company_id=1), '522', 'المكافآت والحواف', 'Bonuses', 'expense', 'debit', 3, 0);

-- Level 3: Social Insurance
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='52' AND company_id=1), '523', 'التأمينات الاجتماعية', 'Social Insurance', 'expense', 'debit', 3, 0);

-- Level 2: Depreciation (مصروفات الإهلاك)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 5, '53', 'مصروفات الإهلاك', 'Depreciation', 'expense', 'debit', 2, 1);

-- Level 3: Building Depreciation
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='53' AND company_id=1), '530', 'إهلاك المباني', 'Building Depreciation', 'expense', 'debit', 3, 0);

-- Level 3: Equipment Depreciation
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='53' AND company_id=1), '531', 'إهلاك المعدات', 'Equipment Depreciation', 'expense', 'debit', 3, 0);

-- Level 3: Vehicle Depreciation
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='53' AND company_id=1), '532', 'إهلاك السيارات', 'Vehicle Depreciation', 'expense', 'debit', 3, 0);

-- Level 2: Operating Expenses (مصروفات تشغيلية)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 5, '54', 'مصروفات تشغيلية', 'Operating Expenses', 'expense', 'debit', 2, 1);

-- Level 3: Rent (الإيجارات)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '540', 'الإيجارات', 'Rent', 'expense', 'debit', 3, 0);

-- Level 3: Utilities (الكهرباء والمياه)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '541', 'الكهرباء والمياه', 'Utilities', 'expense', 'debit', 3, 0);

-- Level 3: Maintenance & Repairs (الصيانة والإصلاح)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '542', 'الصيانة والإصلاح', 'Maintenance & Repairs', 'expense', 'debit', 3, 0);

-- Level 3: Office Supplies (المستلزمات المكتبية)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '543', 'المستلزمات المكتبية', 'Office Supplies', 'expense', 'debit', 3, 0);

-- Level 3: Marketing & Advertising (التسويق والإعلان)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '544', 'التسويق والإعلان', 'Marketing & Advertising', 'expense', 'debit', 3, 0);

-- Level 3: Travel Expenses (مصروفات السفر)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '545', 'مصروفات السفر', 'Travel Expenses', 'expense', 'debit', 3, 0);

-- Level 3: Communication (الاتصالات)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '546', 'الاتصالات', 'Communication', 'expense', 'debit', 3, 0);

-- Level 3: Insurance (التأمينات)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='54' AND company_id=1), '547', 'التأمينات', 'Insurance', 'expense', 'debit', 3, 0);

-- Level 2: Financial Expenses (مصروفات مالية)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 5, '55', 'مصروفات مالية', 'Financial Expenses', 'expense', 'debit', 2, 1);

-- Level 3: Interest Expense (مصروفات الفوائد)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='55' AND company_id=1), '550', 'مصروفات الفوائد', 'Interest Expense', 'expense', 'debit', 3, 0);

-- Level 3: Bank Charges (مصروفات البنوك)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='55' AND company_id=1), '551', 'مصروفات البنوك', 'Bank Charges', 'expense', 'debit', 3, 0);

-- Level 3: Bad Debts (الديون المعدومة)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='55' AND company_id=1), '552', 'الديون المعدومة', 'Bad Debts', 'expense', 'debit', 3, 0);

-- Level 2: Scrap & Losses (الهالك والخسائر)
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, 5, '56', 'الهالك والخسائر', 'Scrap & Losses', 'expense', 'debit', 2, 1);

-- Level 3: Scrap Expense
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='56' AND company_id=1), '560', 'مصروفات الهالك', 'Scrap Expense', 'expense', 'debit', 3, 0);

-- Level 3: Loss on Disposal
INSERT INTO chart_of_accounts (company_id, parent_id, code, name, name_en, account_type, account_nature, level, is_group) 
VALUES (1, (SELECT id FROM chart_of_accounts WHERE code='56' AND company_id=1), '561', 'خسائر بيع الأصول', 'Loss on Disposal', 'expense', 'debit', 3, 0);

-- ============================================================
-- ACCOUNT MAPPINGS (ربط الحسابات بالعمليات)
-- ============================================================

-- Inventory Accounts
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'inventory_account', id, 'المخزون الرئيسي' 
FROM chart_of_accounts WHERE code='1300' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'cogs_account', id, 'تكلفة المبيعات' 
FROM chart_of_accounts WHERE code='511' AND company_id=1;

-- Sales Accounts
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'sales_revenue_account', id, 'إيرادات المبيعات' 
FROM chart_of_accounts WHERE code='410' AND company_id=1;

-- AR/AP Accounts
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'ar_account', id, 'العملاء - الذمم المدينة' 
FROM chart_of_accounts WHERE code='1200' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'ap_account', id, 'الموردين - الذمم الدائنة' 
FROM chart_of_accounts WHERE code='2100' AND company_id=1;

-- Cash/Bank Accounts
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'cash_account', id, 'الصندوق' 
FROM chart_of_accounts WHERE code='1100' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'bank_account', id, 'البنك' 
FROM chart_of_accounts WHERE code='1101' AND company_id=1;

-- Tax Accounts
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'vat_input_account', id, 'ضريبة القيمة المضافة مستردة' 
FROM chart_of_accounts WHERE code='140' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'vat_output_account', id, 'ضريبة القيمة المضافة - مخرجات' 
FROM chart_of_accounts WHERE code='2110' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'withholding_account', id, 'ضريبة استقطاع - مستحقة' 
FROM chart_of_accounts WHERE code='2111' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'table_tax_account', id, 'ضريبة الجداول - مستحقة' 
FROM chart_of_accounts WHERE code='2112' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'income_tax_account', id, 'ضريبة الدخل' 
FROM chart_of_accounts WHERE code='2120' AND company_id=1;

-- Payroll Accounts
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'salaries_account', id, 'الرواتب الأساسية' 
FROM chart_of_accounts WHERE code='520' AND company_id=1;

INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'salary_payable_account', id, 'الرواتب المستحقة' 
FROM chart_of_accounts WHERE code='2101' AND company_id=1;

-- Expense Accounts
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'scrap_account', id, 'مصروفات الهالك' 
FROM chart_of_accounts WHERE code='560' AND company_id=1;

-- Opening Balance Account
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'opening_balance_account', id, 'أرصدة افتتاحية' 
FROM chart_of_accounts WHERE code='330' AND company_id=1;

-- Additional Expenses Account
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'additional_expenses_account', id, 'مصروفات تشغيلية عامة' 
FROM chart_of_accounts WHERE code='543' AND company_id=1;

-- Purchases Account (for purchase receipts without GRNI)
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'purchases_account', id, 'حساب المشتريات العام' 
FROM chart_of_accounts WHERE code='410' AND company_id=1;

-- GRNI Account (Goods Received Not Invoiced)
INSERT INTO account_mapping (company_id, map_key, account_id, notes) 
SELECT company_id, 'grni_account', id, 'استلام مؤقت - غير مفوتر' 
FROM chart_of_accounts WHERE code='2100' AND company_id=1;

-- ============================================================
-- COMPLETE
-- ============================================================
