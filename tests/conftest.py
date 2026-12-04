# -*- coding: utf-8 -*-
"""waxcomb-09 退蜜封存夹具：每测一个临时库，种子含 SH-勐腊-04 退蜜批。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# 必须在 import db 之前给默认数据目录；旧测试用 setdefault 指向各自 .testdata 仍可覆盖
os.environ.setdefault("WAXCOMB_DATA", str(ROOT / ".testdata_f09"))

import db  # noqa: E402
from seed import seed_data  # noqa: E402


@pytest.fixture
def wax_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "waxcomb.sqlite3")
    seed_data()
    return db
