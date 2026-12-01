import { detectClosestSwaraAndNote } from "../constants/swara";

export interface LivePitchPoint {
  time: number;
  freq: number;
  displayFreq: number;
  semitones: number;
  cents: number;
  swara: string;
  voiced: boolean;
}

export interface OfflineEvaluationReport {
  targetSwaraLabel: string;
  targetHz: number;
  tonicHz: number;
  isValidAttempt: boolean;
  userAlertMessage: string;
  evidenceReason: string;
  detectedSwara: string;
  detectedWesternNote: string;
  pitchAccuracyPercent: number | null;
  pitchDifferenceCents: number | null;
  meanAbsoluteCents: number | null;
  centsStabilityStd: number | null;
  representativeHz: number | null;
  simpleResult: string;
  simpleStability: string;
  pitchDirection: string | null;
  voicedDurationSeconds: number;
  timestampsSeconds: number[];
  centsContour: Array<number | null>;
  feedbackMessage: string;
}

export function computeMedian(arr: number[]): number {
  if (!arr.length) return 0;
  const sorted = [...arr].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 !== 0 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

/**
 * Real-time YIN pitch detection on actual microphone PCM buffer.
 */
export function detectPitchYin(
  buffer: Float32Array,
  sampleRate: number
): { voiced: boolean; freq: number; confidence: number } {
  const n = buffer.length;
  if (n < 64 || sampleRate <= 0) {
    return { voiced: false, freq: 0, confidence: 0 };
  }

  let sumSq = 0;
  for (let i = 0; i < n; i++) {
    sumSq += buffer[i] * buffer[i];
  }
  const rms = Math.sqrt(sumSq / n);
  // Gate below ~ -42 dBFS ambient noise
  if (rms < 0.008) {
    return { voiced: false, freq: 0, confidence: 0 };
  }

  const minFreq = 65.0;
  const maxFreq = 1100.0;
  const minPeriod = Math.max(2, Math.floor(sampleRate / maxFreq));
  const maxPeriod = Math.min(Math.floor(n / 2), Math.ceil(sampleRate / minFreq));
  if (maxPeriod <= minPeriod + 2) {
    return { voiced: false, freq: 0, confidence: 0 };
  }

  const yinBuffer = new Float32Array(maxPeriod);
  for (let tau = minPeriod; tau < maxPeriod; tau++) {
    let diffSum = 0;
    for (let i = 0; i < maxPeriod; i++) {
      const d = buffer[i] - buffer[i + tau];
      diffSum += d * d;
    }
    yinBuffer[tau] = diffSum;
  }

  yinBuffer[0] = 1;
  let runningSum = 0;
  for (let tau = 1; tau < maxPeriod; tau++) {
    runningSum += yinBuffer[tau];
    yinBuffer[tau] = (yinBuffer[tau] * tau) / (runningSum || 1);
  }

  const threshold = 0.15;
  let tauFound = -1;
  for (let tau = minPeriod; tau < maxPeriod; tau++) {
    if (yinBuffer[tau] < threshold) {
      while (tau + 1 < maxPeriod && yinBuffer[tau + 1] < yinBuffer[tau]) {
        tau++;
      }
      tauFound = tau;
      break;
    }
  }

  if (tauFound === -1) {
    let minVal = 1;
    let minTau = -1;
    for (let tau = minPeriod; tau < maxPeriod; tau++) {
      if (yinBuffer[tau] < minVal) {
        minVal = yinBuffer[tau];
        minTau = tau;
      }
    }
    if (minTau !== -1 && minVal < 0.25) {
      tauFound = minTau;
    } else {
      return { voiced: false, freq: 0, confidence: 0 };
    }
  }

  let betterTau = tauFound;
  if (tauFound > minPeriod && tauFound < maxPeriod - 1) {
    const s0 = yinBuffer[tauFound - 1];
    const s1 = yinBuffer[tauFound];
    const s2 = yinBuffer[tauFound + 1];
    const denom = 2 * (2 * s1 - s2 - s0);
    if (denom !== 0) {
      betterTau = tauFound + (s2 - s0) / denom;
    }
  }

  const freq = sampleRate / betterTau;
  if (!Number.isFinite(freq) || freq < minFreq || freq > maxFreq) {
    return { voiced: false, freq: 0, confidence: 0 };
  }

  const confidence = Math.max(0, Math.min(1, 1 - yinBuffer[tauFound]));
  return { voiced: true, freq, confidence };
}

/**
 * Validate and evaluate sustained swara intonation from real recorded pitch trajectory.
 * Mirrors input_validation.py and evaluation.py.
 */
export function evaluateSwaraRecording(
  points: LivePitchPoint[],
  targetHz: number | null,
  tonicHz: number,
  targetSwaraLabel: string,
  isFreePractice: boolean
): OfflineEvaluationReport {
  if (!points.length) {
    return {
      targetSwaraLabel,
      targetHz: targetHz ?? 0,
      tonicHz,
      isValidAttempt: false,
      userAlertMessage: "No audio frames recorded.",
      evidenceReason: "Empty recording buffer.",
      detectedSwara: "Unknown",
      detectedWesternNote: "N/A",
      pitchAccuracyPercent: null,
      pitchDifferenceCents: null,
      meanAbsoluteCents: null,
      centsStabilityStd: null,
      representativeHz: null,
      simpleResult: "Unable to Analyse",
      simpleStability: "N/A",
      pitchDirection: null,
      voicedDurationSeconds: 0,
      timestampsSeconds: [],
      centsContour: [],
      feedbackMessage: "Unable to analyse this audio. Please record a clear, steady swara.",
    };
  }

  // Build contiguous sustained segments (allowing 1-frame micro-gap)
  interface Segment {
    points: LivePitchPoint[];
    duration: number;
  }
  const segments: Segment[] = [];
  let current: LivePitchPoint[] = [];
  let gap = 0;

  for (const pt of points) {
    if (pt.voiced && pt.freq > 0) {
      current.push(pt);
      gap = 0;
    } else if (current.length > 0) {
      gap++;
      if (gap > 1) {
        const dur = current[current.length - 1].time - current[0].time;
        segments.push({ points: current, duration: dur });
        current = [];
        gap = 0;
      }
    }
  }
  if (current.length > 0) {
    const dur = current[current.length - 1].time - current[0].time;
    segments.push({ points: current, duration: dur });
  }

  const voicedPoints = points.filter((p) => p.voiced && p.freq > 0);
  const totalTime = Math.max(0.1, points[points.length - 1].time - points[0].time);
  const voicedDuration =
    voicedPoints.length > 1
      ? Math.max(
          0,
          (voicedPoints.length / points.length) * totalTime
        )
      : 0;

  if (voicedPoints.length < 4 || voicedDuration < 0.4) {
    return {
      targetSwaraLabel,
      targetHz: targetHz ?? 0,
      tonicHz,
      isValidAttempt: false,
      userAlertMessage: "Unable to analyse this audio. Please record a clear, steady swara.",
      evidenceReason: `Insufficient voiced audio (${voicedDuration.toFixed(2)}s detected; hold at least 0.5s).`,
      detectedSwara: "Unknown",
      detectedWesternNote: "N/A",
      pitchAccuracyPercent: null,
      pitchDifferenceCents: null,
      meanAbsoluteCents: null,
      centsStabilityStd: null,
      representativeHz: null,
      simpleResult: "Unable to Analyse",
      simpleStability: "N/A",
      pitchDirection: null,
      voicedDurationSeconds: Math.round(voicedDuration * 100) / 100,
      timestampsSeconds: points.map((p) => p.time),
      centsContour: points.map(() => null),
      feedbackMessage: "Please sing closer to the microphone and hold the note steadily.",
    };
  }

  const longest = segments.sort((a, b) => b.duration - a.duration)[0];
  if (!longest || longest.duration < 0.5) {
    return {
      targetSwaraLabel,
      targetHz: targetHz ?? 0,
      tonicHz,
      isValidAttempt: false,
      userAlertMessage: "Unable to analyse this audio. Please record a clear, steady swara.",
      evidenceReason: "Fragmented pitch or brief speech detected instead of a sustained swara.",
      detectedSwara: "Unknown",
      detectedWesternNote: "N/A",
      pitchAccuracyPercent: null,
      pitchDifferenceCents: null,
      meanAbsoluteCents: null,
      centsStabilityStd: null,
      representativeHz: null,
      simpleResult: "Unable to Analyse",
      simpleStability: "N/A",
      pitchDirection: null,
      voicedDurationSeconds: Math.round(voicedDuration * 100) / 100,
      timestampsSeconds: points.map((p) => p.time),
      centsContour: points.map(() => null),
      feedbackMessage: "Try holding a single continuous swara without pauses.",
    };
  }

  const segFreqs = longest.points.map((p) => p.freq);
  const repHz = computeMedian(segFreqs);
  const closest = detectClosestSwaraAndNote(repHz, tonicHz);

  const effectiveTargetHz =
    isFreePractice || !targetHz || targetHz <= 0
      ? repHz / Math.pow(2, closest.centsOffset / 1200.0)
      : targetHz;

  const segCents = segFreqs.map((f) => 1200.0 * Math.log2(f / effectiveTargetHz));
  const meanAbsCents = segCents.reduce((s, c) => s + Math.abs(c), 0) / segCents.length;
  const repCents = computeMedian(segCents);
  const meanCents = segCents.reduce((s, c) => s + c, 0) / segCents.length;
  const centsStd =
    segCents.length > 1
      ? Math.sqrt(
          segCents.reduce((s, c) => s + Math.pow(c - meanCents, 2), 0) / (segCents.length - 1)
        )
      : 0;

  let simpleStability = "Needs Improvement";
  if (centsStd <= 8.0) simpleStability = "Excellent";
  else if (centsStd <= 20.0) simpleStability = "Good";

  let pitchDirection = "In Tune (On Target)";
  if (repCents > 10.0) pitchDirection = "Sharp (Above Target)";
  else if (repCents < -10.0) pitchDirection = "Flat (Below Target)";

  const centsContour: Array<number | null> = points.map((p) =>
    p.voiced && p.freq > 0 ? 1200.0 * Math.log2(p.freq / effectiveTargetHz) : null
  );

  let accuracyScore: number | null = null;
  let simpleResult = `Detected ${closest.swara}`;
  let feedbackMessage = "";

  if (isFreePractice || !targetHz || targetHz <= 0) {
    const conf = Math.round(Math.max(0, Math.min(100, 100 - centsStd * 2.0)) * 10) / 10;
    accuracyScore = conf;
    feedbackMessage = `Free Practice: Detected ${closest.swara} (${closest.westernNote}) at ${repHz.toFixed(1)} Hz with ±${centsStd.toFixed(1)} cents stability.`;
  } else {
    const combinedPenalty = meanAbsCents * 0.8 + centsStd * 0.2;
    accuracyScore = Math.round(Math.max(0, Math.min(100, 100 - combinedPenalty)) * 10) / 10;
    if (accuracyScore >= 90.0) simpleResult = "Excellent";
    else if (accuracyScore >= 75.0) simpleResult = "Good";
    else simpleResult = "Needs Improvement";

    if (Math.abs(repCents) <= 10.0) {
      feedbackMessage = `Accurate intonation! Your pitch center is within ${Math.abs(repCents).toFixed(1)} cents of target.`;
    } else if (repCents > 10.0) {
      feedbackMessage = `Pitch settled ${Math.abs(repCents).toFixed(1)} cents sharp (above target).`;
    } else {
      feedbackMessage = `Pitch settled ${Math.abs(repCents).toFixed(1)} cents flat (below target).`;
    }
  }

  return {
    targetSwaraLabel: isFreePractice ? `Auto-Detected: ${closest.swara}` : targetSwaraLabel,
    targetHz: Math.round(effectiveTargetHz * 100) / 100,
    tonicHz,
    isValidAttempt: true,
    userAlertMessage: "",
    evidenceReason: "",
    detectedSwara: closest.swara,
    detectedWesternNote: closest.westernNote,
    pitchAccuracyPercent: accuracyScore,
    pitchDifferenceCents: Math.round(repCents * 10) / 10,
    meanAbsoluteCents: Math.round(meanAbsCents * 10) / 10,
    centsStabilityStd: Math.round(centsStd * 10) / 10,
    representativeHz: Math.round(repHz * 10) / 10,
    simpleResult,
    simpleStability,
    pitchDirection,
    voicedDurationSeconds: Math.round(longest.duration * 100) / 100,
    timestampsSeconds: points.map((p) => p.time),
    centsContour,
    feedbackMessage,
  };
}

/**
 * Downsample Float32 PCM and encode as mono 16-bit WAV base64 string for local SQLite replay.
 */
export function encodeWavBase64(chunks: Float32Array[], sampleRate: number): string {
  let total = 0;
  for (const c of chunks) total += c.length;
  if (total === 0) return "";

  const pcm = new Float32Array(total);
  let offset = 0;
  for (const c of chunks) {
    pcm.set(c, offset);
    offset += c.length;
  }

  const buffer = new ArrayBuffer(44 + pcm.length * 2);
  const view = new DataView(buffer);
  const writeStr = (pos: number, str: string) => {
    for (let i = 0; i < str.length; i++) view.setUint8(pos + i, str.charCodeAt(i));
  };

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + pcm.length * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, pcm.length * 2, true);

  let pos = 44;
  for (let i = 0; i < pcm.length; i++, pos += 2) {
    const s = Math.max(-1, Math.min(1, pcm[i]));
    view.setInt16(pos, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }

  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

export function playReferenceTone(
  ctx: AudioContext,
  freq: number,
  durationSec = 2.0,
  onEnded?: () => void
): () => void {
  if (ctx.state === "suspended") {
    void ctx.resume();
  }
  const now = ctx.currentTime;
  const master = ctx.createGain();
  master.gain.setValueAtTime(0.0001, now);
  master.gain.linearRampToValueAtTime(0.26, now + 0.25);
  master.gain.setValueAtTime(0.26, Math.max(now + 0.25, now + durationSec - 0.35));
  master.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);

  const osc1 = ctx.createOscillator();
  osc1.type = "sine";
  osc1.frequency.setValueAtTime(freq, now);
  osc1.connect(master);

  const osc2 = ctx.createOscillator();
  osc2.type = "sine";
  osc2.frequency.setValueAtTime(freq * 2, now);
  const g2 = ctx.createGain();
  g2.gain.setValueAtTime(0.16, now);
  osc2.connect(g2);
  g2.connect(master);

  master.connect(ctx.destination);
  osc1.start(now);
  osc2.start(now);
  osc1.stop(now + durationSec);
  osc2.stop(now + durationSec);

  const tid = globalThis.setTimeout(() => {
    onEnded?.();
  }, durationSec * 1000);

  return () => {
    globalThis.clearTimeout(tid);
    try {
      osc1.stop();
      osc2.stop();
      osc1.disconnect();
      osc2.disconnect();
      master.disconnect();
    } catch {
      // ignore already stopped
    }
  };
}

export function playCueBeep(ctx: AudioContext, freq: number, durationSec = 0.09, volume = 0.24): void {
  if (ctx.state === "suspended") {
    void ctx.resume();
  }
  const now = ctx.currentTime;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = "sine";
  osc.frequency.setValueAtTime(freq, now);
  gain.gain.setValueAtTime(volume, now);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start(now);
  osc.stop(now + durationSec);
}

/**
 * Downmix multi-channel PCM arrays into a single mono Float32Array.
 */
export function mixChannelsToMono(channels: Float32Array[]): Float32Array {
  if (!channels.length) return new Float32Array(0);
  if (channels.length === 1) return channels[0];
  const length = channels[0].length;
  const mono = new Float32Array(length);
  const count = channels.length;
  for (let i = 0; i < length; i++) {
    let sum = 0;
    for (let ch = 0; ch < count; ch++) {
      sum += channels[ch][i] ?? 0;
    }
    mono[i] = sum / count;
  }
  return mono;
}

/**
 * Downsample mono Float32 PCM (capped at maxSeconds) so local SQLite WAV storage stays compact.
 */
export function downsampleMonoPcm(
  samples: Float32Array,
  fromRate: number,
  targetRate = 16000,
  maxSeconds = 30
): { pcm: Float32Array; sampleRate: number } {
  const cappedLen = Math.min(samples.length, Math.floor(fromRate * maxSeconds));
  if (fromRate <= targetRate || cappedLen === 0) {
    return { pcm: samples.subarray(0, cappedLen), sampleRate: fromRate };
  }
  const ratio = fromRate / targetRate;
  const outLen = Math.max(1, Math.floor(cappedLen / ratio));
  const out = new Float32Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const idx = Math.min(cappedLen - 1, Math.floor(i * ratio));
    out[i] = samples[idx];
  }
  return { pcm: out, sampleRate: targetRate };
}

/**
 * Analyze decoded mono PCM singing audio using real YIN pitch detection and Swara evaluation.
 * Never returns simulated values or mock analysis.
 */
export function analyzeAudioPcm(
  samples: Float32Array,
  sampleRate: number,
  targetHz: number | null,
  tonicHz: number,
  targetSwaraLabel: string,
  isFreePractice: boolean
): {
  points: LivePitchPoint[];
  report: OfflineEvaluationReport;
  waveformPreview: Float32Array;
} {
  const windowSize = 2048;
  if (!samples || samples.length < windowSize || sampleRate <= 0) {
    const report = evaluateSwaraRecording([], targetHz, tonicHz, targetSwaraLabel, isFreePractice);
    return {
      points: [],
      report,
      waveformPreview: samples?.subarray(0, Math.min(samples.length, windowSize)) ?? new Float32Array(0),
    };
  }

  // Analyze up to 120 seconds safely to keep mobile CPU/memory responsive
  const maxSamples = Math.min(samples.length, Math.floor(sampleRate * 120));
  const hopSize = Math.max(256, Math.round(sampleRate * 0.04));
  const points: LivePitchPoint[] = [];

  for (let start = 0; start + windowSize <= maxSamples; start += hopSize) {
    const frame = samples.subarray(start, start + windowSize);
    const timeSec = start / sampleRate;
    const det = detectPitchYin(frame, sampleRate);

    let swaraName = "--";
    let displayFreq = 0;
    let semitones = 0;
    let cents = 0;

    if (det.voiced && det.freq > 0) {
      const closest = detectClosestSwaraAndNote(det.freq, tonicHz);
      swaraName = closest.swara;

      let f = det.freq;
      while (f < tonicHz * 0.78 && f > 0) f *= 2;
      while (f > tonicHz * 2.25) f /= 2;
      displayFreq = f;
      semitones = 12 * Math.log2(displayFreq / tonicHz);

      if (targetHz && targetHz > 0) {
        cents = 1200 * Math.log2(det.freq / targetHz);
      } else {
        cents = closest.centsOffset;
      }
    }

    points.push({
      time: timeSec,
      freq: det.freq,
      displayFreq,
      semitones,
      cents,
      swara: swaraName,
      voiced: det.voiced,
    });
  }

  const midOffset = Math.max(0, Math.min(maxSamples - windowSize, Math.floor(maxSamples / 3)));
  const waveformPreview = samples.slice(midOffset, midOffset + windowSize);
  const report = evaluateSwaraRecording(points, targetHz, tonicHz, targetSwaraLabel, isFreePractice);
  return { points, report, waveformPreview };
}
