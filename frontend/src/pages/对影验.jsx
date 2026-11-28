import React, { useEffect, useState } from "react";
import { get } from "../api.js";

export default function 对影验() {
  const [rows, setRows] = useState([]);
  const [展开, set展开] = useState({});
  const 刷 = () => get("/对影验").then(setRows);
  useEffect(() => {
    刷();
  }, []);
  return (
    <div>
      <h2 className="题">对影验</h2>
      <p className="述">
        影子已齐、无在途/积压、凭证与最近轮一致 → 通过。列出的差异键回溯到水位戳接受版字段集：
        每条差异带水位接受版/世代、戳内接受值与当前期望值，与水位同源可查。
      </p>
      <div className="行">
        <button className="主钮" onClick={刷}>
          重验
        </button>
      </div>
      <table>
        <thead>
          <tr>
            <th>设备</th>
            <th>结果</th>
            <th>对齐</th>
            <th>水位世代/接受版</th>
            <th>差异键（回溯水位接受版）</th>
            <th>在线</th>
            <th>指纹</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <React.Fragment key={r.设备键}>
              <tr>
                <td>
                  {r.别名}
                  <div className="淡">{r.设备键}</div>
                </td>
                <td className={r.通过 ? "好" : "坏"}>{r.通过 ? "通过" : "未过"}</td>
                <td>{r.对齐态}</td>
                <td className="淡">
                  {r.水位世代号 ?? "—"} / {r.水位接受版 ?? "—"}
                  <div>{r.水位时 || ""}</div>
                </td>
                <td>
                  {r.差异键?.length ? (
                    <>
                      <button className="铜钮" onClick={() => set展开((m) => ({ ...m, [r.设备键]: !m[r.设备键] }))}>
                        {展开[r.设备键] ? "收起" : "展开"} {r.差异键.length} 个差异键
                      </button>
                      {展开[r.设备键] && (
                        <table style={{ marginTop: "0.5rem" }}>
                          <thead>
                            <tr>
                              <th>键</th>
                              <th>性质</th>
                              <th>水位接受版</th>
                              <th>戳内接受值</th>
                              <th>期望现值</th>
                            </tr>
                          </thead>
                          <tbody>
                            {r.差异键.map((d) => (
                              <tr key={d.键}>
                                <td>{d.键}</td>
                                <td className="铜">{d.性质}</td>
                                <td className="淡">
                                  v{d.水位接受版} · 世代{d.水位世代号}
                                </td>
                                <td className="淡">{JSON.stringify(d.接受载荷值)}</td>
                                <td className="坏">{JSON.stringify(d.期望现值)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      )}
                    </>
                  ) : (
                    <span className="淡">无差异</span>
                  )}
                </td>
                <td>{r.在线}</td>
                <td className="淡">{r.凭证指纹}</td>
                <td className="淡">{r.说明}</td>
              </tr>
            </React.Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
