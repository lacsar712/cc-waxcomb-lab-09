# -*- coding: utf-8 -*-
"""蜂巢脾蜜检台 · 标签封存（养蜂主链，非渥堆/色牢度/冷链同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM label_seal ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    items = [dict(r) for r in rows]
    _attach_seal_flags(items)
    return items


def _attach_seal_flags(items: list[dict[str, Any]]) -> None:
    """列表拒因角标：封存闸口红因随标签行带出（只读拼装，不改写口）。"""
    if not items:
        return
    from services import hive_gate

    shifts: dict[str, str] = {}
    with connect() as conn:
        for r in conn.execute(
            "SELECT fill_no, shift_no FROM fill_batch"
        ).fetchall():
            shifts[r["fill_no"]] = r["shift_no"]
    cache: dict[str, dict[str, Any]] = {}
    for item in items:
        shift_no = shifts.get(str(item.get("fill_no") or ""))
        if not shift_no:
            continue
        if shift_no not in cache:
            cache[shift_no] = hive_gate.seal_decision(shift_no)
        d = cache[shift_no]
        item["shift_no"] = shift_no
        item["seal_allowed"] = d["allowed"]
        item["seal_reason_code"] = d["reason_code"]
        item["seal_reason_zh"] = d["reason_zh"]


def sealable_screen_shifts() -> list[str]:
    """激光册只读非退蜜色谱裁片集合（退蜜裁片键捺不进激光栏）。"""
    from services import adulteration_svc

    rejected = adulteration_svc.rejected_shift_set()
    with connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT shift_no FROM adulteration_screen"
        ).fetchall()
    return sorted(r["shift_no"] for r in rows if r["shift_no"] not in rejected)


def seal_item(item_id: int, actor: str) -> dict[str, Any]:
    """压封签单轨写口：先见红（退蜜/未清/折射空白）才停，事务内复核。

    BEGIN IMMEDIATE 取写锁，条件 UPDATE 兜底同窗并发，双印不可能落库。
    """
    from services.policy import can_seal_label, transition_note, validate_status

    validate_status("label_seal", "已封存")
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM label_seal WHERE id=?", (item_id,)
        ).fetchone()
        if not row:
            conn.rollback()
            raise ValueError("记录不存在")
        old = dict(row)
        if old.get("status") == "已封存":
            conn.rollback()
            raise ValueError("已封存禁回改草稿标签")

        fill = conn.execute(
            "SELECT * FROM fill_batch WHERE fill_no=? ORDER BY id DESC LIMIT 1",
            (old["fill_no"],),
        ).fetchone()
        adul = None
        if fill:
            adul = conn.execute(
                "SELECT * FROM adulteration_screen WHERE shift_no=? ORDER BY id DESC LIMIT 1",
                (fill["shift_no"],),
            ).fetchone()
        fill_status = fill["status"] if fill else None
        adul_status = adul["status"] if adul else None

        ok, msg = can_seal_label(fill_status, adul_status, old.get("status"))
        if not ok:
            conn.rollback()
            raise ValueError(msg)

        cur = conn.execute(
            "UPDATE label_seal SET status='已封存', updated_at=? "
            "WHERE id=? AND status != '已封存'",
            (now_iso(), item_id),
        )
        if cur.rowcount != 1:
            conn.rollback()
            raise ValueError("封存写入冲突：同窗已先封，单轨只许一次")
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (
                "label_seal",
                item_id,
                "seal",
                transition_note("label_seal", str(old.get("status")), "已封存"),
                actor or "system",
                now_iso(),
            ),
        )
        conn.commit()
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM label_seal WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '草稿')
    data.setdefault("note", '')
    data.setdefault("actor", 'system')
    if data.get("label_no") in (None, ""):
        raise ValueError("label_no不能为空")
    if data.get("fill_no") in (None, ""):
        raise ValueError("fill_no不能为空")
    if data.get("batch_code") in (None, ""):
        raise ValueError("batch_code不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")


    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    if 'actor' in ['label_no', 'fill_no', 'batch_code', 'status', 'note', 'actor', 'created_at', 'updated_at']:
        data["actor"] = actor or data.get("actor") or "system"
    cols = ['label_no', 'fill_no', 'batch_code', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO label_seal (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("label_seal", item_id, "create", "标签封存写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("label_seal", status)
    if status == "已封存":
        # 封存只走单轨写口，旧状态口不得绕过退蜜色谱闸与并发锁
        return seal_item(item_id, actor)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    if old.get("status") == "已封存":
        raise ValueError("已封存禁回改草稿标签")
    with connect() as conn:
        conn.execute(
            "UPDATE label_seal SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("label_seal", item_id, "status", transition_note("label_seal", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "标签封存", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "label_svc.py",
        "title": "标签封存",
        "table": "label_seal",
        "summary": summarize(),
        "note": "标签封存写口只服务本工序；下游可读须走 hive_gate 联读。",
    }


def harvest_snapshot(shift_no: str) -> dict[str, Any]:
    with connect() as conn:
        shift = conn.execute("SELECT * FROM harvest_shift WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        hive = None
        if shift:
            hive = conn.execute("SELECT * FROM hive_registry WHERE hive_no=? ORDER BY id DESC LIMIT 1", (shift["hive_no"],)).fetchone()
        comb = conn.execute("SELECT * FROM comb_sample WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        extract = conn.execute("SELECT * FROM extract_batch WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        moisture = conn.execute("SELECT * FROM moisture_refract WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        adul = conn.execute("SELECT * FROM adulteration_screen WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        fill = conn.execute("SELECT * FROM fill_batch WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        label = None
        if fill:
            label = conn.execute("SELECT * FROM label_seal WHERE fill_no=? ORDER BY id DESC LIMIT 1", (fill["fill_no"],)).fetchone()
    return {
        "shift_no": shift_no,
        "hive": dict(hive) if hive else None,
        "shift": dict(shift) if shift else None,
        "comb": dict(comb) if comb else None,
        "extract": dict(extract) if extract else None,
        "moisture": dict(moisture) if moisture else None,
        "adulteration": dict(adul) if adul else None,
        "fill": dict(fill) if fill else None,
        "label": dict(label) if label else None,
    }


def wax_check_01() -> str:
    """蜂场值班核对 1：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对1 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_02() -> str:
    """蜂场值班核对 2：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对2 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_03() -> str:
    """蜂场值班核对 3：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对3 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_04() -> str:
    """蜂场值班核对 4：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对4 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_05() -> str:
    """蜂场值班核对 5：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对5 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_06() -> str:
    """蜂场值班核对 6：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对6 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_07() -> str:
    """蜂场值班核对 7：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对7 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_08() -> str:
    """蜂场值班核对 8：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对8 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_09() -> str:
    """蜂场值班核对 9：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对9 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_10() -> str:
    """蜂场值班核对 10：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对10 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_11() -> str:
    """蜂场值班核对 11：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对11 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_12() -> str:
    """蜂场值班核对 12：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对12 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_13() -> str:
    """蜂场值班核对 13：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对13 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_14() -> str:
    """蜂场值班核对 14：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对14 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_15() -> str:
    """蜂场值班核对 15：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对15 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_16() -> str:
    """蜂场值班核对 16：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对16 total=' + str(s['total']) + ' by=' + str(s['by_status'])


def wax_bundle() -> list[str]:
    return [fn() for fn in [wax_check_01, wax_check_02, wax_check_03, wax_check_04, wax_check_05, wax_check_06, wax_check_07, wax_check_08, wax_check_09, wax_check_10, wax_check_11, wax_check_12, wax_check_13, wax_check_14, wax_check_15, wax_check_16]]
