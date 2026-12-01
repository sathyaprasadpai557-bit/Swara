import React from "react";
import { LocalSessionRecord, LocalUser, computeLocalStats } from "../storage/localDb";

interface DashboardPageProps {
  user: LocalUser;
  sessions: LocalSessionRecord[];
  isOnline: boolean;
  syncing: boolean;
  onSyncNow: () => void;
  onStartPractice: () => void;
  onOpenHistory: () => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  user,
  sessions,
  isOnline,
  syncing,
  onSyncNow,
  onStartPractice,
  onOpenHistory,
}) => {
  const stats = computeLocalStats(sessions);
  const pendingCount = sessions.filter((s) => s.synced === 0).length;
  const recent = sessions.slice(0, 6);
  const trendSessions = [...sessions.slice(0, 20)].reverse();

  const renderAccuracyTrendSvg = () => {
    if (trendSessions.length < 2) {
      return (
        <div style={{ padding: "24px 0", textAlign: "center", color: "#B8AECF", fontSize: "0.88rem" }}>
          Complete at least 2 practice sessions to visualize your accuracy trend.
        </div>
      );
    }

    const w = 520;
    const h = 165;
    const padX = 28;
    const padY = 18;
    const toX = (i: number) => padX + (i / (trendSessions.length - 1)) * (w - padX * 2);
    const toY = (acc: number) => padY + ((100 - Math.max(0, Math.min(100, acc))) / 100) * (h - padY * 2);

    const pointsD = trendSessions
      .map((s, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(s.accuracyPercent).toFixed(1)}`)
      .join(" ");

    return (
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: "165px", display: "block" }}>
        {[25, 50, 75, 100].map((v) => {
          const y = toY(v);
          return (
            <g key={v}>
              <line x1={padX} y1={y} x2={w - padX} y2={y} stroke="rgba(184,174,207,0.14)" strokeWidth="1" />
              <text x={2} y={y + 3} fill="#9E93B8" fontSize="9">{v}%</text>
            </g>
          );
        })}
        <path d={pointsD} fill="none" stroke="#E9B44C" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        {trendSessions.map((s, i) => (
          <circle
            key={s.clientSyncId}
            cx={toX(i)}
            cy={toY(s.accuracyPercent)}
            r="3.8"
            fill="#20D9F2"
            stroke="#100B20"
            strokeWidth="1.2"
          />
        ))}
      </svg>
    );
  };

  return (
    <div style={{ display: "grid", gap: "16px" }}>
      <div className="ss-card" style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "12px" }}>
        <div>
          <h2 className="serif" style={{ margin: "0 0 4px 0", fontSize: "1.45rem" }}>
            Namaskaram, {user.fullName}
          </h2>
          <div style={{ fontSize: "0.86rem", color: "#B8AECF" }}>
            Preferred Shruti: <strong style={{ color: "#E9B44C" }}>{user.preferredShruti}</strong> • Weekly Average Accuracy:{" "}
            <strong style={{ color: "#4ADE80" }}>{stats.weeklyAvgAccuracy}%</strong>
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
          <span
            className="pill"
            style={{
              background: isOnline ? "rgba(74, 222, 128, 0.14)" : "rgba(255, 181, 71, 0.14)",
              color: isOnline ? "#4ADE80" : "#FFB547",
              border: `1px solid ${isOnline ? "#4ADE80" : "#FFB547"}`,
            }}
          >
            {isOnline ? "Online" : "Offline Mode"} • {pendingCount} pending sync
          </span>

          {!user.isOfflineGuest && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onSyncNow}
              disabled={syncing || !isOnline}
            >
              {syncing ? "Syncing..." : "Sync Now"}
            </button>
          )}

          <button type="button" className="btn btn-primary" onClick={onStartPractice}>
            Start Practice
          </button>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="metric-card">
          <div className="metric-label">Total Sessions</div>
          <div className="metric-val">{stats.totalSessions}</div>
          <div className="metric-sub">{stats.weeklySessions} this week</div>
        </div>
        <div className="metric-card">
          <div className="metric-label">Avg Accuracy</div>
          <div className="metric-val">{stats.avgAccuracy}%</div>
          <div className="metric-sub">All recorded notes</div>
        </div>
        <div className="metric-card">
          <div className="metric-label">Best Accuracy</div>
          <div className="metric-val">{stats.bestAccuracy}%</div>
          <div className="metric-sub">Personal record</div>
        </div>
        <div className="metric-card">
          <div className="metric-label">Practice Time</div>
          <div className="metric-val">{stats.totalPracticeTimeStr}</div>
          <div className="metric-sub">{stats.weeklyDurationMin}m this week</div>
        </div>
        <div className="metric-card">
          <div className="metric-label">Practice Streak</div>
          <div className="metric-val">{stats.currentStreakDays}d</div>
          <div className="metric-sub">{stats.activeDays7d} active / 7d</div>
        </div>
      </div>

      <div className="split-grid">
        <div className="ss-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
            <h3 className="serif" style={{ margin: 0, fontSize: "1.15rem", color: "#E9B44C" }}>
              Accuracy Trends
            </h3>
            <span style={{ fontSize: "0.76rem", color: "#B8AECF" }}>Last {trendSessions.length} sessions</span>
          </div>
          {renderAccuracyTrendSvg()}
        </div>

        <div className="ss-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
            <h3 className="serif" style={{ margin: 0, fontSize: "1.15rem", color: "#E9B44C" }}>
              Recent Practice History
            </h3>
            <button
              type="button"
              onClick={onOpenHistory}
              style={{ background: "none", border: "none", color: "#20D9F2", cursor: "pointer", fontWeight: 700, fontSize: "0.82rem" }}
            >
              View All
            </button>
          </div>

          {recent.length === 0 ? (
            <div style={{ color: "#B8AECF", fontSize: "0.88rem", padding: "18px 0" }}>
              No practice sessions recorded yet. Open Practice to sing your first Swara.
            </div>
          ) : (
            <div style={{ display: "grid", gap: "8px" }}>
              {recent.map((row) => (
                <div
                  key={row.clientSyncId}
                  className="ss-card-indigo"
                  style={{ padding: "10px 12px", display: "grid", gap: "6px" }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                    <div>
                      <strong style={{ color: "#F7F1E8" }}>{row.targetSwara}</strong>
                      <span style={{ color: "#B8AECF", fontSize: "0.78rem", marginLeft: "6px" }}>
                        {row.shruti}
                      </span>
                    </div>
                    <div style={{ fontWeight: 800, color: row.accuracyPercent >= 80 ? "#4ADE80" : row.accuracyPercent >= 55 ? "#FFB547" : "#F87171" }}>
                      {row.accuracyPercent.toFixed(1)}%
                    </div>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", color: "#B8AECF" }}>
                    <span>{new Date(row.timestamp).toLocaleString()}</span>
                    <span>{row.synced === 1 ? "Synced" : "Local Pending"}</span>
                  </div>
                  {row.audioBase64 && (
                    <audio
                      controls
                      preload="none"
                      src={`data:audio/wav;base64,${row.audioBase64}`}
                      style={{ width: "100%", height: "32px" }}
                    />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
