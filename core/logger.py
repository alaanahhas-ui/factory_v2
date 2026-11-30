#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Factory v3 - نظام التسجيل (Logging)
الإصدار: 9.1.0
آخر تحديث: 2026-11-01
"""

import logging
import logging.handlers
import os
from pathlib import Path
from datetime import datetime
import traceback


def setup_logger(name, log_level='INFO', log_file=None, error_log_file=None):
    """
    إعداد نظام التسجيل

    Args:
        name: اسم الـ logger
        log_level: مستوى التسجيل (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: ملف السجل الرئيسي
        error_log_file: ملف سجل الأخطاء

    Returns:
        logger object
    """
    try:
        from config import LOGGING, BASE_DIR
    except ImportError:
        # استخدام الإعدادات الافتراضية إذا لم يكن config.py متاحاً
        BASE_DIR = Path(__file__).parent.parent
        LOGGING = {
            'enabled': True,
            'level': 'INFO',
            'log_dir': BASE_DIR / 'logs',
            'log_file': 'app.log',
            'error_log_file': 'errors.log',
            'max_bytes': 10 * 1024 * 1024,
            'backup_count': 5,
        }

    if not LOGGING['enabled']:
        # إنشاء logger صامت إذا كان التسجيل معطلاً
        logger = logging.getLogger(name)
        logger.addHandler(logging.NullHandler())
        return logger

    # إنشاء مجلد السجلات
    log_dir = LOGGING['log_dir']
    log_dir.mkdir(parents=True, exist_ok=True)

    # تحديد أسماء الملفات
    if log_file is None:
        log_file = LOGGING['log_file']
    if error_log_file is None:
        error_log_file = LOGGING['error_log_file']

    # إنشاء logger
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # منع التكرار
    if logger.handlers:
        return logger

    # تنسيق السجلات
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Handler للملف الرئيسي (تدوير تلقائي)
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / log_file,
        maxBytes=LOGGING['max_bytes'],
        backupCount=LOGGING['backup_count'],
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # Handler للأخطاء فقط
    error_handler = logging.handlers.RotatingFileHandler(
        log_dir / error_log_file,
        maxBytes=LOGGING['max_bytes'],
        backupCount=LOGGING['backup_count'],
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    logger.addHandler(error_handler)

    # Handler للطباعة في الـ console
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger


def log_function_call(logger):
    """
    Decorator لتسجيل استدعاءات الدوال

    Args:
        logger: logger object
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            logger.debug(f"استدعاء الدالة: {func.__name__} مع args={args}, kwargs={kwargs}")
            try:
                result = func(*args, **kwargs)
                logger.debug(f"انتهت الدالة: {func.__name__} بنجاح")
                return result
            except Exception as e:
                logger.error(f"خطأ في الدالة {func.__name__}: {e}", exc_info=True)
                raise
        return wrapper
    return decorator


def log_error(logger, error_message, exc_info=False):
    """
    تسجيل خطأ مع تفاصيل كاملة

    Args:
        logger: logger object
        error_message: رسالة الخطأ
        exc_info: هل نُريد تفاصيل الاستثناء
    """
    logger.error(error_message, exc_info=exc_info)


def log_database_query(logger, query, params=None, execution_time=None):
    """
    تسجيل استعلام قاعدة البيانات

    Args:
        logger: logger object
        query: استعلام SQL
        params: المعاملات
        execution_time: وقت التنفيذ
    """
    message = f"SQL Query: {query}"
    if params:
        message += f" | Params: {params}"
    if execution_time:
        message += f" | Time: {execution_time:.3f}s"
    logger.debug(message)


def log_user_action(logger, user_id, action, details=None):
    """
    تسجيل إجراء المستخدم

    Args:
        logger: logger object
        user_id: معرف المستخدم
        action: الإجراء (create, update, delete, etc.)
        details: تفاصيل إضافية
    """
    message = f"User {user_id} performed action: {action}"
    if details:
        message += f" | Details: {details}"
    logger.info(message)


def log_system_event(logger, event_type, details=None):
    """
    تسجيل حدث النظام

    Args:
        logger: logger object
        event_type: نوع الحدث (startup, shutdown, backup, etc.)
        details: تفاصيل إضافية
    """
    message = f"System Event: {event_type}"
    if details:
        message += f" | Details: {details}"
    logger.info(message)


class PerformanceLogger:
    """Logger لتتبع الأداء"""

    def __init__(self, logger):
        self.logger = logger
        self.start_time = None

    def start(self):
        """بدء التوقيت"""
        self.start_time = datetime.now()
        self.logger.debug("بدء تتبع الأداء")

    def stop(self, operation_name):
        """
        إيقاف التوقيت وتسجيل النتيجة

        Args:
            operation_name: اسم العملية
        """
        if self.start_time is None:
            self.logger.warning("لم يتم بدء تتبع الأداء")
            return

        end_time = datetime.now()
        duration = (end_time - self.start_time).total_seconds()

        self.logger.info(f"العملية: {operation_name} | الوقت: {duration:.3f} ثانية")
        self.start_time = None

        return duration


def get_logger(name):
    """
    الحصول على logger جاهز

    Args:
        name: اسم الـ logger

    Returns:
        logger object
    """
    return setup_logger(name)


# إنشاء loggers شائعة الاستخدام
app_logger = setup_logger('factory_app')
db_logger = setup_logger('factory_db')
ui_logger = setup_logger('factory_ui')
accounting_logger = setup_logger('factory_accounting')
sales_logger = setup_logger('factory_sales')
purchases_logger = setup_logger('factory_purchases')
inventory_logger = setup_logger('factory_inventory')


if __name__ == "__main__":
    # اختبار نظام التسجيل
    logger = setup_logger('test_logger', log_level='DEBUG')

    logger.debug("هذا رسالة DEBUG")
    logger.info("هذا رسالة INFO")
    logger.warning("هذا رسالة WARNING")
    logger.error("هذا رسالة ERROR")
    logger.critical("هذا رسالة CRITICAL")

    # اختبار PerformanceLogger
    perf_logger = PerformanceLogger(logger)
    perf_logger.start()
    import time
    time.sleep(1)
    perf_logger.stop("عملية تجريبية")

    # اختبار log_function_call
    @log_function_call(logger)
    def test_function(x, y):
        return x + y

    result = test_function(5, 3)
    logger.info(f"النتيجة: {result}")

    print("تم اختبار نظام التسجيل بنجاح")
