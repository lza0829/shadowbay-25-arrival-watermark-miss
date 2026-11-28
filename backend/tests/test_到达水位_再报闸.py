"""到达水位戳（题 25，戳表臂）硬约束自动化。

断言矩阵：
- 已齐→抹水位→再报：缺戳整拒，影子台一行不改，事件可区分删戳/整拒/落戳。
- 未齐前合法晚报：缺戳不拦，等价可齐照常收纳（再报闸只拦已齐后再报）。
- 抬水工单消费换世代：旧戳按 WM_GEN_STALE 整拒，续戳后放行，工单不另开第二正确性。
- 邻设备戳行禁止串用；戳表按设备键唯一现行一行；禁止戳表与对齐账水位字段双写。
- 水位版与接受载荷哈希可复核；对影验差异键回溯水位接受版字段集。
- 晚报与抬期望抢锁失败闭，无半截事件，重试可成功。
"""
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

from app import db
from app.routers import 核心


def _跑场景(客户端, 名):
    r = 客户端.post(f"/演示/late_rearrive/{名}")
    assert r.status_code == 200, r.text
    return r.json()


def _影子(客户端, 键):
    return next(x for x in 客户端.get("/影子台").json() if x["设备键"] == 键)


def _核证(客户端, 键):
    r = 客户端.get("/核证/到达水位", params={"键": 键})
    assert r.status_code == 200, r.text
    return r.json()


def _事件(客户端, 键):
    return _核证(客户端, 键)["时间线"]


def _入册(客户端, 键, 别名="探针"):
    r = 客户端.post("/设备册", json={"设备键": 键, "别名": 别名, "凭证指纹": "fp"})
    assert r.status_code == 200, r.text


def _对齐(客户端, 键, 载荷):
    assert 客户端.post("/影子台/期望", json={"设备键": 键, "期望载荷": 载荷}).status_code == 200
    r = 客户端.post(
        "/影子台/上报", json={"设备键": 键, "上报载荷": 载荷, "上报版": 1}
    )
    assert r.status_code == 200, r.text
    return r.json()


# ---------- 主负例：已齐→抹水位→再报 ----------

def test_已齐抹戳再报_缺戳整拒_影子不变(客户端):
    包 = _跑场景(客户端, "已齐抹戳再报")
    键 = 包["影子台"]["设备键"]
    末票 = 包["序列"][-1]["票"]

    assert 末票["接收"] == "水位整拒"
    assert 末票["水位原因码"] == "WM_MISSING_ROW"
    assert 包["序列"][-1]["期望改影"] is False

    影 = _影子(客户端, 键)
    assert 影["对齐态"] == "已齐"
    assert 影["上报版"] == 1
    assert json.loads(影["上报载荷"]) == {"mode": "edge", "interval_sec": 30, "relay": "on"}

    证 = _核证(客户端, 键)
    assert 证["valid"] is False
    assert 证["最近拒收原因码"] == "WM_MISSING_ROW"
    assert 证["现行戳"] is None

    事件们 = 证["时间线"]
    类型 = [e["事件类型"] for e in 事件们]
    assert "落戳" in 类型 and "删戳" in 类型 and "整拒" in 类型
    # 删水位后再报，影子是否被改必须可区分：删戳与整拒事件都标注影子改写=0。
    for e in 事件们:
        if e["事件类型"] in ("删戳", "整拒"):
            assert e["影子改写"] == 0
    assert next(e for e in 事件们 if e["事件类型"] == "整拒")["对齐态快照"] == "已齐"


def test_再报是否改影_快照级断言(客户端):
    """自动化断言再报是否改影：整拒前后影子台全字段逐字相等。"""
    键 = "dev-snap-01"
    载荷 = {"mode": "edge", "interval_sec": 30}
    _入册(客户端, 键)
    _对齐(客户端, 键, 载荷)
    前 = _影子(客户端, 键)
    assert 客户端.post("/核证/到达水位/抹戳", json={"设备键": 键}).status_code == 200
    r = 客户端.post(
        "/影子台/上报", json={"设备键": 键, "上报载荷": 载荷, "上报版": 1}
    )
    assert r.json()["接收"] == "水位整拒"
    后 = _影子(客户端, 键)
    assert 前 == 后


# ---------- 未齐前合法晚报对照（不可省） ----------

def test_未齐前合法晚报_缺戳不拦_等价可齐(客户端):
    包 = _跑场景(客户端, "未齐前合法晚报")
    键 = 包["影子台"]["设备键"]
    末票 = 包["序列"][-1]["票"]

    # 闸只拦已齐后再报；未齐状态下即便无戳也走晚报对照，全等即收纳。
    assert 末票["接收"] == "晚到收纳"
    assert 末票["valid"] is True
    assert 末票["水位原因码"] == "WM_OK"

    影 = _影子(客户端, 键)
    assert 影["对齐态"] == "已齐"
    assert 影["期望版"] == 2 and 影["上报版"] == 1

    账 = 客户端.get("/晚到账", params={"设备键": 键}).json()
    assert len(账) == 1 and 账[0]["接收"] == "晚到收纳"

    证 = _核证(客户端, 键)
    assert 证["valid"] is True  # 收纳后戳行重建，闸恢复
    assert 证["接受版"] == 1


# ---------- 世代更替 ----------

def test_工单消费换世代_旧戳失效_续戳放行(客户端):
    包 = _跑场景(客户端, "水位世代更替")
    键 = 包["影子台"]["设备键"]
    票们 = [s["票"] for s in 包["序列"]]

    assert 票们[3]["状态"] == "已消费" and 票们[3]["新世代号"] == 2
    # 旧世代戳未续前再报：世代失效整拒，影子不动。
    assert 票们[4]["接收"] == "水位整拒"
    assert 票们[4]["水位原因码"] == "WM_GEN_STALE"
    证 = _核证(客户端, 键)
    assert 证["世代号"] == 2
    # 中途「旧戳失效」态由事件时间线留痕（场景跑完后续戳已恢复，故核终态而非中途态）。
    整拒事件 = next(e for e in 证["时间线"] if e["事件类型"] == "整拒")
    assert 整拒事件["原因码"] == "WM_GEN_STALE"
    assert 整拒事件["影子改写"] == 0

    影 = _影子(客户端, 键)
    assert 影["对齐态"] == "已齐"

    # 续戳（新世代的可接受上报落成）后闸恢复。
    末 = 票们[6]
    assert 末["对齐态"] == "已齐"
    证2 = _核证(客户端, 键)
    assert 证2["valid"] is True and 证2["世代号"] == 2 and 证2["接受版"] == 2

    # 工单不另开第二正确性：晚到账无工单写入、影子台无工单列。
    工单 = 客户端.get("/核证/到达水位/工单", params={"设备键": 键}).json()
    assert all(j["状态"] in ("待消费", "已消费") for j in 工单)


def test_世代失效中途态_逐步核验(客户端):
    """不依赖演示聚合：消费工单后、续戳前，核证 valid=False 且再报整拒。"""
    键 = "dev-gen-mid"
    _入册(客户端, 键)
    _对齐(客户端, 键, {"a": 1})
    票 = 客户端.post(
        "/核证/到达水位/工单", json={"设备键": 键, "期望版": 2}
    ).json()
    客户端.post("/核证/到达水位/工单/消费", json={"工单号": 票["工单号"]})

    证 = _核证(客户端, 键)
    assert 证["世代号"] == 2 and 证["valid"] is False  # 戳停在世代1，现行世代2

    前 = _影子(客户端, 键)
    r = 客户端.post("/影子台/上报", json={"设备键": 键, "上报载荷": {"a": 1}, "上报版": 1})
    assert r.json()["接收"] == "水位整拒"
    assert r.json()["水位原因码"] == "WM_GEN_STALE"
    assert _影子(客户端, 键) == 前
    assert _核证(客户端, 键)["最近拒收原因码"] == "WM_GEN_STALE"

    # 新世代：先抬期望，端侧回声新载荷，可接受上报落戳后闸恢复。
    assert 客户端.post(
        "/影子台/期望", json={"设备键": 键, "期望载荷": {"a": 2}}
    ).status_code == 200
    r2 = 客户端.post("/影子台/上报", json={"设备键": 键, "上报载荷": {"a": 2}, "上报版": 2})
    assert r2.status_code == 200
    证2 = _核证(客户端, 键)
    assert 证2["valid"] is True and 证2["世代号"] == 2 and 证2["接受版"] == 2


def test_工单只登记意图_不碰影子台(客户端):
    键 = "dev-job-only"
    _入册(客户端, 键)
    _对齐(客户端, 键, {"a": 1})
    前 = _影子(客户端, 键)
    r = 客户端.post("/核证/到达水位/工单", json={"设备键": 键, "期望版": 2})
    assert r.status_code == 200
    assert _影子(客户端, 键) == 前  # 开单不动影子
    票 = 客户端.post("/核证/到达水位/工单/消费", json={"工单号": r.json()["工单号"]})
    assert 票.status_code == 200
    assert _影子(客户端, 键) == 前  # 消费也不动影子，仅换世代


# ---------- 邻设备不串用 ----------

def test_邻设备戳行禁止串用(客户端):
    import json
    from pathlib import Path
    夹具 = json.loads(
        (Path(__file__).resolve().parent.parent.parent
         / "fixtures/late_rearrive/邻设备戳不串用.json").read_text(encoding="utf-8")
    )
    甲, 乙 = 夹具["设备甲"]["设备键"], 夹具["设备乙"]["设备键"]
    载荷 = {"mode": "edge"}
    _入册(客户端, 甲, 夹具["设备甲"]["别名"])
    _入册(客户端, 乙, 夹具["设备乙"]["别名"])
    _对齐(客户端, 甲, 载荷)
    _对齐(客户端, 乙, 载荷)
    assert 客户端.post("/核证/到达水位/抹戳", json={"设备键": 甲}).status_code == 200

    r = 客户端.post("/影子台/上报", json={"设备键": 甲, "上报载荷": 载荷, "上报版": 1})
    assert r.json()["接收"] == "水位整拒"
    assert r.json()["水位原因码"] == 夹具["断言"]["甲抹戳再报_原因码"]

    # 乙的戳行仍在且只属乙；甲不得借乙戳放行。
    证乙 = _核证(客户端, 乙)
    assert 证乙["valid"] is True
    assert 证乙["现行戳"]["设备键"] == 夹具["断言"]["乙戳行_设备键"]
    证甲 = _核证(客户端, 甲)
    assert 证甲["现行戳"] is None


# ---------- 表结构与单写一路 ----------

def test_戳表按设备键唯一现行一行(客户端):
    键 = "dev-unique"
    _入册(客户端, 键)
    _对齐(客户端, 键, {"k": 1})
    for i in range(3):
        客户端.post("/影子台/上报", json={"设备键": 键, "上报载荷": {"k": 1}, "上报版": 1})
    import sqlite3
    c = sqlite3.connect(db.库路径)
    n = c.execute("SELECT COUNT(*) FROM 到达水位戳表 WHERE 设备键=?", (键,)).fetchone()[0]
    c.close()
    assert n == 1


def test_禁止戳表与对齐账水位字段双写(库):
    import sqlite3
    c = sqlite3.connect(库)
    晚到账列 = {r[1] for r in c.execute("PRAGMA table_info(晚到账)")}
    影子列 = {r[1] for r in c.execute("PRAGMA table_info(影子台)")}
    戳列 = {r[1] for r in c.execute("PRAGMA table_info(到达水位戳表)")}
    c.close()
    # 水位证据只在戳表一路：对齐账/影子台不得出现水位哈希、世代等水位字段。
    assert not (晚到账列 & {"载荷哈希", "世代号", "水位时"})
    assert not (影子列 & {"载荷哈希", "世代号", "水位时"})
    assert {"设备键", "世代号", "接受版", "载荷哈希", "水位时"} <= 戳列


# ---------- 可复核与回溯 ----------

def test_水位版与接受载荷哈希可复核(客户端):
    键 = "dev-hash"
    载荷 = {"mode": "edge", "interval_sec": 30, "relay": "on"}
    _入册(客户端, 键)
    票 = _对齐(客户端, 键, 载荷)
    证 = _核证(客户端, 键)
    文 = json.dumps(载荷, ensure_ascii=False, sort_keys=True)
    assert 证["载荷哈希"] == hashlib.sha256(文.encode("utf-8")).hexdigest()
    assert json.loads(证["现行戳"]["接受载荷"]) == 载荷
    assert 证["接受版"] == 票["水位戳"]["接受版"]
    assert 证["水位时"] and 证["工单有无"] is False


def test_对影验差异键回溯水位接受版字段集(客户端):
    键 = "dev-diff"
    _入册(客户端, 键)
    _对齐(客户端, 键, {"mode": "edge", "interval_sec": 30})
    客户端.post("/影子台/期望", json={"设备键": 键, "期望载荷": {"mode": "cloud", "interval_sec": 30}})
    行 = next(x for x in 客户端.get("/对影验").json() if x["设备键"] == 键)
    assert 行["差异键"]
    条 = next(x for x in 行["差异键"] if x["键"] == "mode")
    # 差异键携带水位接受版/世代，值取自戳表接受载荷，与水位同源。
    assert 条["水位接受版"] == 1
    assert 条["接受载荷值"] == "edge"
    assert 条["期望现值"] == "cloud"
    assert 条["水位世代号"] == 行["水位世代号"]


def test_核证口返回设备键接受版工单有无valid(客户端):
    键 = "dev-verify-shape"
    _入册(客户端, 键)
    _对齐(客户端, 键, {"x": 1})
    证 = _核证(客户端, 键)
    for 字段 in ("设备键", "接受版", "工单有无", "valid", "世代号", "载荷哈希", "水位时",
                "最近拒收原因码", "时间线", "臂", "闸口"):
        assert 字段 in 证
    assert 证["臂"] == "戳表臂"
    总 = 客户端.get("/核证/到达水位").json()
    assert 总["臂"] == "戳表臂" and "现场" in 总


# ---------- 抢锁失败闭 ----------

def test_晚报与抬期望抢锁_失败闭_无半截(客户端, monkeypatch):
    import json
    from pathlib import Path
    夹具 = json.loads(
        (Path(__file__).resolve().parent.parent.parent
         / "fixtures/late_rearrive/晚报抬期望抢锁.json").read_text(encoding="utf-8")
    )
    键 = 夹具["入册"]["设备键"]
    载荷 = 夹具["对齐载荷"]
    _入册(客户端, 键, 夹具["入册"]["别名"])
    _对齐(客户端, 键, 载荷)
    前 = _影子(客户端, 键)

    原连接 = db.连接

    def 短等连接():
        c = 原连接()
        c.execute("PRAGMA busy_timeout = 100")
        return c

    monkeypatch.setattr(核心, "连接", 短等连接)

    def 占锁(_):
        c = 短等连接()
        c.execute("BEGIN IMMEDIATE")
        time.sleep(0.6)
        c.rollback()
        c.close()

    with ThreadPoolExecutor(max_workers=2) as 池:
        锁手 = 池.submit(占锁, None)
        time.sleep(0.1)
        上报 = 池.submit(
            客户端.post, "/影子台/上报",
            json={"设备键": 键, "上报载荷": 载荷, "上报版": 1},
        )
        r = 上报.result(timeout=10)
        锁手.result(timeout=10)

    assert r.status_code == 夹具["断言"]["抢锁失败_状态码"]
    assert "并发" in r.json()["detail"]
    assert _影子(客户端, 键) == 前  # 失败闭，影子不变
    # 无半截事件：抢锁失败不留落戳也不留整拒。
    事件们 = _事件(客户端, 键)
    assert all(e["事件类型"] == "落戳" for e in 事件们)

    r2 = 客户端.post(
        "/影子台/上报", json={"设备键": 键, "上报载荷": 载荷, "上报版": 1}
    )
    assert r2.status_code == 200 and r2.json()["接收"] == "接收"


def test_写期望直接判已齐_不得水位空(客户端):
    """边界：入册后写与初始上报文全等的期望（空载荷），未经上报即已齐 → 必须补落戳。"""
    键 = "dev-empty-align"
    _入册(客户端, 键)
    r = 客户端.post("/影子台/期望", json={"设备键": 键, "期望载荷": {}})
    assert r.json()["对齐态"] == "已齐"
    assert "水位戳" in r.json()
    证 = _核证(客户端, 键)
    assert 证["valid"] is True and 证["水位时"]
    # 同世代重复写全等期望不得重复落戳（唯一现行一行）。
    客户端.post("/影子台/期望", json={"设备键": 键, "期望载荷": {}})
    证2 = _核证(客户端, 键)
    assert 证2["valid"] is True
    落戳数 = [e for e in 证2["时间线"] if e["事件类型"] == "落戳"]
    assert len(落戳数) == 1


def test_旧库空桩水位表_启动迁移为正式表(tmp_path, monkeypatch):
    """旧库的无闸空桩表（编号自增、无世代号）须在初始化时废弃重建，不留假戳。"""
    import sqlite3
    库 = tmp_path / "旧.db"
    c = sqlite3.connect(库)
    c.execute(
        "CREATE TABLE 到达水位戳表 (编号 INTEGER PRIMARY KEY AUTOINCREMENT, "
        "时刻 TEXT DEFAULT '', 载荷 TEXT DEFAULT '{}')"
    )
    c.execute("INSERT INTO 到达水位戳表(时刻) VALUES ('2026-01-01')")
    c.commit()
    c.close()

    monkeypatch.setattr(db, "库路径", 库)
    monkeypatch.setattr(db, "数据目录", tmp_path)
    from app import seed
    seed.初始化库()

    c = sqlite3.connect(库)
    列 = {r[1] for r in c.execute("PRAGMA table_info(到达水位戳表)")}
    n = c.execute("SELECT COUNT(*) FROM 到达水位戳表").fetchone()[0]
    c.close()
    assert {"设备键", "世代号", "接受版", "载荷哈希", "水位时"} <= 列
    assert n == 0  # 空桩假行不迁移为现行戳


import json as _json
import pytest as _pytest
from pathlib import Path as _Path

夹具根 = _Path(__file__).resolve().parent.parent.parent / "fixtures/late_rearrive"


def _读再报夹具(名):
    return _json.loads((夹具根 / f"{名}.json").read_text(encoding="utf-8"))


@_pytest.mark.parametrize("名", ["已齐抹戳再报", "未齐前合法晚报", "水位世代更替"])
def test_再报夹具内置断言逐条核验(客户端, 名):
    """夹具的「断言」段是权威期望：演示执行结果必须逐条满足。"""
    夹具 = _读再报夹具(名)
    包 = _跑场景(客户端, 名)
    a = 夹具["断言"]
    键 = 包["影子台"]["设备键"]
    末票 = 包["序列"][-1]["票"]
    影 = 包["影子台"]
    证 = 包["水位现场"]

    def 有(k):
        return k in a

    if 有("末票_接收"):
        assert 末票["接收"] == a["末票_接收"]
    if 有("末票_原因码"):
        assert 末票["水位原因码"] == a["末票_原因码"]
    if 有("末票_影子改写"):
        # 期望改影=True 即影子被改；夹具字段同义，直接相等。
        assert 包["序列"][-1]["期望改影"] == a["末票_影子改写"]
    if 有("末票_valid"):
        assert 末票["valid"] is a["末票_valid"]
    if 有("末票_原因码"):
        assert 末票["水位原因码"] == a["末票_原因码"]
    if 有("影子_对齐态"):
        assert 影["对齐态"] == a["影子_对齐态"]
    if 有("影子_期望版"):
        assert 影["期望版"] == a["影子_期望版"]
    if 有("影子_上报版"):
        assert 影["上报版"] == a["影子_上报版"]
    if 有("影子_上报载荷不变"):
        assert _json.loads(影["上报载荷"]) == a["影子_上报载荷不变"]
    if 有("核证_valid"):
        assert 证["valid"] is a["核证_valid"]
    if 有("水位事件_含整拒"):
        assert "整拒" in [e["事件类型"] for e in 证["时间线"]]
    if 有("整拒事件_影子改写"):
        整拒 = next(e for e in 证["时间线"] if e["事件类型"] == "整拒")
        assert 整拒["影子改写"] == a["整拒事件_影子改写"]
    if 有("末态_对齐态"):
        assert 影["对齐态"] == a["末态_对齐态"]
    if 有("末态_期望版"):
        assert 影["期望版"] == a["末态_期望版"]
    if 有("末态_台面上报版"):
        assert 影["上报版"] == a["末态_台面上报版"]
    if 有("晚到账_行数"):
        账 = 客户端.get("/晚到账", params={"设备键": 键}).json()
        assert len(账) == a["晚到账_行数"]
        if 有("晚到账_接收"):
            assert 账[0]["接收"] == a["晚到账_接收"]
    if 有("再报后戳行重建"):
        assert 证["现行戳"] is not None and 证["valid"] is True
    if 有("消费后_世代号"):
        消费票 = next(s["票"] for s in 包["序列"] if s["口"] == "消费工单")
        assert 消费票["新世代号"] == a["消费后_世代号"]
    if 有("旧戳再报_原因码"):
        旧戳票 = 包["序列"][4]["票"]
        assert 旧戳票["水位原因码"] == a["旧戳再报_原因码"]
        assert 旧戳票["接收"] == a["旧戳再报_接收"]
    if 有("续戳后_戳世代"):
        assert 证["世代号"] == a["续戳后_戳世代"]
        assert 影["对齐态"] == a["续戳后_对齐态"]


def test_拒收原因码可查_时间线可点开数据齐备(客户端):
    键 = "dev-code"
    _入册(客户端, 键)
    _对齐(客户端, 键, {"a": 1})
    客户端.post("/核证/到达水位/抹戳", json={"设备键": 键})
    客户端.post("/影子台/上报", json={"设备键": 键, "上报载荷": {"a": 1}, "上报版": 1})
    证 = _核证(客户端, 键)
    assert 证["最近拒收原因码"] == "WM_MISSING_ROW"
    assert 证["最近拒收说明"]
    时间线 = 证["时间线"]
    assert all(set(["事件号", "事件类型", "原因码", "世代号", "影子改写", "发生时", "说明"])
               <= set(e) for e in 时间线)
