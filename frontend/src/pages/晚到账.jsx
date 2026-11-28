import React, { useEffect, useState } from "react";
import { get } from "../api.js";

export default function 晚到账() {
  const [rows, setRows] = useState([]);
  const 刷 = () => get("/晚到账").then(setRows);
  useEffect(() => {
    刷();
  }, []);
  return (
    <div>
      <h2 className="题">晚到账</h2>
      <p className="述">
        每次晚到判定都进账可审计：晚到收纳与拒收必居其一，禁止无记录丢上报；
        账行带上报版快照与当时的期望版快照、双侧载荷留痕。
      </p>
      <div className="行">
        <button className="主钮" onClick={刷}>
          刷新
        </button>
        <span className="讯">共 {rows.length} 行</span>
      </div>
      <table>
        <thead>
          <tr>
            <th>账号</th>
            <th>设备</th>
            <th>接收</th>
            <th>上报版</th>
            <th>期望版快照</th>
            <th>对齐态</th>
            <th>说明</th>
            <th>入帐时</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.账号}>
              <td className="淡">{r.账号}</td>
              <td>{r.设备键}</td>
              <td className={r.接收 === "拒收" ? "坏" : "铜"}>{r.接收}</td>
              <td>{r.上报版}</td>
              <td>{r.期望版快照}</td>
              <td className={r.对齐态 === "已齐" ? "好" : "坏"}>{r.对齐态}</td>
              <td className="淡">{r.说明}</td>
              <td className="淡">{r.入帐时}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
