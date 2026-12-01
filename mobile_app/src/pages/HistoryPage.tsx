import React, { useMemo, useState } from "react";
import { LocalSessionRecord } from "../storage/localDb";

interface HistoryPageProps {
  sessions: LocalSessionRecord[];
  onDeleteSession: (session: LocalSessionRecord) => Promise<void>;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({ sessions, onDeleteSession }) => {
  const [swaraFilter, setSwaraFilter] = useState<string>("All");
  const [query, setQuery] = useState<string>("");

  const swaraOptions = useMemo(() => {
    const unique = Array.from(new Set(sessions.map((s) => s.targetSwara))).sort();
    return ["All", ...unique];
  }, [sessions]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sessions.filter((s) => {
      if (swaraFilter !== "All" && s.targetSwara !== swaraFilter) return false;
      if (!q) return true;
      return (
        s.targetSwara.toLowerCase().includes(q) ||
        s.shruti.toLowerCase().includes(q) ||
        s.resultLabel.toLowerCase().includes(q)
      );
    });
  }, [sessions, swaraFilter, query]);

  return (
    <div style={{ display: "grid", gap: "14px" }}>
      <div className="ss-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "12px" }}>
          <h2 className="serif" style={{ margin: 0, fontSize: "1.35rem" }}>
            Practice History
          </h2>
          <span style={{ fontSize: "0.82rem", color: "#B8AECF" }}>
            Showing {filtered.length} of {sessions.length} recordings
          </span>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
          <div>
            <label className="ss-label" htmlFor="hist-filter">Filter by Swara</label>
            <select
              id="hist-filter"
              className="ss-select"
              value={swaraFilter}
              onChange={(e) => setSwaraFilter(e.target.value)}
            >
              {swaraOptions.map((opt) => (
                <option key={opt} value={opt}>{opt}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="ss-label" htmlFor="hist-search">Search</label>
            <input
              id="hist-search"
              className="ss-input"
              type="search"
              placeholder="Swara, shruti, result..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="ss-card" style={{ textAlign: "center", color: "#B8AECF", padding: "28px 16px" }}>
          No matching practice sessions found.
        </div>
      ) : (
        <div style={{ display: "grid", gap: "10px" }}>
          {filtered.map((s) => (
            <div key={s.clientSyncId} className="ss-card" style={{ padding: "14px", display: "grid", gap: "8px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "10px" }}>
                <div>
                  <div style={{ fontWeight: 800, fontSize: "1.02rem" }}>{s.targetSwara}</div>
                  <div style={{ fontSize: "0.8rem", color: "#B8AECF" }}>
                    {s.shruti} {s.swaraVariant ? `• ${s.swaraVariant}` : ""}
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div
                    style={{
                      fontWeight: 800,
                      fontSize: "1.1rem",
                      color: s.accuracyPercent >= 80 ? "#4ADE80" : s.accuracyPercent >= 55 ? "#FFB547" : "#F87171",
                    }}
                  >
                    {s.accuracyPercent.toFixed(1)}%
                  </div>
                  <span
                    className="pill"
                    style={{
                      marginTop: "2px",
                      background: s.synced === 1 ? "rgba(74,222,128,0.12)" : "rgba(255,181,71,0.12)",
                      color: s.synced === 1 ? "#4ADE80" : "#FFB547",
                    }}
                  >
                    {s.synced === 1 ? "Synced" : "Local"}
                  </span>
                </div>
              </div>

              <div style={{ display: "flex", flexWrap: "wrap", gap: "12px", fontSize: "0.8rem", color: "#D6CEF0" }}>
                <span>Detected: {s.detectedHz.toFixed(1)} Hz</span>
                <span>
                  Deviation: {s.pitchDiffCents > 0 ? "+" : ""}
                  {s.pitchDiffCents.toFixed(1)}c
                </span>
                <span>Stability: ±{s.stabilityStd.toFixed(1)}c</span>
                <span>Duration: {s.durationSec.toFixed(1)}s</span>
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                <span style={{ fontSize: "0.75rem", color: "#9E93B8" }}>
                  {new Date(s.timestamp).toLocaleString()} • {s.resultLabel}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ minHeight: "36px", padding: "6px 12px", fontSize: "0.8rem", borderColor: "rgba(248,113,113,0.45)", color: "#FECACA" }}
                  onClick={() => onDeleteSession(s)}
                >
                  Delete
                </button>
              </div>

              {s.audioBase64 && (
                <audio
                  controls
                  preload="none"
                  src={`data:audio/wav;base64,${s.audioBase64}`}
                  style={{ width: "100%", height: "34px" }}
                />
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
