# -*- coding: utf-8 -*-
"""失败测乙（红）：齐套灯不得把退蜜色谱涂成可压封绿。

闸口专拦退蜜色谱禁封标签，须与「未清可疑」「折射空白」开筛区分，
三种拒因各有独立 reason_code，不许混成一盏灯。
假绿分属 label_svc、adulteration_svc、hive_gate 三处，逐处见红。
"""
from __future__ import annotations

from services import adulteration_svc, hive_gate, label_svc, moisture_svc

REJECT_SHIFT = "SH-勐腊-04"


def test_rejected_chromatography_lamp_is_red(wax_db):
    decision = hive_gate.seal_decision(REJECT_SHIFT)
    assert decision["allowed"] is False
    assert decision["reason_code"] == "reject_adulteration"
    assert "退蜜" in decision["reason_zh"]

    snap = hive_gate.snapshot(REJECT_SHIFT)
    seal_check = next(c for c in snap["readiness"]["checks"] if c["code"] == "seal_label")
    assert seal_check["ok"] is False
    assert "退蜜" in seal_check["detail"]


def test_rejected_distinct_from_uncleared_and_blank_refract(wax_db):
    # 未清可疑：水分已测、色谱未清，拒因不得冒用退蜜码
    moisture_svc.create_item(
        {"refract_no": "MR-RJB-1", "shift_no": "SH-RJB-未清", "brix": 18.0, "status": "已测"},
        "lab-chemist-乙",
    )
    adulteration_svc.create_item(
        {"screen_no": "AD-RJB-1", "shift_no": "SH-RJB-未清", "flag": "待查", "status": "可疑"},
        "lab-chemist-乙",
    )
    uncleared = hive_gate.seal_decision("SH-RJB-未清")
    assert uncleared["allowed"] is False
    assert uncleared["reason_code"] == "screen_uncleared"
    assert uncleared["reason_code"] != "reject_adulteration"

    # 折射空白：无水分折射记录，另立拒因
    blank = hive_gate.seal_decision("SH-RJB-空白")
    assert blank["allowed"] is False
    assert blank["reason_code"] == "refract_blank"
    assert blank["reason_code"] not in ("reject_adulteration", "screen_uncleared")


def test_adulteration_svc_rejection_set(wax_db):
    rejected = adulteration_svc.list_rejected()
    refs = {r["shift_no"] for r in rejected}
    assert REJECT_SHIFT in refs
    # 未清/可疑裁片不得混入退蜜集合
    assert "SH-江岸04" not in refs

    row = adulteration_svc.get_by_shift(REJECT_SHIFT)
    assert row is not None
    assert row["status"] == "退蜜"
    assert row["screen_no"]


def test_label_laser_reads_non_rejected_set(wax_db):
    # label_svc 激光册只读非退蜜裁片集合
    shifts = label_svc.sealable_screen_shifts()
    assert REJECT_SHIFT not in shifts
    assert "SH-梅林01" in shifts  # 已清裁片仍可读
