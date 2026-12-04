# -*- coding: utf-8 -*-
"""失败测丙（红）：同窗两化验员并发压封，只许单轨写入。

两路对同一裁片/标签同时压封：
- 退蜜批：两路都必须被拒，封存印不涨；
- 合规批：只准一路成功，另一路见「已封存」即止，不得叠成双印。
"""
from __future__ import annotations

import threading

import pytest

from db import connect
from services import label_svc

REJECT_SHIFT = "SH-勐腊-04"


def _draft_label(shift_no: str) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT ls.id FROM label_seal ls "
            "JOIN fill_batch fb ON fb.fill_no = ls.fill_no "
            "WHERE fb.shift_no=? AND ls.status='草稿' ORDER BY ls.id LIMIT 1",
            (shift_no,),
        ).fetchone()
    assert row, f"缺少 {shift_no} 的草稿标签"
    return int(row["id"])


def _sealed_count() -> int:
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) c FROM label_seal WHERE status='已封存'"
        ).fetchone()["c"]


def _run_concurrent(target, *args):
    results: list[Exception | dict] = []
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait()
        try:
            results.append(target(*args))
        except BaseException as exc:  # noqa: BLE001 - 测试需采集双路异常
            results.append(exc)

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start(); t2.start()
    t1.join(10); t2.join(10)
    assert len(results) == 2, "两路均须返回，不得挂死"
    return results


def test_two_chemists_race_rejected_batch_both_red(wax_db):
    item_id = _draft_label(REJECT_SHIFT)
    before = _sealed_count()

    results = _run_concurrent(label_svc.seal_item, item_id, "lab-chemist-双窗")

    assert all(isinstance(r, ValueError) for r in results), "退蜜批两路都必须被拒"
    assert all("退蜜" in str(r) for r in results)
    assert label_svc.get_item(item_id)["status"] == "草稿"
    assert _sealed_count() == before


def test_two_chemists_race_clean_batch_single_writer(wax_db):
    # 合规班次 SH-梅林01 上新开一张草稿标签，双路抢封
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO label_seal(label_no, fill_no, batch_code, status, note, actor, created_at, updated_at) "
            "VALUES ('LB-RJC','FL-01','WX-RJC','草稿','race','t',?,?)",
            (__import__("db").now_iso(), __import__("db").now_iso()),
        )
        conn.commit()
        item_id = int(cur.lastrowid)

    results = _run_concurrent(label_svc.seal_item, item_id, "lab-chemist-双窗")

    oks = [r for r in results if not isinstance(r, BaseException)]
    errs = [r for r in results if isinstance(r, BaseException)]
    assert len(oks) == 1, f"只许单轨写入，实际成功 {len(oks)} 路"
    assert len(errs) == 1
    assert label_svc.get_item(item_id)["status"] == "已封存"

    with connect() as conn:
        audit_rows = conn.execute(
            "SELECT COUNT(*) c FROM audit_log WHERE table_name='label_seal' AND row_id=? AND action='seal'",
            (item_id,),
        ).fetchone()["c"]
    assert audit_rows == 1, "封存印不得叠成双"
