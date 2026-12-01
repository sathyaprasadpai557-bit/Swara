import React, { useMemo } from "react";
import { LocalSessionRecord, computeLocalStats } from "../storage/localDb";

interface ProgressPageProps {
  sessions: LocalSessionRecord[];
}

export const ProgressPage: React.FC<ProgressPageProps> = ({ sessions }) => {
  const stats = computeLocalStats(sessions);
  const chronological = useMemo(() => [...sessions.slice(0, 30)].reverse(), [sessions]);

  const swaraBreakdown = useMemo(() => {
    const groups: Record<string, { count: number; totalAcc: number; bestAcc: number }> = {};
    for (const s of sessions) {
      if (!groups[s.targetSwara]) {
        groups[s.targetSwara] = { count: 0, totalAcc: 0, bestAcc: 0 };
      }
      groups[s.targetSwara].count += 1;
      groups[s.targetSwara].totalAcc += s.accuracyPercent;
      groups[s.targetSwara].bestAcc = Math.max(groups[s.targetSwara].bestAcc, s.accuracyPercent);
    }
    return Object.entries(groups)
      .map(([swara, g]) => ({
        swara,
        count: g.count,
        avgAccuracy: Math.round((g.totalAcc / g.count) * 10) / 10,
        bestAccuracy: Math.round(g.bestAcc * 10) / 10,
      }))
      .sort((a, b) => b.count - a.count);
  }, [sessions]);

  const renderTrendChart = (
    title: string,
    color: string,
    maxVal: number,
    unit: string,
    getVal: (s: LocalSessionRecord) => number
  ) => {
    if (chronological.length < 2) {
      return (
        <div className="ss-card">
          <h3 className="serif" style={{ margin: "0 0 8px 0", color: "#E9B44C", fontSize: "1.1rem" }}>
            {title}
          </h3>
          <div style={{ color: "#B8AECF", fontSize: "0.86rem", padding: "18px 0", textAlign: "center" }}>
            Record at least 2 sessions to view this progress chart.
          </div>
        </div>
      );
    }

    const w = 520;
    const h = 155;
    const padX = 32;
    const padY = 16;
    const toX = (i: number) => padX + (i / (chronological.length - 1)) * (w - padX * 2);
    const toY = (v: number) => padY + ((maxVal - Math.max(0, Math.min(maxVal, v))) / maxVal) * (h - padY * 2);
    const d = chronological
      .map((s, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(getVal(s)).toFixed(1)}`)
      .join(" ");

    return (
      <div className="ss-card">
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "8px" }}>
          <h3 className="serif" style={{ margin: 0, color: "#E9B44C", fontSize: "1.1rem" }}>
            {title}
          </h3>
          <span style={{ fontSize: "0.75rem", color: "#B8AECF" }}>Last {chronological.length} notes</span>
        </div>
        <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: "155px", display: "block" }}>
          {[0, 0.5, 1].map((frac) => {
            const val = maxVal * frac;
            const y = toY(val);
            return (
              <g key={frac}>
                <line x1={padX} y1={y} x2={w - padX} y2={y} stroke="rgba(184,174,207,0.14)" />
                <text x={2} y={y + 3} fill="#9E93B8" fontSize="9">
                  {Math.round(val)}{unit}
                </text>
              </g>
            );
          })}
          <path d={d} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
    );
  };

  return (
    <div style={{ display: "grid", gap: "16px" }}>
      <div className="ss-card">
        <h2 className="serif" style={{ margin: "0 0 6px 0", fontSize: "1.35rem" }}>
          Progress & Swara Mastery
        </h2>
        <div style={{ fontSize: "0.86rem", color: "#B8AECF" }}>
          Total: <strong style={{ color: "#F7F1E8" }}>{stats.totalSessions} sessions</strong> • Avg Accuracy:{" "}
          <strong style={{ color: "#4ADE80" }}>{stats.avgAccuracy}%</strong> • Total Practice Time:{" "}
          <strong style={{ color: "#E9B44C" }}>{stats.totalPracticeTimeStr}</strong>
        </div>
      </div>

      <div className="split-grid">
        {renderTrendChart("Accuracy Progress (%)", "#E9B44C", 100, "%", (s) => s.accuracyPercent)}
        {renderTrendChart("Pitch Stability Deviation (cents, lower is steadier)", "#20D9F2", 60, "c", (s) => s.stabilityStd)}
      </div>

      <div className="ss-card">
        <h3 className="serif" style={{ margin: "0 0 12px 0", color: "#E9B44C", fontSize: "1.15rem" }}>
          Swara Breakdown
        </h3>
        {swaraBreakdown.length === 0 ? (
          <div style={{ color: "#B8AECF", fontSize: "0.88rem" }}>
            No Swara statistics available yet.
          </div>
        ) : (
          <div style={{ display: "grid", gap: "10px" }}>
            {swaraBreakdown.map((item) => (
              <div key={item.swara} className="ss-card-indigo" style={{ padding: "12px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "6px" }}>
                  <strong>{item.swara}</strong>
                  <span style={{ fontSize: "0.84rem", color: "#E9B44C", fontWeight: 700 }}>
                    {item.avgAccuracy}% avg ({item.count} {item.count === 1 ? "session" : "sessions"})
                  </span>
                </div>
                <div style={{ height: "8px", borderRadius: "999px", background: "rgba(184,174,207,0.16)", overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${Math.min(100, item.avgAccuracy)}%`,
                      height: "100%",
                      background: item.avgAccuracy >= 80 ? "#4ADE80" : item.avgAccuracy >= 55 ? "#FFB547" : "#F87171",
                    }}
                  />
                </div>
                <div style={{ fontSize: "0.75rem", color: "#B8AECF", marginTop: "4px" }}>
                  Best recorded: {item.bestAccuracy}%
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
