#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Factory v3 - نقطة الدخول الرئيسية
الإصدار: 9.1.1
آخر تحديث: 2026-11-01
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from modules.login import LoginWindow
    from core.logger import setup_logger
except ImportError as e:
    print(f"خطأ في استيراد الموديولات: {e}")
    print("تأكد من أنك في المجلد الرئيسي للمشروع")
    sys.exit(1)


def main():
    logger = setup_logger('factory_main', log_level='INFO')
    logger.info("بدء تشغيل Factory v3...")

    try:
        # يبدأ بشاشة تسجيل الدخول
        app = LoginWindow()
        app.mainloop()
        logger.info("تم إغلاق التطبيق بنجاح")
    except Exception as e:
        logger.error(f"خطأ في تشغيل التطبيق: {e}", exc_info=True)
        print(f"خطأ: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
