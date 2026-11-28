"""到达水位戳 · 已齐再上报闸（戳表臂，单写一路）

裁决选型（二选一，本题落戳表臂）：
- 戳表臂：再报闸查「到达水位戳表」，缺行/世代失效整拒且影子不变。
- 不采用对齐账列臂：接受版哈希不写入对齐账的不可变水位字段，禁止戳表与水位字段双写。

不变量：
1. 首次可接受上报落成即写水位戳（设备键、接受版、载荷哈希、水位时、世代号）。
2. 已齐生效后同设备再上报，闸口先查戳表：缺行或世代失效 → 整拒，影子台一行不动。
3. 水位戳按设备键唯一现行一行（UPSERT）；抬水工单消费后生成新水位世代号。
4. 邻设备戳行互不可串用：闸口按设备键精确核对，不做跨设备兜底。
5. 所有落戳/删戳/整拒/世代更替进「水位事件表」，影子是否被改逐事件可区分。
6. 本模块不重判晚报接受规则（等价可齐/落后拒收仍归上报晚到模块），抬水工单不另开第二正确性。
"""
import hashlib
import uuid

from app.seed import 现在

闸口名 = "已齐再上报放行"
臂 = "戳表臂"

# 拒收原因码（核证口可查）
原因_放行 = "WM_OK"
原因_缺戳 = "WM_MISSING_ROW"          # 已齐再报但无现行水位戳行
原因_世代失效 = "WM_GEN_STALE"        # 抬水工单消费后换新世代，旧戳未续

事件_落戳 = "落戳"
事件_删戳 = "删戳"
事件_整拒 = "整拒"
事件_世代更替 = "世代更替"


def 表名() -> str:
    return "到达水位戳表"


def 哈希(规整载荷文: str) -> str:
    return hashlib.sha256(规整载荷文.encode("utf-8")).hexdigest()


def 当前世代(c, 设备键: str) -> int:
    """设备现行水位世代号：取已消费抬水工单的最大新世代；无工单则沿用戳行世代，再无则 1。"""
    行 = c.execute(
        "SELECT MAX(新世代号) g FROM 抬水工单表 WHERE 设备键=? AND 状态='已消费'",
        (设备键,),
    ).fetchone()
    if 行 is not None and 行["g"] is not None:
        return int(行["g"])
    戳 = c.execute("SELECT 世代号 FROM 到达水位戳表 WHERE 设备键=?", (设备键,)).fetchone()
    return int(戳["世代号"]) if 戳 else 1


def 最近工单(c, 设备键: str) -> dict | None:
    return c.execute(
        "SELECT * FROM 抬水工单表 WHERE 设备键=? ORDER BY 编号 DESC LIMIT 1",
        (设备键,),
    ).fetchone()


def 再报闸(c, 设备键: str) -> tuple[bool, str, dict | None]:
    """已齐再报闸。返回 (是否放行, 原因码, 现行戳行)。

    只按设备键精确查本设备戳行，邻设备行永不参与；不触碰影子台。
    """
    戳 = c.execute(
        "SELECT * FROM 到达水位戳表 WHERE 设备键=?", (设备键,)
    ).fetchone()
    if 戳 is None:
        return False, 原因_缺戳, None
    现行世代 = 当前世代(c, 设备键)
    if int(戳["世代号"]) != 现行世代:
        return False, 原因_世代失效, dict(戳)
    return True, 原因_放行, dict(戳)


def 记事件(c, *, 设备键, 事件类型, 原因码="", 世代号=None, 接受版=None,
           载荷哈希="", 影子改写: int, 对齐态快照="", 说明="", 工单号="") -> str:
    事件号 = "WME-" + uuid.uuid4().hex[:10]
    if 世代号 is None:
        世代号 = 当前世代(c, 设备键)
    c.execute(
        "INSERT INTO 水位事件表(事件号,设备键,事件类型,原因码,世代号,接受版,载荷哈希,"
        "工单号,影子改写,对齐态快照,说明,发生时) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (事件号, 设备键, 事件类型, 原因码, 世代号, 接受版, 载荷哈希, 工单号,
         1 if 影子改写 else 0, 对齐态快照, 说明, 现在()),
    )
    return 事件号


def 落戳(c, *, 设备键, 接受版, 规整载荷文, 对齐态, 说明="可接受上报落成，接管已齐再报闸") -> dict:
    """可接受上报落同一事务内写水位戳。设备键唯一现行一行，历史走事件表。"""
    ts = 现在()
    世代 = 当前世代(c, 设备键)
    h = 哈希(规整载荷文)
    工单 = 最近工单(c, 设备键)
    工单号 = (工单["工单号"] if 工单 and 工单["状态"] == "已消费" else "")
    c.execute(
        "INSERT INTO 到达水位戳表(设备键,世代号,接受版,载荷哈希,接受载荷,工单,状态,水位时) "
        "VALUES(?,?,?,?,?,?,?,?) "
        "ON CONFLICT(设备键) DO UPDATE SET 世代号=excluded.世代号, 接受版=excluded.接受版, "
        "载荷哈希=excluded.载荷哈希, 接受载荷=excluded.接受载荷, 工单=excluded.工单, "
        "状态=excluded.状态, 水位时=excluded.水位时",
        (设备键, 世代, 接受版, h, 规整载荷文, 工单号, "现行", ts),
    )
    记事件(
        c, 设备键=设备键, 事件类型=事件_落戳, 原因码=原因_放行, 世代号=世代,
        接受版=接受版, 载荷哈希=h, 影子改写=1, 对齐态快照=对齐态, 说明=说明, 工单号=工单号,
    )
    return {
        "设备键": 设备键, "世代号": 世代, "接受版": 接受版,
        "载荷哈希": h, "水位时": ts, "工单": 工单号,
    }


def 确保戳(c, *, 设备键, 接受版, 规整载荷文, 对齐态, 说明="期望判已齐时补落水位戳") -> dict | None:
    """硬条件「已齐成功不得水位空」兜底：已齐但缺现行戳（或世代掉队）时补落。

    典型边界：入册后写空期望，期望文与初始上报文 '{}' 全等，未经上报即判已齐。
    已有同世代现行戳则原样返回，不重复写、不双写。
    """
    戳 = c.execute("SELECT * FROM 到达水位戳表 WHERE 设备键=?", (设备键,)).fetchone()
    世代 = 当前世代(c, 设备键)
    if 戳 is not None and int(戳["世代号"]) == 世代:
        return dict(戳)
    return 落戳(c, 设备键=设备键, 接受版=接受版, 规整载荷文=规整载荷文,
                对齐态=对齐态, 说明=说明)


def 抹戳(c, 设备键: str, 说明="演示/核证抹除现行水位戳") -> dict:
    """删水位（删证明场景）：只删戳行并留事件，绝不动影子台。"""
    戳 = c.execute("SELECT * FROM 到达水位戳表 WHERE 设备键=?", (设备键,)).fetchone()
    if 戳 is None:
        记事件(
            c, 设备键=设备键, 事件类型=事件_删戳, 原因码=原因_缺戳,
            影子改写=0, 说明="抹除时本无现行戳行",
        )
        return {"设备键": 设备键, "已删": 0}
    c.execute("DELETE FROM 到达水位戳表 WHERE 设备键=?", (设备键,))
    记事件(
        c, 设备键=设备键, 事件类型=事件_删戳, 世代号=戳["世代号"],
        接受版=戳["接受版"], 载荷哈希=戳["载荷哈希"], 影子改写=0,
        说明=说明, 工单号=戳["工单"],
    )
    return {"设备键": 设备键, "已删": 1, "末代戳": dict(戳)}


def 开工单(c, 设备键: str, 期望版: int, 说明="") -> dict:
    """抬水工单只登记世代更替意图，不碰影子台、不重判上报。"""
    新世代 = 当前世代(c, 设备键) + 1
    工单号 = "WMJ-" + uuid.uuid4().hex[:10]
    ts = 现在()
    c.execute(
        "INSERT INTO 抬水工单表(工单号,设备键,期望版,旧世代号,新世代号,状态,开单时,消费时,说明) "
        "VALUES(?,?,?,?,?,'待消费',?,'',?)",
        (工单号, 设备键, 期望版, 新世代 - 1, 新世代, ts, 说明),
    )
    return {"工单号": 工单号, "设备键": 设备键, "期望版": 期望版,
            "旧世代号": 新世代 - 1, "新世代号": 新世代, "状态": "待消费"}


def 消费工单(c, 工单号: str) -> dict:
    工单 = c.execute("SELECT * FROM 抬水工单表 WHERE 工单号=?", (工单号,)).fetchone()
    if 工单 is None:
        raise KeyError(工单号)
    if 工单["状态"] == "已消费":
        return dict(工单)
    ts = 现在()
    c.execute(
        "UPDATE 抬水工单表 SET 状态='已消费', 消费时=? WHERE 工单号=?",
        (ts, 工单号),
    )
    记事件(
        c, 设备键=工单["设备键"], 事件类型=事件_世代更替, 世代号=工单["新世代号"],
        工单号=工单号, 影子改写=0,
        说明=f"抬水工单消费，水位世代 {工单['旧世代号']} → {工单['新世代号']}，旧戳待续",
    )
    行 = c.execute("SELECT * FROM 抬水工单表 WHERE 工单号=?", (工单号,)).fetchone()
    return dict(行)


def 最近拒收(c, 设备键: str) -> dict | None:
    return c.execute(
        "SELECT * FROM 水位事件表 WHERE 设备键=? AND 事件类型=? "
        "ORDER BY 编号 DESC LIMIT 1",
        (设备键, 事件_整拒),
    ).fetchone()


def 时间线(c, 设备键: str) -> list[dict]:
    return [dict(r) for r in c.execute(
        "SELECT * FROM 水位事件表 WHERE 设备键=? ORDER BY 编号 ASC", (设备键,)
    ).fetchall()]


def _设备现场(c, 设备键: str) -> dict:
    戳 = c.execute("SELECT * FROM 到达水位戳表 WHERE 设备键=?", (设备键,)).fetchone()
    工单 = 最近工单(c, 设备键)
    拒收 = 最近拒收(c, 设备键)
    世代 = 当前世代(c, 设备键)
    valid = 戳 is not None and int(戳["世代号"]) == 世代
    return {
        "设备键": 设备键,
        "valid": valid,
        "闸口": 闸口名,
        "臂": 臂,
        "世代号": 世代,
        "接受版": 戳["接受版"] if 戳 else None,
        "载荷哈希": 戳["载荷哈希"] if 戳 else "",
        "水位时": 戳["水位时"] if 戳 else "",
        "工单有无": 工单 is not None,
        "工单号": 工单["工单号"] if 工单 else "",
        "工单状态": 工单["状态"] if 工单 else "",
        "最近拒收原因码": 拒收["原因码"] if 拒收 else "",
        "最近拒收说明": 拒收["说明"] if 拒收 else "",
        "现行戳": dict(戳) if 戳 else None,
        "时间线": 时间线(c, 设备键),
    }


def 查现场(conn, 键: str | None = None) -> dict:
    """核证口：给设备键、接受版、工单有无、valid；带最近拒收原因码与水位时间线。"""
    if 键:
        return _设备现场(conn, 键)
    设备们 = [r["设备键"] for r in conn.execute(
        "SELECT 设备键 FROM 设备册 ORDER BY 设备键"
    ).fetchall()]
    现场 = [_设备现场(conn, k) for k in 设备们]
    return {
        "闸口": 闸口名,
        "臂": 臂,
        "nn": "25",
        "kind": "arrival-wm",
        "valid": all(x["valid"] for x in 现场) if 现场 else True,
        "现场": 现场,
    }


def 巡检包(payload: dict | None = None) -> dict:
    base = {
        "kind": "arrival-wm",
        "nn": "25",
        "闸口": 闸口名,
        "臂": 臂,
        "原因码": [原因_放行, 原因_缺戳, 原因_世代失效],
        "单写一路": "仅到达水位戳表，禁止戳表与对齐账水位字段双写",
    }
    if payload:
        base.update(payload)
    return base


def 现场摘要() -> dict:
    return {
        "nn": "25",
        "mod": "到达水位戳",
        "table": "到达水位戳表",
        "闸口": 闸口名,
        "臂": 臂,
    }


def 初始化(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS 到达水位戳表 (
          设备键 TEXT PRIMARY KEY,
          世代号 INTEGER NOT NULL DEFAULT 1,
          接受版 INTEGER,
          载荷哈希 TEXT NOT NULL DEFAULT '',
          接受载荷 TEXT NOT NULL DEFAULT '{}',
          工单 TEXT NOT NULL DEFAULT '',
          状态 TEXT NOT NULL DEFAULT '现行',
          水位时 TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS 抬水工单表 (
          编号 INTEGER PRIMARY KEY AUTOINCREMENT,
          工单号 TEXT NOT NULL UNIQUE,
          设备键 TEXT NOT NULL,
          期望版 INTEGER NOT NULL,
          旧世代号 INTEGER NOT NULL,
          新世代号 INTEGER NOT NULL,
          状态 TEXT NOT NULL DEFAULT '待消费',
          开单时 TEXT NOT NULL,
          消费时 TEXT NOT NULL DEFAULT '',
          说明 TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS 水位事件表 (
          编号 INTEGER PRIMARY KEY AUTOINCREMENT,
          事件号 TEXT NOT NULL UNIQUE,
          设备键 TEXT NOT NULL,
          事件类型 TEXT NOT NULL,
          原因码 TEXT NOT NULL DEFAULT '',
          世代号 INTEGER,
          接受版 INTEGER,
          载荷哈希 TEXT NOT NULL DEFAULT '',
          工单号 TEXT NOT NULL DEFAULT '',
          影子改写 INTEGER NOT NULL DEFAULT 0,
          对齐态快照 TEXT NOT NULL DEFAULT '',
          说明 TEXT NOT NULL DEFAULT '',
          发生时 TEXT NOT NULL
        );
        """
    )
