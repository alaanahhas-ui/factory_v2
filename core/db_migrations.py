# -*- coding: utf-8 -*-
"""ترحيلات قاعدة البيانات — M1"""
from core.db import get_conn

def migrate_v2():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS account_mapping (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL DEFAULT 1,
            mapping_key TEXT NOT NULL,
            account_id INTEGER NOT NULL,
            description TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id, mapping_key),
            FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS opening_balances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL DEFAULT 1,
            fiscal_year TEXT NOT NULL,
            balance_type TEXT NOT NULL,
            balance_date TEXT NOT NULL,
            status TEXT DEFAULT 'draft',
            journal_entry_id INTEGER,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS opening_balance_lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opening_balance_id INTEGER NOT NULL,
            item_id INTEGER,
            bank_id INTEGER,
            account_id INTEGER,
            debit REAL DEFAULT 0,
            credit REAL DEFAULT 0,
            description TEXT,
            FOREIGN KEY (opening_balance_id) REFERENCES opening_balances(id),
            FOREIGN KEY (item_id) REFERENCES items(id),
            FOREIGN KEY (bank_id) REFERENCES banks(id),
            FOREIGN KEY (account_id) REFERENCES chart_of_accounts(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS inventory_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL DEFAULT 1,
            trans_no TEXT UNIQUE NOT NULL,
            trans_date TEXT NOT NULL,
            trans_type TEXT NOT NULL,
            warehouse_id INTEGER,
            to_warehouse_id INTEGER,
            reference TEXT,
            notes TEXT,
            status TEXT DEFAULT 'draft',
            journal_entry_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS inventory_transaction_lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_id INTEGER NOT NULL,
            item_id INTEGER NOT NULL,
            unit TEXT,
            quantity REAL NOT NULL,
            unit_cost REAL DEFAULT 0,
            total_cost REAL DEFAULT 0,
            FOREIGN KEY (transaction_id) REFERENCES inventory_transactions(id),
            FOREIGN KEY (item_id) REFERENCES items(id)
        )
    """)

    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_mapping_key ON account_mapping(company_id, mapping_key)",
        "CREATE INDEX IF NOT EXISTS idx_ob_year ON opening_balances(company_id, fiscal_year)",
        "CREATE INDEX IF NOT EXISTS idx_obl_parent ON opening_balance_lines(opening_balance_id)",
        "CREATE INDEX IF NOT EXISTS idx_inv_trans_date ON inventory_transactions(company_id, trans_date)",
        "CREATE INDEX IF NOT EXISTS idx_inv_trans_type ON inventory_transactions(trans_type)",
        "CREATE INDEX IF NOT EXISTS idx_inv_lines_trans ON inventory_transaction_lines(transaction_id)",
        "CREATE INDEX IF NOT EXISTS idx_inv_lines_item ON inventory_transaction_lines(item_id)",
        "CREATE INDEX IF NOT EXISTS idx_je_company_date ON journal_entries(company_id, entry_date)",
        "CREATE INDEX IF NOT EXISTS idx_jl_entry ON journal_lines(entry_id)",
        "CREATE INDEX IF NOT EXISTS idx_jl_account ON journal_lines(account_id)"
    ]
    for idx_sql in indexes:
        try: cur.execute(idx_sql)
        except: pass

    try:
        cur.execute("PRAGMA table_info(items)")
        cols = [r["name"] for r in cur.fetchall()]
        if "company_id" not in cols:
            cur.execute("ALTER TABLE items ADD COLUMN company_id INTEGER DEFAULT 1")
    except: pass

    try:
        cur.execute("PRAGMA table_info(banks)")
        cols = [r["name"] for r in cur.fetchall()]
        if "company_id" not in cols:
            cur.execute("ALTER TABLE banks ADD COLUMN company_id INTEGER DEFAULT 1")
    except: pass

    conn.commit()
    conn.close()
    print("✅ M1 Migration completed successfully")

def ensure_default_accounts(company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    defaults = [
        ("inventory_account",      "المخزون",              "asset",     "ACC-100100"),
        ("cogs_account",           "تكلفة المبيعات",        "expense",   "ACC-500100"),
        ("sales_revenue_account",  "إيرادات المبيعات",      "revenue",   "ACC-400100"),
        ("purchases_account",      "المشتريات",             "expense",   "ACC-500200"),
        ("vat_input_account",      "ضريبة القيمة المضافة - مدخلات", "asset", "ACC-100200"),
        ("vat_output_account",     "ضريبة القيمة المضافة - مخرجات", "liability", "ACC-200100"),
        ("cash_account",           "الخزينة",               "asset",     "ACC-100300"),
        ("bank_account",           "البنك",                 "asset",     "ACC-100400"),
        ("ar_account",             "العملاء",               "asset",     "ACC-100500"),
        ("ap_account",             "الموردون",              "liability", "ACC-200200"),
        ("opening_balance_account","أرصدة افتتاحية",         "equity",    "ACC-300100"),
        ("wip_account",            "إنتاج تحت التشغيل",      "asset",     "ACC-100600"),
        ("scrap_account",          "هالك وتسويات مخزون",     "expense",   "ACC-500300"),
        ("salaries_account",       "الرواتب والأجور",        "expense",   "ACC-500400"),
        ("depreciation_account",   "مصروف الإهلاك",         "expense",   "ACC-500500"),
        ("fixed_assets_account",   "الأصول الثابتة",         "asset",     "ACC-100700"),
        ("accumulated_dep_account","مجمع الإهلاك",          "asset",     "ACC-100800")
    ]
    for key, name, acc_type, suggested_code in defaults:
        cur.execute("SELECT id FROM account_mapping WHERE company_id=? AND mapping_key=? AND is_active=1", (company_id, key))
        if cur.fetchone(): continue

        cur.execute("SELECT id FROM chart_of_accounts WHERE name=? AND is_active=1 LIMIT 1", (name,))
        acc_row = cur.fetchone()

        if acc_row:
            account_id = acc_row["id"]
        else:
            cur.execute("SELECT id FROM chart_of_accounts WHERE code=?", (suggested_code,))
            if cur.fetchone():
                cur.execute("SELECT MAX(CAST(SUBSTR(code, 5) AS INTEGER)) FROM chart_of_accounts WHERE parent_id IS NULL")
                max_n = cur.fetchone()[0] or 0
                suggested_code = "ACC-" + str(max_n + 1).zfill(3)

            cur.execute("INSERT INTO chart_of_accounts (code, name, account_type, parent_id, level, is_active) VALUES (?, ?, ?, NULL, 1, 1)", (suggested_code, name, acc_type))
            account_id = cur.lastrowid

        cur.execute("INSERT INTO account_mapping (company_id, mapping_key, account_id, description) VALUES (?, ?, ?, ?)", (company_id, key, account_id, name))

    conn.commit()
    conn.close()
    print("✅ Default accounts & mapping ensured")
