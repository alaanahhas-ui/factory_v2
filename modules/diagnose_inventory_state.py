# -*- coding: utf-8 -*-
"""Diagnostic for Inventory state values + dropdown fields."""
import os, sys, glob, sqlite3
from datetime import datetime

BASE = r"D:\factory_v2"
DB_DIR = os.path.join(BASE, "database")

def find_db():
    cand = glob.glob(os.path.join(DB_DIR, "*.db"))
    cand.sort(key=os.path.getsize, reverse=True)
    return cand[0] if cand else None

def main():
    db = find_db()
    print(f"DB: {db}")
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    print("\n=== stock_pickings - states ===")
    cur.execute("""SELECT sp.state, COUNT(*) AS cnt
        FROM stock_pickings sp
        WHERE sp.is_deleted=0
        GROUP BY sp.state""")
    for r in cur.fetchall():
        print(f"  {r['state']}: {r['cnt']}")

    print("\n=== stock_picking_types - code_type ===")
    cur.execute("SELECT code_type, COUNT(*) AS cnt FROM stock_picking_types GROUP BY code_type")
    for r in cur.fetchall():
        print(f"  {r['code_type']}: {r['cnt']}")

    print("\n=== inventory_transactions - status (adjust) ===")
    cur.execute("""SELECT status, COUNT(*) AS cnt
        FROM inventory_transactions
        WHERE trans_type='adjust' AND is_deleted=0
        GROUP BY status""")
    for r in cur.fetchall():
        print(f"  {r['status']}: {r['cnt']}")

    print("\n=== stock_locations - usage ===")
    cur.execute("""SELECT COALESCE(usage, 'NULL') AS u, COUNT(*) AS cnt
        FROM stock_locations
        WHERE is_deleted=0
        GROUP BY usage""")
    for r in cur.fetchall():
        print(f"  {r['u']}: {r['cnt']}")

    print("\n=== stock_warehouse_orderpoints - route_type ===")
    cur.execute("""SELECT COALESCE(route_type, 'NULL') AS rt, COUNT(*) AS cnt
        FROM stock_warehouse_orderpoints
        WHERE is_deleted=0
        GROUP BY route_type""")
    for r in cur.fetchall():
        print(f"  {r['rt']}: {r['cnt']}")

    conn.close()

if __name__ == "__main__":
    main()