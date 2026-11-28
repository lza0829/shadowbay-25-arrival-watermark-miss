import React, { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { get, post } from "../api.js";

export default function 影子台() {
  const [rows, setRows] = useState([]);
  const [水位, set水位] = useState([]);
  const [展开, set展开] = useState({});
  const [msg, setMsg] = useState("");
  const 刷 = async () => {
    const [s, w] = await Promise.all([get("/影子台"), get("/核证/到达水位")]);
    setRows(s);
    set水位(w.现场 ?? []);
  };
  useEffect(() => {
    刷();
  }, []);
  const 水位map = Object.fromEntries(水位.map((w) => [w.设备键, w]));
  const 演 = async (口, 词) => {
    try {
      const r = await post(口);
      const 末 = r.序列.at(-1).票;
      setMsg(`${词}：末票接收=${末.接收 ?? "—"} · 对齐态=${r.影子台.对齐态}`);
    } catch (e) {
      setMsg(String(e));
    }
    await 刷();
  };
  const 演水位 = async (名, 词) => {
    try {
      const r = await post(`/演示/late_rearrive/${encodeURIComponent(名)}`);
      const 末 = r.序列.at(-1).票;
      setMsg(`${词}：末票=${末.接收 ?? "—"}${末.水位原因码 ? "（" + 末.水位原因码 + "）" : ""} · 对齐=${r.影子台.对齐态}`);
      set展开((m) => ({ ...m, [r.影子台.设备键]: true }));
    } catch (e) {
      setMsg(String(e));
    }
    await 刷();
  };
  const 跳水位 = (键) => {
    set展开((m) => ({ ...m, [键]: true }));
  };
  return (
    <div>
      <h2 className="题">影子台</h2>
      <p className="述">
        期望与上报 JSON 全等才算已齐；上报版落后即晚到——载荷全等按「等价可齐」收纳标已齐，不全等则拒收且对齐态不变。
        已齐生效后同设备再报须过到达水位戳闸：缺戳/世代失效整拒、影子不改。侧栏可按设备展开水位到达时刻与接受版。
      </p>
      <div className="行">
        <button className="主钮" onClick={() => post("/演示/期望").then(刷)}>
          写入期望
        </button>
        <button className="铜钮" onClick={() => post("/演示/上报").then(刷)}>
          回声上报
        </button>
        <button onClick={() => 演("/演示/晚到同载荷", "抬版同载荷·旧版全等")}>
          夹具：抬版同载荷
        </button>
        <button onClick={() => 演("/演示/晚到改载荷", "抬版改载荷·旧版拒收")}>
          夹具：抬版改载荷
        </button>
        <button onClick={() => 演水位("已齐抹戳再报", "已齐→抹水位→再报")}>
          夹具：抹戳再报整拒
        </button>
        <button onClick={() => 演水位("水位世代更替", "工单换世代")}>
          夹具：水位世代更替
        </button>
        <button onClick={刷}>刷新</button>
        {msg && <span className="讯">{msg}</span>}
      </div>
      <table>
        <thead>
          <tr>
            <th>设备</th>
            <th>对齐</th>
            <th>期望版</th>
            <th>上报版</th>
            <th>水位到达时刻 / 接受版</th>
            <th>晚到标记</th>
            <th>拒收说明</th>
            <th>期望</th>
            <th>上报</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const w = 水位map[r.设备键];
            const 开 = 展开[r.设备键];
            return (
              <React.Fragment key={r.设备键}>
                <tr>
                  <td>
                    {r.别名 || r.设备键}
                    <div className="淡">{r.设备键}</div>
                  </td>
                  <td className={r.对齐态 === "已齐" ? "好" : "坏"}>{r.对齐态}</td>
                  <td>{r.期望版}</td>
                  <td>{r.上报版}</td>
                  <td>
                    {w ? (
                      <>
                        <div className={w.valid ? "好" : "坏"}>
                          {w.水位时 || "无现行戳"} · 接受版 {w.接受版 ?? "—"} · 世代 {w.世代号}
                        </div>
                        <div className="行" style={{ marginBottom: 0 }}>
                          <button className="铜钮" onClick={() => 跳水位(r.设备键)}>
                            {开 ? "收起水位详情" : "行内展开"}
                          </button>
                          {r.对齐态 === "已齐" && (
                            <NavLink
                              className="铜钮"
                              style={{ textDecoration: "none", fontSize: "0.82rem" }}
                              to={`/到达水位?设备键=${encodeURIComponent(r.设备键)}`}
                            >
                              跳水位详情
                            </NavLink>
                          )}
                        </div>
                        {w.最近拒收原因码 && (
                          <div className="坏" style={{ fontSize: "0.78rem" }}>
                            {w.最近拒收原因码}
                          </div>
                        )}
                      </>
                    ) : (
                      <span className="淡">—</span>
                    )}
                  </td>
                  <td className={r.晚到标记 ? "铜" : "淡"}>{r.晚到标记 || "—"}</td>
                  <td className={r.拒收说明 ? "坏" : "淡"}>{r.拒收说明 || "—"}</td>
                  <td className="淡">{r.期望载荷}</td>
                  <td className="淡">{r.上报载荷}</td>
                </tr>
                {w && 开 && (
                  <tr>
                    <td colSpan={9} style={{ background: "rgba(28,33,41,0.7)" }}>
                      <div className="淡" style={{ marginBottom: "0.4rem" }}>
                        设备 {r.设备键} 的水位时间线（按设备展开 · valid={String(w.valid)} ·
                        工单{w.工单有无 ? `有（${w.工单状态} ${w.工单号}）` : "无"}）
                      </div>
                      <table>
                        <thead>
                          <tr>
                            <th>事件</th>
                            <th>类型</th>
                            <th>原因码</th>
                            <th>世代</th>
                            <th>接受版</th>
                            <th>影子改写</th>
                            <th>发生时</th>
                            <th>说明</th>
                          </tr>
                        </thead>
                        <tbody>
                          {w.时间线.map((e) => (
                            <tr key={e.事件号}>
                              <td className="淡">{e.事件号}</td>
                              <td className={e.事件类型 === "整拒" ? "坏" : e.事件类型 === "落戳" ? "好" : "铜"}>
                                {e.事件类型}
                              </td>
                              <td className="淡">{e.原因码 || "—"}</td>
                              <td>{e.世代号 ?? "—"}</td>
                              <td>{e.接受版 ?? "—"}</td>
                              <td className={e.影子改写 ? "铜" : "淡"}>{e.影子改写 ? "改" : "未改"}</td>
                              <td className="淡">{e.发生时}</td>
                              <td className="淡">{e.说明}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </td>
                  </tr>
                )}
              </React.Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
