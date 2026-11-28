"""横切硬约束：晚到判定可审计、并发抬版与上报失败闭、禁止无记录丢上报、
影子台晚到标记与拒收说明互不覆盖。"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

from app import db
from app.routers import 核心


def client_all(客户端):
    return 客户端.get("/影子台").json()


def _入册并对齐(客户端, 键):
    r = 客户端.post(
        "/设备册", json={"设备键": 键, "别名": "并发探针", "凭证指纹": "fp"}
    )
    assert r.status_code == 200, r.text
    载荷 = {"mode": "edge", "interval_sec": 30}
    assert 客户端.post("/影子台/期望", json={"设备键": 键, "期望载荷": 载荷}).status_code == 200
    assert 客户端.post(
        "/影子台/上报", json={"设备键": 键, "上报载荷": 载荷, "上报版": 1}
    ).status_code == 200


def test_并发抬版与上报_失败闭_不丢审计行(客户端, monkeypatch):
    键 = "dev-race-01"
    _入册并对齐(客户端, 键)
    影前 = next(x for x in client_all(客户端) if x["设备键"] == 键)
    assert 影前["上报版"] == 1

    
    原连接 = db.连接

    def 短等连接():
        c = 原连接()
        c.execute("PRAGMA busy_timeout = 100")  
        return c

    monkeypatch.setattr(核心, "连接", 短等连接)

    def 抬版占锁(_):
        c = 短等连接()
        c.execute("BEGIN IMMEDIATE")
        time.sleep(0.6)  
        c.rollback()
        c.close()

    with ThreadPoolExecutor(max_workers=2) as 池:
        锁手 = 池.submit(抬版占锁, None)
        time.sleep(0.1)  
        上报 = 池.submit(
            客户端.post,
            "/影子台/上报",
            json={"设备键": 键, "上报载荷": {"mode": "edge", "interval_sec": 30}, "上报版": 1},
        )
        r = 上报.result(timeout=10)
        锁手.result(timeout=10)

    
    assert r.status_code == 503, r.text
    assert "并发" in r.json()["detail"]

    
    影败 = next(x for x in client_all(客户端) if x["设备键"] == 键)
    assert 影败["上报版"] == 1
    assert json.loads(影败["上报载荷"])["interval_sec"] == 30

    
    r2 = 客户端.post(
        "/影子台/上报",
        json={"设备键": 键, "上报载荷": {"mode": "edge", "interval_sec": 30}, "上报版": 1},
    )
    assert r2.status_code == 200, r2.text
    影后 = next(x for x in client_all(客户端) if x["设备键"] == 键)
    assert 影后["上报版"] == 2  


def test_晚到收纳标记与拒收账不得同时空(客户端):
    
    键1 = "dev-late-eq"
    _入册并对齐(客户端, 键1)
    客户端.post("/影子台/期望", json={"设备键": 键1, "期望载荷": {"mode": "edge", "interval_sec": 30}})
    r = 客户端.post(
        "/影子台/上报",
        json={"设备键": 键1, "上报载荷": {"mode": "edge", "interval_sec": 30}, "上报版": 1},
    )
    assert r.json()["接收"] == "晚到收纳"
    影1 = next(x for x in client_all(客户端) if x["设备键"] == 键1)
    账1 = 客户端.get("/晚到账", params={"设备键": 键1}).json()
    assert 影1["晚到标记"] and 影1["拒收说明"] == ""
    assert len(账1) == 1 and 账1[0]["接收"] == "晚到收纳"

    
    键2 = "dev-late-stale"
    _入册并对齐(客户端, 键2)
    客户端.post("/影子台/期望", json={"设备键": 键2, "期望载荷": {"mode": "edge", "interval_sec": 60}})
    r = 客户端.post(
        "/影子台/上报",
        json={"设备键": 键2, "上报载荷": {"mode": "edge", "interval_sec": 30}, "上报版": 1},
    )
    assert r.json()["接收"] == "拒收"
    影2 = next(x for x in client_all(客户端) if x["设备键"] == 键2)
    账2 = 客户端.get("/晚到账", params={"设备键": 键2}).json()
    assert 影2["拒收说明"] and 影2["晚到标记"] == ""
    assert len(账2) == 1 and 账2[0]["接收"] == "拒收"


def test_标记与拒收说明互不覆盖_正常上报清零(客户端):
    键 = "dev-cover-01"
    _入册并对齐(客户端, 键)
    
    客户端.post("/影子台/期望", json={"设备键": 键, "期望载荷": {"mode": "edge", "interval_sec": 99}})
    r = 客户端.post(
        "/影子台/上报",
        json={"设备键": 键, "上报载荷": {"mode": "edge", "interval_sec": 30}, "上报版": 1},
    )
    assert r.json()["接收"] == "拒收"
    影 = next(x for x in client_all(客户端) if x["设备键"] == 键)
    assert 影["拒收说明"] and 影["晚到标记"] == ""

    
    r2 = 客户端.post(
        "/影子台/上报", json={"设备键": 键, "上报载荷": {"mode": "edge", "interval_sec": 99}}
    )
    assert r2.json()["接收"] == "接收"
    影2 = next(x for x in client_all(客户端) if x["设备键"] == 键)
    assert 影2["拒收说明"] == ""
    assert 影2["晚到标记"] == ""
    assert 影2["对齐态"] == "已齐"


def test_晚到账版本快照可审计_载荷留痕(客户端):
    键 = "dev-audit-01"
    _入册并对齐(客户端, 键)
    客户端.post(
        "/影子台/期望", json={"设备键": 键, "期望载荷": {"mode": "edge", "interval_sec": 60}}
    )  
    客户端.post(
        "/影子台/上报",
        json={"设备键": 键, "上报载荷": {"mode": "edge", "interval_sec": 30}, "上报版": 1},
    )
    账 = 客户端.get("/晚到账", params={"设备键": 键}).json()
    assert len(账) == 1
    行 = 账[0]
    assert 行["上报版"] == 1
    assert 行["期望版快照"] == 2
    
    assert json.loads(行["上报载荷"])["interval_sec"] == 30
    assert json.loads(行["期望载荷"])["interval_sec"] == 60
    assert 行["入帐时"] and 行["账号"]
