import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { get, post } from "../api.js";

const 场景们 = [
  ["已齐抹戳再报", "已齐→抹水位→再报整拒"],
  ["未齐前合法晚报", "未齐前合法晚报对照"],
  ["水位世代更替", "工单换世代·续戳恢复"],
];

function 时间线({ rows, 默认开 = false }) {
  const [开, 设开] = useState(默认开);
  return (
    <div>
      <button className="铜钮" onClick={() => 设开(!开)}>
        {开 ? "收起" : "点开"}水位时间线（{rows.length}）
      </button>
      {开 && (
        <table style={{ marginTop: "0.5rem" }}>
          <thead>
            <tr>
              <th>事件号</th>
              <th>类型</th>
              <th>原因码</th>
              <th>世代</th>
              <th>接受版</th>
              <th>影子改写</th>
              <th>对齐快照</th>
              <th>发生时</th>
              <th>说明</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.事件号}>
                <td className="淡">{e.事件号}</td>
                <td className={e.事件类型 === "整拒" ? "坏" : e.事件类型 === "落戳" ? "好" : "铜"}>
                  {e.事件类型}
                </td>
                <td className="淡">{e.原因码 || "—"}</td>
                <td>{e.世代号 ?? "—"}</td>
                <td>{e.接受版 ?? "—"}</td>
                <td className={e.影子改写 ? "铜" : "淡"}>{e.影子改写 ? "改" : "未改"}</td>
                <td className="淡">{e.对齐态快照 || "—"}</td>
                <td className="淡">{e.发生时}</td>
                <td className="淡">{e.说明}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default function 页到达水位() {
  const [包, set包] = useState(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [search, setSearch] = useSearchParams();
  const 焦点设备 = search.get("设备键") || "";
  const reload = () =>
    get("/核证/到达水位")
      .then(set包)
      .catch((e) => setErr(String(e.message || e)));
  useEffect(() => {
    reload();
  }, []);

  const 演 = async (名) => {
    setMsg("");
    try {
      const r = await post(`/演示/late_rearrive/${encodeURIComponent(名)}`);
      const 末 = r.序列.at(-1).票;
      setMsg(`${名}：末票=${末.接收 ?? "—"}${末.水位原因码 ? "（" + 末.水位原因码 + "）" : ""} · 对齐=${r.影子台.对齐态}`);
    } catch (e) {
      setMsg(String(e));
    }
    await reload();
  };

  const 现场全 = 包?.现场 ?? [];
  const 现场 = 焦点设备 ? 现场全.filter((r) => r.设备键 === 焦点设备) : 现场全;
  return (
    <div>
      <h1 className="题">到达水位核证</h1>
      <p className="述">
        闸口「{包?.闸口 ?? "已齐再上报放行"}」· {包?.臂 ?? "戳表臂"}：已齐后同设备再报须可核到本设备现行水位戳，
        缺行/世代失效整拒且影子台一行不动。核证口给设备键、接受版、工单有无、valid 与最近拒收原因码。
        证据单写戳表一路，禁止与对齐账水位字段双写。
      </p>
      {err && <pre className="码">{err}</pre>}
      <div className="行">
        {场景们.map(([名, 词]) => (
          <button key={名} onClick={() => 演(名)}>
            {词}
          </button>
        ))}
        <button className="铜钮" onClick={reload}>
          刷新
        </button>
        {焦点设备 && (
          <button onClick={() => setSearch({})}>清除设备筛选（{焦点设备}）</button>
        )}
        {msg && <span className="讯">{msg}</span>}
      </div>

      <table>
        <thead>
          <tr>
            <th>设备键</th>
            <th>valid</th>
            <th>世代</th>
            <th>接受版</th>
            <th>工单有无</th>
            <th>水位时</th>
            <th>载荷哈希</th>
            <th>最近拒收原因码</th>
            <th>水位时间线</th>
          </tr>
        </thead>
        <tbody>
          {现场.map((r) => (
            <tr key={r.设备键}>
              <td>{r.设备键}</td>
              <td className={r.valid ? "好" : "坏"}>{r.valid ? "valid" : "失效"}</td>
              <td>{r.世代号}</td>
              <td>{r.接受版 ?? "—"}</td>
              <td className={r.工单有无 ? "铜" : "淡"}>{r.工单有无 ? `有（${r.工单状态}）` : "无"}</td>
              <td className="淡">{r.水位时 || "—"}</td>
              <td className="淡" style={{ fontFamily: "var(--mono)", fontSize: "0.72rem" }}>
                {r.载荷哈希 ? r.载荷哈希.slice(0, 16) + "…" : "—"}
              </td>
              <td className={r.最近拒收原因码 ? "坏" : "淡"}>
                {r.最近拒收原因码 || "—"}
                {r.最近拒收说明 && <div className="淡" style={{ maxWidth: "16rem" }}>{r.最近拒收说明}</div>}
              </td>
              <td>
                <时间线 rows={r.时间线} 默认开={r.设备键 === 焦点设备} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
