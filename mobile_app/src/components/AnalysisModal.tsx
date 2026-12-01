import React from "react";
import { OfflineEvaluationReport } from "../audio/pitchEngine";

interface AnalysisModalProps {
  report: OfflineEvaluationReport;
  shrutiLabel: string;
  onPracticeAgain: () => void;
  onClose: () => void;
}

export const AnalysisModal: React.FC<AnalysisModalProps> = ({
  report,
  shrutiLabel,
  onPracticeAgain,
  onClose,
}) => {
  const accuracy = report.pitchAccuracyPercent ?? 0;
  const ringColor = !report.isValidAttempt
    ? "#F87171"
    : accuracy >= 80
    ? "#4ADE80"
    : accuracy >= 55
    ? "#FFB547"
    : "#F87171";

  // Build SVG contour polyline
  const renderContourChart = () => {
    const rawPts = report.centsContour;
    if (!rawPts || rawPts.length < 2 || rawPts.every((c) => c == null)) {
      return (
        <div style={{ fontSize: "0.84rem", color: "#B8AECF", padding: "16px 0", textAlign: "center" }}>
          Not enough sustained frames to plot contour.
        </div>
      );
    }

    const w = 520;
    const h = 150;
    const padX = 28;
    const padY = 16;
    const minC = -80;
    const maxC = 80;
    const toX = (i: number) => padX + (i / (rawPts.length - 1)) * (w - padX * 2);
    const toY = (c: number) => {
      const clamped = Math.max(minC, Math.min(maxC, c));
      return padY + ((maxC - clamped) / (maxC - minC)) * (h - padY * 2);
    };

    const segs: string[] = [];
    let drawing = false;
    rawPts.forEach((c, idx) => {
      if (c == null) {
        drawing = false;
        return;
      }
      segs.push(`${!drawing ? "M" : "L"}${toX(idx).toFixed(1)},${toY(c).toFixed(1)}`);
      drawing = true;
    });
    const d = segs.join(" ");

    const yZero = toY(0);
    const yBandTop = toY(20);
    const yBandBot = toY(-20);

    return (
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: "145px", display: "block" }}>
        <rect x={padX} y={yBandTop} width={w - padX * 2} height={yBandBot - yBandTop} fill="rgba(74, 222, 128, 0.1)" rx="4" />
        <line x1={padX} y1={yZero} x2={w - padX} y2={yZero} stroke="#E9B44C" strokeDasharray="4 4" strokeWidth="1.2" />
        <path d={d} fill="none" stroke="#20D9F2" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        <text x={4} y={yZero + 4} fill="#E9B44C" fontSize="10" fontWeight="700">0c</text>
      </svg>
    );
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Swara Analysis Result">
      <div className="modal-card">
        <div style={{ textAlign: "center", marginBottom: "14px" }}>
          <div style={{ fontSize: "0.78rem", color: "#E9B44C", fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" }}>
            Swara Analysis Result • {shrutiLabel}
          </div>
          <h2 className="serif" style={{ margin: "6px 0 8px 0", fontSize: "1.45rem" }}>
            {report.targetSwaraLabel}
          </h2>
          <span
            className="pill"
            style={{
              background: "rgba(32, 217, 242, 0.12)",
              color: ringColor,
              border: `1px solid ${ringColor}`,
            }}
          >
            {report.simpleResult} • {report.simpleStability}
          </span>
        </div>

        <div style={{ display: "flex", justifyContent: "center", margin: "12px 0 18px 0" }}>
          <div
            style={{
              width: "128px",
              height: "128px",
              borderRadius: "50%",
              padding: "8px",
              background: `conic-gradient(${ringColor} ${Math.min(100, Math.max(0, accuracy)) * 3.6}deg, rgba(184,174,207,0.18) 0deg)`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <div
              style={{
                width: "100%",
                height: "100%",
                borderRadius: "50%",
                background: "#100B20",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <div style={{ fontSize: "1.65rem", fontWeight: 800, color: "#F7F1E8" }}>
                {accuracy.toFixed(1)}%
              </div>
              <div style={{ fontSize: "0.7rem", color: "#B8AECF", textTransform: "uppercase", letterSpacing: "0.06em" }}>
                Accuracy
              </div>
            </div>
          </div>
        </div>

        {!report.isValidAttempt && (
          <div
            style={{
              background: "rgba(248, 113, 113, 0.14)",
              border: "1px solid #F87171",
              borderRadius: "12px",
              padding: "10px 12px",
              marginBottom: "14px",
              fontSize: "0.86rem",
              color: "#FECACA",
            }}
          >
            <strong>{report.userAlertMessage}:</strong> {report.evidenceReason}
          </div>
        )}

        <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "10px", marginBottom: "14px" }}>
          <div className="ss-card-indigo" style={{ padding: "12px" }}>
            <div className="metric-label">Detected Note</div>
            <div style={{ fontWeight: 700, fontSize: "1rem" }}>{report.detectedSwara}</div>
            <div className="metric-sub">
              {report.representativeHz != null
                ? `${report.representativeHz.toFixed(2)} Hz (${report.detectedWesternNote})`
                : report.detectedWesternNote}
            </div>
          </div>
          <div className="ss-card-indigo" style={{ padding: "12px" }}>
            <div className="metric-label">Pitch Deviation</div>
            <div style={{ fontWeight: 700, fontSize: "1rem" }}>
              {report.pitchDifferenceCents != null
                ? `${report.pitchDifferenceCents > 0 ? "+" : ""}${report.pitchDifferenceCents.toFixed(1)} cents`
                : "N/A"}
            </div>
            <div className="metric-sub">{report.pitchDirection ?? "N/A"}</div>
          </div>
          <div className="ss-card-indigo" style={{ padding: "12px" }}>
            <div className="metric-label">Pitch Stability</div>
            <div style={{ fontWeight: 700, fontSize: "1rem" }}>
              {report.centsStabilityStd != null
                ? `±${report.centsStabilityStd.toFixed(1)} cents`
                : "N/A"}
            </div>
            <div className="metric-sub">{report.simpleStability}</div>
          </div>
          <div className="ss-card-indigo" style={{ padding: "12px" }}>
            <div className="metric-label">Note Duration</div>
            <div style={{ fontWeight: 700, fontSize: "1rem" }}>
              {report.voicedDurationSeconds.toFixed(2)} sec
            </div>
            <div className="metric-sub">
              {report.targetHz ? `Target: ${report.targetHz.toFixed(2)} Hz` : "Free Practice"}
            </div>
          </div>
        </div>

        <div className="ss-card-indigo" style={{ padding: "12px", marginBottom: "14px" }}>
          <div className="metric-label" style={{ marginBottom: "4px" }}>Pitch Deviation Contour (Cents)</div>
          {renderContourChart()}
          <div style={{ fontSize: "0.85rem", color: "#D6CEF0", marginTop: "6px" }}>
            {report.feedbackMessage}
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
          <button type="button" className="btn btn-primary" onClick={onPracticeAgain}>
            Practice Again
          </button>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
