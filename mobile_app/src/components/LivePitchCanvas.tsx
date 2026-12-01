import React, { useEffect, useRef } from "react";
import { LivePitchPoint } from "../audio/pitchEngine";
import { SwaraGridItem } from "../constants/swara";

interface LivePitchCanvasProps {
  waveform: Float32Array | null;
  points: LivePitchPoint[];
  swaraGrid: SwaraGridItem[];
  tonicHz: number;
  targetHz: number | null;
  targetSwaraLabel: string;
  isFreePractice: boolean;
}

export const LivePitchCanvas: React.FC<LivePitchCanvasProps> = ({
  waveform,
  points,
  swaraGrid,
  tonicHz,
  targetHz,
  targetSwaraLabel,
  isFreePractice,
}) => {
  const waveRef = useRef<HTMLCanvasElement | null>(null);
  const pitchRef = useRef<HTMLCanvasElement | null>(null);

  // Draw live vocal waveform
  useEffect(() => {
    const canvas = waveRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    ctx.fillStyle = "#0F0A1C";
    ctx.fillRect(0, 0, width, height);

    ctx.strokeStyle = "rgba(184, 174, 207, 0.16)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, height / 2);
    ctx.lineTo(width, height / 2);
    ctx.stroke();

    if (!waveform || waveform.length === 0) return;

    ctx.strokeStyle = "#20D9F2";
    ctx.lineWidth = 2;
    ctx.beginPath();
    const step = Math.max(1, Math.floor(waveform.length / width));
    for (let x = 0; x < width; x++) {
      const sample = waveform[Math.min(waveform.length - 1, x * step)] ?? 0;
      const y = height / 2 + sample * (height * 0.42);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }, [waveform]);

  // Draw real-time YIN Swara Pitch Contour
  useEffect(() => {
    const canvas = pitchRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    const padLeft = 56;
    const padRight = 16;
    const padTop = 18;
    const padBottom = 26;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;

    ctx.fillStyle = "#0F0A1C";
    ctx.fillRect(0, 0, width, height);

    const minSemi = -4;
    const maxSemi = 16;
    const yForSemi = (semi: number) => {
      const clamped = Math.max(minSemi, Math.min(maxSemi, semi));
      return padTop + ((maxSemi - clamped) / (maxSemi - minSemi)) * plotH;
    };

    // Swara horizontal guide lines
    ctx.font = "600 10px sans-serif";
    ctx.textBaseline = "middle";
    for (const item of swaraGrid) {
      if (item.semitones < minSemi || item.semitones > maxSemi) continue;
      const y = yForSemi(item.semitones);
      ctx.strokeStyle = item.isTarget ? "rgba(255, 181, 71, 0.85)" : "rgba(184, 174, 207, 0.14)";
      ctx.lineWidth = item.isTarget ? 2 : 1;
      ctx.setLineDash(item.isTarget ? [6, 4] : []);
      ctx.beginPath();
      ctx.moveTo(padLeft, y);
      ctx.lineTo(width - padRight, y);
      ctx.stroke();

      ctx.fillStyle = item.isTarget ? "#FFB547" : "#9E93B8";
      ctx.fillText(item.symbol, 8, y);
    }
    ctx.setLineDash([]);

    // Tolerance band (+-25 cents around target)
    if (!isFreePractice && targetHz && targetHz > 0) {
      const targetSemi = 12 * Math.log2(targetHz / tonicHz);
      const yTop = yForSemi(targetSemi + 0.25);
      const yBot = yForSemi(targetSemi - 0.25);
      ctx.fillStyle = "rgba(74, 222, 128, 0.12)";
      ctx.fillRect(padLeft, yTop, plotW, Math.max(2, yBot - yTop));
    }

    const visible = points.slice(-140);
    if (visible.length === 0) {
      ctx.fillStyle = "#9E93B8";
      ctx.font = "500 12px sans-serif";
      ctx.fillText("Tap Start Recording and sing a steady note...", padLeft + 12, height / 2);
      return;
    }

    const startTime = visible[0].time;
    const endTime = Math.max(startTime + 4, visible[visible.length - 1].time);
    const span = Math.max(4, endTime - startTime);

    const xForTime = (t: number) => padLeft + ((t - startTime) / span) * plotW;

    ctx.lineWidth = 2.6;
    let started = false;
    ctx.beginPath();
    for (const pt of visible) {
      if (!pt.voiced || pt.displayFreq <= 0) {
        started = false;
        continue;
      }
      const x = xForTime(pt.time);
      const y = yForSemi(pt.semitones);
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.strokeStyle = "#20D9F2";
    ctx.stroke();

    // Draw latest voiced point halo
    for (let i = visible.length - 1; i >= 0; i--) {
      const last = visible[i];
      if (!last.voiced || last.displayFreq <= 0) continue;
      const lx = xForTime(last.time);
      const ly = yForSemi(last.semitones);
      const absCents = Math.abs(last.cents);
      const dotColor = isFreePractice
        ? "#20D9F2"
        : absCents <= 20
        ? "#4ADE80"
        : absCents <= 45
        ? "#FFB547"
        : "#F87171";
      ctx.fillStyle = dotColor;
      ctx.beginPath();
      ctx.arc(lx, ly, 5.5, 0, Math.PI * 2);
      ctx.fill();
      break;
    }

    ctx.fillStyle = "#B8AECF";
    ctx.font = "600 10px sans-serif";
    ctx.fillText(
      isFreePractice ? "Free Practice Contour (Real-Time YIN)" : `Target: ${targetSwaraLabel}`,
      padLeft,
      height - 10
    );
  }, [points, swaraGrid, tonicHz, targetHz, targetSwaraLabel, isFreePractice]);

  return (
    <div style={{ display: "grid", gap: "12px" }}>
      <div className="ss-card-indigo" style={{ padding: "12px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "6px", fontSize: "0.78rem", color: "#B8AECF" }}>
          <span style={{ fontWeight: 700, color: "#E9B44C" }}>LIVE VOCAL WAVEFORM</span>
          <span>Real Microphone Input</span>
        </div>
        <canvas
          ref={waveRef}
          width={680}
          height={90}
          style={{ width: "100%", height: "86px", borderRadius: "10px", display: "block" }}
        />
      </div>

      <div className="ss-card-indigo" style={{ padding: "12px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "6px", fontSize: "0.78rem", color: "#B8AECF" }}>
          <span style={{ fontWeight: 700, color: "#E9B44C" }}>LIVE SWARA PITCH CONTOUR</span>
          <span>Madhya Sthayi Reference</span>
        </div>
        <canvas
          ref={pitchRef}
          width={680}
          height={250}
          style={{ width: "100%", height: "235px", borderRadius: "10px", display: "block" }}
        />
      </div>
    </div>
  );
};
