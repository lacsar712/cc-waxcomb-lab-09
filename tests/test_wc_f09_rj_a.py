# -*- coding: utf-8 -*-
"""失败测甲（红）：退蜜色谱裁片不得被烙成已封存，封存行零增。

SH-勐腊-04 色谱裁片已裁退蜜（adulteration_screen.status='退蜜'）。
无论走封签写口还是旧的状态更新口，标签激光台都必须停在草稿，
且 label_seal 的已封存行数不得上涨。
"""
from __future__ import annotations

import pytest

from db import connect
from services import label_svc

SHIFT = "SH-勐腊-04"


def _draft_label_id() -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM label_seal WHERE status='草稿' "
            "AND fill_no IN (SELECT fill_no FROM fill_batch WHERE shift_no=?) "
            "ORDER BY id LIMIT 1",
            (SHIFT,),
        ).fetchone()
    assert row, "种子应含 SH-勐腊-04 的草稿标签"
    return int(row["id"])


def _sealed_count() -> int:
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) c FROM label_seal WHERE status='已封存'"
        ).fetchone()["c"]


def test_reject_shift_seal_write_blocked(wax_db):
    item_id = _draft_label_id()
    before = _sealed_count()

    with pytest.raises(ValueError) as ei:
        label_svc.seal_item(item_id, "lab-chemist-甲")
    assert "退蜜" in str(ei.value)

    # 旧状态口同样不许把退蜜批烙成已封存（单轨写口，旁路也要红）
    with pytest.raises(ValueError) as ei:
        label_svc.update_status(item_id, "已封存", "lab-chemist-甲")
    assert "退蜜" in str(ei.value)

    item = label_svc.get_item(item_id)
    assert item["status"] == "草稿"
    assert _sealed_count() == before  # 退蜜态下封存行零增、封存印不涨


def test_reject_reason_carries_chromatography_ref(wax_db):
    """拒因须引用退蜜色谱裁片，而非泛指未清/可疑。"""
    from services import hive_gate

    decision = hive_gate.seal_decision(SHIFT)
    assert decision["allowed"] is False
    assert decision["reason_code"] == "reject_adulteration"
    assert decision["adulteration"]["status"] == "退蜜"
    assert decision["adulteration"]["screen_no"]
