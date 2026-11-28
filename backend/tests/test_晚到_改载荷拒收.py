"""抬版改载荷：期望已新且载荷已变，旧版上报载荷过时。

「等价可齐」不成立 → 落后即拒：对齐态不变（未齐），台面水位与上报载荷不被覆盖，
拒收说明入拒收账。与 tests/test_晚到_同载荷收纳.py 分文件，断言对齐态分叉。
"""
import json

from conftest import 读夹具, 跑序列


def test_抬版改载荷_旧版不全等_拒收_对齐态不变(客户端):
    夹具 = 读夹具("晚到改载荷")
    键, 票们, 影, 账 = 跑序列(客户端, 夹具)
    末票 = 票们[-1]["票"]

    
    assert 末票["接收"] == "拒收"
    assert 末票["valid"] is False
    assert 末票["上报版"] == 1
    assert 末票["期望版"] == 2
    assert "拒收" in 末票["说明"]

    
    assert 影["对齐态"] == "未齐"
    assert 影["期望版"] == 2
    assert 影["上报版"] == 1  
    
    assert json.loads(影["上报载荷"]) == {"mode": "edge", "interval_sec": 30, "relay": "on"}
    
    assert 影["拒收说明"]
    assert 影["晚到标记"] == ""

    
    assert len(账) == 1
    行 = 账[0]
    assert 行["接收"] == "拒收"
    assert 行["上报版"] == 1
    assert 行["期望版快照"] == 2
    assert 行["对齐态"] == "未齐"
    assert 行["说明"]


def test_改载荷夹具内置断言与实现一致(客户端):
    夹具 = 读夹具("晚到改载荷")
    _, 票们, 影, 账 = 跑序列(客户端, 夹具)
    a = 夹具["断言"]
    末票 = 票们[-1]["票"]
    
    assert 影["对齐态"] == a["末态_对齐态"] == "未齐"
    assert 末票["接收"] == a["末票_接收"] == "拒收"
    assert 末票["valid"] == a["末票_valid"] is False
    assert json.loads(影["上报载荷"]) == a["末态_上报载荷不被覆盖"]
    assert len(账) == a["晚到账_行数"]
    assert 账[0]["接收"] == a["晚到账_接收"]
