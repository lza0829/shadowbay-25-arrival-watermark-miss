from datetime import datetime, timezone

from app.db import 连接

STUBS = [
    "影子冲突仲裁",
    "指令幂等键",
    "在途超时作废",
    "补投序缺口",
    "凭证宽限期",
    "期望版本钉",
    
    "多端共册",
    "网关代理转发",
    "指令优先级插队",
    "离线容量闸",
    "影子部分对齐",
    "轮换双持窗",
    "补投失败隔离",
    "设备吊销涟漪",
    "遥测旁路",
    "指令回执分叉",
    "期望回滚",
    "指纹吊销清单",
    "边缘缓冲溢出",
]

建表 = """
CREATE TABLE IF NOT EXISTS 设备册 (
  设备键 TEXT PRIMARY KEY,
  别名 TEXT NOT NULL,
  在线 TEXT NOT NULL DEFAULT '离线',
  凭证指纹 TEXT NOT NULL,
  入册时 TEXT NOT NULL,
  更新时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 影子台 (
  设备键 TEXT PRIMARY KEY,
  期望载荷 TEXT NOT NULL DEFAULT '{}',
  上报载荷 TEXT NOT NULL DEFAULT '{}',
  对齐态 TEXT NOT NULL DEFAULT '未齐',
  期望版 INTEGER NOT NULL DEFAULT 0,
  上报版 INTEGER NOT NULL DEFAULT 0,
  晚到标记 TEXT NOT NULL DEFAULT '',
  拒收说明 TEXT NOT NULL DEFAULT '',
  更新时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 指令廊 (
  令号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  动作 TEXT NOT NULL,
  载荷 TEXT NOT NULL DEFAULT '{}',
  状态 TEXT NOT NULL DEFAULT '在途',
  凭证指纹 TEXT NOT NULL DEFAULT '',
  下发时 TEXT NOT NULL,
  闭环时 TEXT NOT NULL DEFAULT '',
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 补投条 (
  条号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  令号 TEXT NOT NULL,
  序 INTEGER NOT NULL,
  状态 TEXT NOT NULL DEFAULT '积压',
  入条时 TEXT NOT NULL,
  补投时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 凭证轮 (
  轮号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  旧指纹 TEXT NOT NULL,
  新指纹 TEXT NOT NULL,
  生效时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 晚到账 (
  账号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  接收 TEXT NOT NULL,
  上报版 INTEGER NOT NULL,
  期望版快照 INTEGER NOT NULL,
  上报载荷 TEXT NOT NULL,
  期望载荷 TEXT NOT NULL,
  对齐态 TEXT NOT NULL,
  说明 TEXT NOT NULL,
  入帐时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  状态 TEXT NOT NULL DEFAULT '空桩'
);
"""


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _迁移影子列(c) -> None:
    """旧库影子台无晚到两列时补列，保证既有库平滑升级。"""
    现有 = {r["name"] for r in c.execute("PRAGMA table_info(影子台)").fetchall()}
    if 现有 and "晚到标记" not in 现有:
        c.execute("ALTER TABLE 影子台 ADD COLUMN 晚到标记 TEXT NOT NULL DEFAULT ''")
    if 现有 and "拒收说明" not in 现有:
        c.execute("ALTER TABLE 影子台 ADD COLUMN 拒收说明 TEXT NOT NULL DEFAULT ''")


def _迁移旧水位表(c) -> None:
    """旧库到达水位戳表为无闸空桩（编号自增、无设备键主键），落成正式表前整体废弃。

    空桩表无任何现行戳语义，保留只会让再报闸误判为「有戳」，故 DROP 后由模块重建。
    """
    列 = {r["name"] for r in c.execute("PRAGMA table_info(到达水位戳表)").fetchall()}
    if 列 and "世代号" not in 列:
        c.execute("DROP TABLE 到达水位戳表")


def 初始化库() -> None:
    from app.modules import 到达水位戳
    c = 连接()
    c.executescript(建表)
    _迁移影子列(c)
    _迁移旧水位表(c)
    到达水位戳.初始化(c)
    c.execute("DELETE FROM 空桩")
    c.executemany("INSERT INTO 空桩(名, 状态) VALUES (?, ?)", [(s, "空桩") for s in STUBS])
    c.commit()
    c.close()

