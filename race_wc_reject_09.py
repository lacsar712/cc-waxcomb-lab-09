# -*- coding: utf-8 -*-
"""race_wc_reject_09 · 两路化验员同窗抢压退蜜封存的并发夹具。

用法：
  python race_wc_reject_09.py            # 自建临时库跑并发
  WAXCOMB_DATA=/path/to/data python ...   # 指定库（仍重算临时种子）

退蜜批 SH-勐腊-04：两路都必须见红，封存印零增。
合规批 SH-梅林01 草稿标签：只准一路成功，另一路即止，双印即判失败（exit 1）。
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))


def _bootstrap() -> str:
    data_dir = os.environ.get("RACE_WAXCOMB_DATA") or tempfile.mkdtemp(prefix="race_wc_09_")
    os.environ["WAXCOMB_DATA"] = data_dir
    from db import connect, now_iso  # noqa: PLC0415
    from seed import seed_data  # noqa: PLC0415

    seed_data()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO label_seal(label_no, fill_no, batch_code, status, note, actor, created_at, updated_at) "
            "VALUES ('LB-RACE','FL-01','WX-RACE','草稿','race','t',?,?)",
            (now_iso(), now_iso()),
        )
        conn.commit()
        clean_id = int(cur.lastrowid)
        reject_id = int(conn.execute(
            "SELECT ls.id FROM label_seal ls JOIN fill_batch fb ON fb.fill_no=ls.fill_no "
            "WHERE fb.shift_no='SH-勐腊-04' AND ls.status='草稿' ORDER BY ls.id LIMIT 1"
        ).fetchone()["id"])
    return reject_id, clean_id


def _race(call, item_id: int) -> list[object]:
    out: list[object] = []
    barrier = threading.Barrier(2)

    def worker() -> None:
        barrier.wait()
        try:
            out.append(call(item_id, "race-chemist"))
        except BaseException as exc:  # noqa: BLE001
            out.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(15)
    return out


def main() -> int:
    reject_id, clean_id = _bootstrap()
    from db import connect  # noqa: PLC0415
    from services import label_svc  # noqa: PLC0415

    failures: list[str] = []

    def sealed_count() -> int:
        with connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) c FROM label_seal WHERE status='已封存'"
            ).fetchone()["c"]

    before = sealed_count()
    rejected = _race(label_svc.seal_item, reject_id)
    if not all(isinstance(r, ValueError) and "退蜜" in str(r) for r in rejected):
        failures.append(f"退蜜批未做到双路见红：{rejected!r}")
    if label_svc.get_item(reject_id)["status"] != "草稿":
        failures.append("退蜜批标签被改离草稿态")
    if sealed_count() != before:
        failures.append("退蜜批封存印上涨（双印风险）")

    clean = _race(label_svc.seal_item, clean_id)
    ok = [r for r in clean if not isinstance(r, BaseException)]
    if len(ok) != 1:
        failures.append(f"合规批未做到单轨写入，成功路数={len(ok)}")
    if label_svc.get_item(clean_id)["status"] != "已封存":
        failures.append("合规批唯一胜路未落为已封存")
    with connect() as conn:
        seals = conn.execute(
            "SELECT COUNT(*) c FROM audit_log WHERE table_name='label_seal' AND row_id=? AND action='seal'",
            (clean_id,),
        ).fetchone()["c"]
    if seals != 1:
        failures.append(f"合规批封存印叠成 {seals} 道")

    if failures:
        print("race_wc_reject_09 失败：")
        for f in failures:
            print(" - " + f)
        return 1
    print("race_wc_reject_09 通过：退蜜双路见红、合规单轨写入、封存印不叠。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
