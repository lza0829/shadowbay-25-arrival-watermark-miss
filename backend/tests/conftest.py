import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

后端 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(后端))

from app import db, seed  
from app.main import app  

夹具目录 = Path(__file__).resolve().parent.parent.parent / "fixtures"


@pytest.fixture()
def 库(tmp_path, monkeypatch):
    """每用例独立临时库，预置目录指向仓库 fixtures。"""
    monkeypatch.setattr(db, "库路径", tmp_path / "影湾.db")
    monkeypatch.setattr(db, "数据目录", tmp_path)
    seed.初始化库()
    return db.库路径


@pytest.fixture()
def 客户端(库):
    return TestClient(app)


def 读夹具(名: str) -> dict:
    return json.loads((夹具目录 / f"{名}.json").read_text(encoding="utf-8"))


def 跑序列(客户端, 夹具: dict):
    """按夹具序列驱动期望/上报口，返回收纳票与影子台、晚到账最终态。"""
    入册 = 夹具["入册"]
    r = 客户端.post("/设备册", json=入册)
    assert r.status_code == 200, r.text
    键 = 入册["设备键"]
    票们 = []
    for 步 in 夹具["序列"]:
        if 步["口"] == "期望":
            rr = 客户端.post("/影子台/期望", json={"设备键": 键, "期望载荷": 步["期望载荷"]})
            assert rr.status_code == 200, rr.text
            票们.append({"口": "期望", "票": rr.json()})
        else:
            rr = 客户端.post(
                "/影子台/上报",
                json={"设备键": 键, "上报载荷": 步["上报载荷"], "上报版": 步["上报版"]},
            )
            assert rr.status_code == 200, rr.text
            票们.append({"口": "上报", "票": rr.json()})
    影 = 客户端.get("/影子台").json()
    影 = next(x for x in 影 if x["设备键"] == 键)
    账 = client_晚到账(客户端, 键)
    return 键, 票们, 影, 账


def client_晚到账(客户端, 键):
    rows = 客户端.get("/晚到账", params={"设备键": 键}).json()
    return rows
