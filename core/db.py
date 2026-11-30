# -*- coding: utf-8 -*-
"""
Factory v3 — Database Connection
==================================
- get_conn() — الاتصال بالداتابيز
- init_db() — no-op (الداتابيز جاهزة 80 جدول)

Author: Factory v3 Team
Date: 2026-10-23
Version: 3.0
"""
import sqlite3
import os


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
LOGOS_DIR = os.path.join(ASSETS_DIR, "logos")
DB_PATH = os.path.join(BASE_DIR, "database", "factory.db")


def get_conn():
    """الاتصال بالداتابيز"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """
    no-op — الداتابيز جاهزة 80 جدول.

    الـ schema تم بناؤها عبر:
      - script/01_build_full_schema.py
      - script/02_seed_master_data.py

    أي تعديل على الـ schema يتم عبر سكريبت جديد في script/.
    """
    pass
