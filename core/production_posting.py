# -*- coding: utf-8 -*-
"""
Factory v3 — Production Posting (Odoo-style) v2
================================================
يستبدل منطق ترحيل الصرف والاستلام القديم في accounting_engine.

أهم الفروق عن النسخة القديمة:
  1. لا قيد مكرر: apply_stock_move يُستدعى بـ create_je=False (القيد يُنشأ هنا مرة واحدة).
  2. تحديث production_order_lines.quantity_issued / quantity_consumed.
  3. الصرف يوزَّع على كل المخازن غير صالة الإنتاج (مش أول مخزن بس).
  4. تكلفة الصرف من متوسط طبقات التقييم الحالي (مش من تكلفة الـ BOM القديمة).
  5. تكلفة المنتج التام = التكلفة الفعلية (خامات مصروفة + عمالة + overhead)،
     موزعة بالتناسب على الاستلامات الجزئية، والأخير يقفل الفرق.
  6. استهلاك المكونات من صالة الإنتاج عند الاستلام (الصالة بتفضى).
  7. لا fallback صامت من WIP إلى Inventory (كان بيعمل قيد Dr=Cr نفس الحساب).
"""
from core.db import get_conn

EPS = 0.01


def _validate_quality_quantities(receipt_qty, passed_qty, failed_qty):
    if passed_qty < -EPS or failed_qty < -EPS:
        raise ValueError("Quality quantities cannot be negative")
    total = passed_qty + failed_qty
    if abs(total - receipt_qty) > EPS:
        raise ValueError(
            f"Quality quantities ({total:.2f}) must equal receipt quantity "
            f"({receipt_qty:.2f})"
        )


def _validate_production_serials(cur, company_id, receipt_id, item_id,
                                 warehouse_id, passed_qty):
    cur.execute("""
        SELECT has_serial FROM items
        WHERE id=? AND company_id=?
    """, (item_id, company_id))
    item = cur.fetchone()
    if not item or not item["has_serial"]:
        return []
    rounded_qty = round(passed_qty)
    if abs(passed_qty - rounded_qty) > EPS:
        raise ValueError("Serialized finished quantity must be a whole number")

    cur.execute("""
        SELECT id, serial_no, warehouse_id
        FROM item_serials
        WHERE company_id=? AND item_id=? AND production_receipt_id=?
          AND status='reserved' AND COALESCE(is_deleted,0)=0
        ORDER BY id
    """, (company_id, item_id, receipt_id))
    serials = cur.fetchall()
    if len(serials) != int(rounded_qty):
        raise ValueError(
            f"Production receipt requires {int(rounded_qty)} reserved serials; "
            f"found {len(serials)}"
        )
    wrong_warehouse = [
        row["serial_no"] for row in serials
        if row["warehouse_id"] != warehouse_id
    ]
    if wrong_warehouse:
        raise ValueError(
            "Production serial warehouse does not match the finished-goods "
            f"warehouse: {', '.join(wrong_warehouse)}"
        )
    return serials


def _d(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0


def _cols(cur, table):
    cur.execute(f"PRAGMA table_info({table})")
    return {r[1] for r in cur.fetchall()}


def _unit_cost(cur, company_id, item_id, fallback=0.0):
    """متوسط تكلفة الطبقات المتبقية، وإلا fallback، وإلا items.cost."""
    try:
        cur.execute("""
            SELECT COALESCE(SUM(remaining_qty),0) AS q,
                   COALESCE(SUM(remaining_value),0) AS v
            FROM stock_valuation_layer
            WHERE company_id=? AND item_id=? AND remaining_qty > 0
        """, (company_id, item_id))
        r = cur.fetchone()
        if r and _d(r["q"]) > EPS and _d(r["v"]) > 0:
            return _d(r["v"]) / _d(r["q"])
    except Exception:
        pass
    if _d(fallback) > 0:
        return _d(fallback)
    cur.execute("SELECT cost FROM items WHERE id=?", (item_id,))
    r = cur.fetchone()
    return _d(r["cost"]) if r else 0.0


def _accounts(company_id):
    from core.accounting_engine import get_mapping
    wip = get_mapping("wip_account", company_id)
    inv = get_mapping("inventory_account", company_id)
    if not wip or not inv:
        raise Exception("حسابات WIP / المخزون غير معرّفة في account_mapping")
    if wip == inv:
        raise Exception("حساب WIP هو نفس حساب المخزون — عرّف حساب WIP مستقل")
    return wip, inv


# ─────────────────────────────────────────────────────────────
# صرف المكونات
# ─────────────────────────────────────────────────────────────
def post_component_issue(issue_id, company_id=1, allow_over_issue=False):
    from core.stock_engine import apply_stock_move
    from core.accounting_engine import post_entry

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT ci.*, po.id AS po_id, po.order_no,
                   po.status AS po_status,
                   po.production_floor_id AS po_floor_id
            FROM production_component_issues ci
            JOIN production_orders po ON ci.order_id = po.id
            WHERE ci.id=? AND ci.company_id=? AND ci.is_deleted=0
        """, (issue_id, company_id))
        issue = cur.fetchone()
        if not issue:
            raise Exception(f"إذن الصرف غير موجود (ID={issue_id})")
        if issue["status"] == "posted":
            raise Exception("إذن الصرف مرحّل بالفعل")
        if issue["status"] == "cancelled":
            raise Exception("لا يمكن ترحيل إذن صرف ملغى")
        if issue["po_status"] in ("completed", "cancelled"):
            raise Exception("أمر الإنتاج مغلق — لا يمكن الصرف عليه")
        if issue["po_status"] == "draft":
            raise Exception("أكّد أمر الإنتاج أولاً قبل الصرف")

        floor_id = issue["warehouse_id"] or issue["po_floor_id"]
        if not floor_id:
            raise Exception("إذن الصرف بدون صالة إنتاج")

        cur.execute("""
            SELECT id, component_id, quantity, unit_cost
            FROM production_component_issue_lines WHERE issue_id=?
        """, (issue_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور في إذن الصرف")

        wip_acc, inv_acc = _accounts(company_id)
        total_cost = 0.0

        for l in lines:
            qty = _d(l["quantity"])
            if qty <= 0:
                continue
            comp = l["component_id"]

            cur.execute("SELECT name FROM items WHERE id=?", (comp,))
            r = cur.fetchone()
            comp_name = r["name"] if r else str(comp)

            # --- الحد المسموح (المطلوب - المصروف) ---
            cur.execute("""
                SELECT id, quantity_required, quantity_issued
                FROM production_order_lines
                WHERE order_id=? AND component_id=? ORDER BY id
            """, (issue["po_id"], comp))
            pol_rows = cur.fetchall()
            if pol_rows:
                remaining = sum(_d(p["quantity_required"]) - _d(p["quantity_issued"])
                                for p in pol_rows)
                if qty > remaining + EPS and not allow_over_issue:
                    raise Exception(
                        f"صرف زائد عن المطلوب للمكوّن {comp_name}: "
                        f"المتبقي={remaining:.2f}, المطلوب صرفه={qty:.2f}")
            elif not allow_over_issue:
                raise Exception(f"المكوّن {comp_name} ليس ضمن أمر الإنتاج")

            # --- التكلفة الحالية ---
            uc = _unit_cost(cur, company_id, comp, l["unit_cost"])

            # --- توزيع على المخازن غير صالة الإنتاج ---
            cur.execute("""
                SELECT ws.warehouse_id, ws.quantity
                FROM warehouse_stock ws
                JOIN warehouses w ON w.id = ws.warehouse_id
                WHERE ws.company_id=? AND ws.item_id=? AND ws.quantity > 0.0001
                  AND ws.warehouse_id != ?
                  AND (w.warehouse_type IS NULL OR w.warehouse_type != 'production_floor')
                ORDER BY CASE WHEN w.warehouse_type='main' THEN 0 ELSE 1 END,
                         ws.warehouse_id
            """, (company_id, comp, floor_id))
            left = qty
            line_total_cost = 0.0
            for src in cur.fetchall():
                if left <= EPS:
                    break
                take = min(left, _d(src["quantity"]))
                if take <= 0:
                    continue
                allocated_cost = apply_stock_move(
                    company_id=company_id, item_id=comp,
                    source_warehouse_id=src["warehouse_id"],
                    dest_warehouse_id=floor_id,
                    quantity=take, unit_cost=uc, move_type="transfer",
                    reference_type="production_issue",
                    reference_id=issue_id, reference_no=issue["issue_no"],
                    move_date=issue["issue_date"],
                    notes=f"صرف خامات: {comp_name} - {issue['order_no']}",
                    conn=conn, create_je=False, allow_overstock=allow_over_issue,
                )
                line_total_cost += _d(allocated_cost)
                left -= take
            if left > EPS:
                raise Exception(
                    f"الرصيد غير كافٍ للمكوّن {comp_name} (ناقص {left:.2f})")

            actual_unit_cost = line_total_cost / qty
            total_cost += line_total_cost
            cur.execute("""
                UPDATE production_component_issue_lines
                SET unit_cost=?, total_cost=? WHERE id=?
            """, (actual_unit_cost, line_total_cost, l["id"]))

            # --- تحديث quantity_issued على سطور الأمر ---
            rest = qty
            for i, p in enumerate(pol_rows):
                if rest <= EPS:
                    break
                room = _d(p["quantity_required"]) - _d(p["quantity_issued"])
                add = rest if i == len(pol_rows) - 1 else min(rest, max(room, 0))
                if add > 0:
                    cur.execute("""
                        UPDATE production_order_lines
                        SET quantity_issued = COALESCE(quantity_issued,0) + ?
                        WHERE id=?
                    """, (add, p["id"]))
                    rest -= add

        if total_cost > EPS:
            post_entry(
                company_id=company_id,
                description=f"صرف خامات إنتاج {issue['order_no']}",
                lines=[
                    {"account_id": wip_acc, "debit": total_cost, "credit": 0,
                     "description": "إنتاج تحت التشغيل"},
                    {"account_id": inv_acc, "debit": 0, "credit": total_cost,
                     "description": "صرف مخزون"},
                ],
                source_type="production_issue", source_id=issue_id,
                entry_date=issue["issue_date"], conn=conn,
            )

        cur.execute("""UPDATE production_component_issues
                       SET status='posted', total_cost=? WHERE id=?""",
                    (total_cost, issue_id))
        cur.execute("""UPDATE production_orders SET status='in_progress'
                       WHERE id=? AND status IN ('draft','confirmed')""",
                    (issue["po_id"],))
        if "actual_start_date" in _cols(cur, "production_orders"):
            cur.execute("""UPDATE production_orders
                           SET actual_start_date = COALESCE(actual_start_date, ?)
                           WHERE id=?""", (issue["issue_date"], issue["po_id"]))
        # fix09e: record lot/serial consumption
        try:
            from modules.production_lot_serial import record_lot_consumption
            for l in lines:
                _lsid = None
                try:
                    _lsid = l["lot_serial_id"]
                except (KeyError, IndexError):
                    _lsid = None
                if _lsid:
                    record_lot_consumption(
                        company_id=company_id, order_id=issue["po_id"],
                        issue_id=issue_id, issue_line_id=l["id"],
                        lot_serial_id=_lsid, item_id=l["component_id"],
                        quantity=_d(l["quantity"]), conn=conn)
        except Exception:
            import traceback; traceback.print_exc()

        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ─────────────────────────────────────────────────────────────
# استلام المنتج التام
# ─────────────────────────────────────────────────────────────
def post_finish_receipt(receipt_id, company_id=1, require_issue=True):
    from core.stock_engine import apply_stock_move
    from core.accounting_engine import post_entry

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT fr.*, po.id AS po_id, po.order_no, po.status AS po_status,
                   po.quantity AS po_qty,
                   po.warehouse_id AS po_warehouse_id,
                   po.production_floor_id AS po_floor_id,
                   COALESCE(po.qty_produced,0) AS po_produced,
                   COALESCE(po.labor_cost,0) AS po_labor,
                   COALESCE(po.overhead_cost,0) AS po_overhead
            FROM production_finish_receipts fr
            JOIN production_orders po ON fr.order_id = po.id
            WHERE fr.id=? AND fr.company_id=? AND fr.is_deleted=0
        """, (receipt_id, company_id))
        rc = cur.fetchone()
        if not rc:
            raise Exception(f"إيصال الاستلام غير موجود (ID={receipt_id})")
        if rc["status"] == "posted":
            raise Exception("إيصال الاستلام مرحّل بالفعل")
        if rc["status"] == "cancelled":
            raise Exception("لا يمكن ترحيل إيصال ملغى")
        if rc["po_status"] in ("completed", "cancelled", "draft"):
            raise Exception("حالة أمر الإنتاج لا تسمح بالاستلام")

        qty = _d(rc["quantity"])
        if qty <= 0:
            raise Exception("الكمية غير صحيحة")
        po_qty = _d(rc["po_qty"])
        produced_before = _d(rc["po_produced"])
        if qty > po_qty - produced_before + 0.001:
            raise Exception(
                f"الكمية ({qty:.2f}) أكبر من المتبقي ({po_qty - produced_before:.2f})")

        wh_id = rc["warehouse_id"] or rc["po_warehouse_id"]
        if not wh_id:
            raise Exception("إيصال الاستلام بدون مخزن مستلم")
        wip_acc, inv_acc = _accounts(company_id)

        cur.execute("""
            SELECT COUNT(*) AS check_count,
                   COALESCE(SUM(qty_passed), 0) AS passed,
                   COALESCE(SUM(qty_failed), 0) AS failed
            FROM production_quality_checks
            WHERE receipt_id=? AND company_id=? AND COALESCE(is_deleted,0)=0
        """, (receipt_id, company_id))
        qc_result = cur.fetchone()
        if not qc_result or not qc_result["check_count"]:
            qty_passed, qty_failed = qty, 0.0
        else:
            qty_passed = _d(qc_result["passed"])
            qty_failed = _d(qc_result["failed"])
            _validate_quality_quantities(qty, qty_passed, qty_failed)

        serials_to_activate = _validate_production_serials(
            cur, company_id, receipt_id, rc["product_id"], wh_id, qty_passed)

        # --- التكلفة الفعلية الكلية للأمر ---
        cur.execute("""
            SELECT COALESCE(SUM(total_cost),0) AS m
            FROM production_component_issues
            WHERE order_id=? AND status='posted' AND is_deleted=0
        """, (rc["po_id"],))
        material = _d(cur.fetchone()["m"])
        if require_issue and material <= EPS:
            raise Exception("لا يوجد صرف خامات مرحّل على هذا الأمر")
        total_wip = material + _d(rc["po_labor"]) + _d(rc["po_overhead"])

        cur.execute("""
            SELECT COALESCE(SUM(total_cost),0) AS c
            FROM production_finish_receipts
            WHERE order_id=? AND status='posted' AND is_deleted=0 AND id != ?
        """, (rc["po_id"], receipt_id))
        already = _d(cur.fetchone()["c"])

        produced_after = produced_before + qty
        completes = produced_after >= po_qty - EPS
        target = total_wip if completes else (
            total_wip * produced_after / po_qty if po_qty > 0 else 0.0)
        this_cost = max(target - already, 0.0)
        unit_cost = this_cost / qty

        # --- استهلاك المكونات من صالة الإنتاج ---
        floor_id = rc["po_floor_id"]
        if floor_id:
            cur.execute("""
                SELECT id, component_id, quantity_required,
                       COALESCE(quantity_issued,0) AS qi,
                       COALESCE(quantity_consumed,0) AS qc, unit_cost
                FROM production_order_lines WHERE order_id=?
            """, (rc["po_id"],))
            for p in cur.fetchall():
                issued_left = _d(p["qi"]) - _d(p["qc"])
                if issued_left <= EPS:
                    continue
                want = issued_left if completes else min(
                    issued_left, _d(p["quantity_required"]) * qty / po_qty)
                cur.execute("""SELECT COALESCE(quantity,0) AS q FROM warehouse_stock
                               WHERE company_id=? AND warehouse_id=? AND item_id=?""",
                            (company_id, floor_id, p["component_id"]))
                r = cur.fetchone()
                take = min(want, _d(r["q"]) if r else 0.0)
                if take <= EPS:
                    continue
                apply_stock_move(
                    company_id=company_id, item_id=p["component_id"],
                    source_warehouse_id=floor_id, dest_warehouse_id=None,
                    quantity=take, unit_cost=_d(p["unit_cost"]),
                    move_type="out", reference_type="production_consume",
                    reference_id=receipt_id, reference_no=rc["receipt_no"],
                    move_date=rc["receipt_date"],
                    notes=f"استهلاك إنتاج - {rc['order_no']}",
                    conn=conn, create_je=False,   # القيد تم عند الصرف (WIP)
                )
                cur.execute("""UPDATE production_order_lines
                               SET quantity_consumed = COALESCE(quantity_consumed,0)+?
                               WHERE id=?""", (take, p["id"]))

        # --- دخول المنتج التام الناجح في مخزن المنتج التام ---
        if qty_passed > EPS:
            apply_stock_move(
                company_id=company_id, item_id=rc["product_id"],
                source_warehouse_id=None, dest_warehouse_id=wh_id,
                quantity=qty_passed, unit_cost=unit_cost, move_type="in",
                reference_type="production_finish",
                reference_id=receipt_id, reference_no=rc["receipt_no"],
                move_date=rc["receipt_date"],
                notes=f"استلام إنتاج (ناجح) - {rc['order_no']}",
                conn=conn, create_je=False,
            )
        for serial in serials_to_activate:
            cur.execute("""
                UPDATE item_serials
                SET status='in_stock', unit_cost=?
                WHERE id=? AND company_id=? AND item_id=?
                  AND production_receipt_id=?
                  AND warehouse_id=? AND status='reserved'
            """, (
                unit_cost, serial["id"], company_id, rc["product_id"],
                receipt_id, wh_id,
            ))
            if cur.rowcount != 1:
                raise RuntimeError(
                    f"Failed to activate production serial "
                    f"'{serial['serial_no']}'"
                )
        
        # --- دخول المنتج المرفوض في مخزن المرفوضات ---
        if qty_failed > EPS:
            # البحث عن مخزن مرفوضات
            cur.execute("""
                SELECT id FROM warehouses
                WHERE company_id=? AND is_deleted=0 AND is_active=1
                AND warehouse_type='rejection'
                LIMIT 1
            """, (company_id,))
            rej_wh = cur.fetchone()
            if not rej_wh:
                # إذا لم يوجد مخزن مرفوضات، نستخدم نفس المخزن مع ملاحظة
                rej_wh_id = wh_id
                notes_rej = f"استلام إنتاج (مرفوض - يُنصح بإنشاء مخزن مرفوضات) - {rc['order_no']}"
            else:
                rej_wh_id = rej_wh["id"]
                notes_rej = f"استلام إنتاج (مرفوض) - {rc['order_no']}"
            
            apply_stock_move(
                company_id=company_id, item_id=rc["product_id"],
                source_warehouse_id=None, dest_warehouse_id=rej_wh_id,
                quantity=qty_failed, unit_cost=unit_cost, move_type="in",
                reference_type="production_finish",
                reference_id=receipt_id, reference_no=rc["receipt_no"],
                move_date=rc["receipt_date"],
                notes=notes_rej,
                conn=conn, create_je=False,
            )

        if this_cost > EPS:
            post_entry(
                company_id=company_id,
                description=f"استلام إنتاج {rc['order_no']}",
                lines=[
                    {"account_id": inv_acc, "debit": this_cost, "credit": 0,
                     "description": "مخزون منتج تام"},
                    {"account_id": wip_acc, "debit": 0, "credit": this_cost,
                     "description": "إغلاق إنتاج تحت التشغيل"},
                ],
                source_type="production_finish", source_id=receipt_id,
                entry_date=rc["receipt_date"], conn=conn,
            )

        # fix09: record lot/serial output
        try:
            from modules.production_lot_serial import record_lot_output
            cur.execute("""
                SELECT id, product_id, quantity, lot_serial_id
                FROM production_finish_receipt_lines
                WHERE receipt_id=?
            """, (receipt_id,))
            for _l in cur.fetchall():
                try:
                    _lsid = _l["lot_serial_id"]
                except (KeyError, IndexError):
                    _lsid = None
                if _lsid:
                    record_lot_output(
                        company_id=company_id, order_id=rc["po_id"],
                        receipt_id=receipt_id, receipt_line_id=_l["id"],
                        lot_serial_id=_lsid, item_id=_l["product_id"],
                        quantity=_d(_l["quantity"]), conn=conn)
                    cur.execute("""
                        UPDATE stock_lot_serials
                        SET state='available', remaining_qty=?,                            updated_at=CURRENT_TIMESTAMP
                        WHERE id=?
                    """, (_d(_l["quantity"]), _lsid))
        except Exception:
            import traceback; traceback.print_exc()
        
        cur.execute("""UPDATE production_finish_receipt_lines
        SET unit_cost=?, total_cost=? WHERE receipt_id=?""",
        (unit_cost, this_cost, receipt_id))
        cur.execute("""UPDATE production_finish_receipts
                       SET status='posted', total_cost=? WHERE id=?""",
                    (this_cost, receipt_id))

        cur.execute("""UPDATE production_orders
                       SET qty_produced = COALESCE(qty_produced,0) + ?
                       WHERE id=?""", (qty, rc["po_id"]))
        if completes:
            cur.execute("UPDATE production_orders SET status='completed' WHERE id=?",
                        (rc["po_id"],))
            if "actual_end_date" in _cols(cur, "production_orders"):
                cur.execute("""UPDATE production_orders SET actual_end_date=?
                               WHERE id=?""", (rc["receipt_date"], rc["po_id"]))
        # fix11: receive byproducts
        try:
            from modules.production_byproducts import receive_byproducts
            _bp_count = receive_byproducts(receipt_id, company_id, conn=conn)
        except Exception:
            import traceback; traceback.print_exc()

        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
