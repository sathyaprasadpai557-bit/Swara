import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  LivePitchPoint,
  OfflineEvaluationReport,
  analyzeAudioPcm,
  detectPitchYin,
  downsampleMonoPcm,
  encodeWavBase64,
  evaluateSwaraRecording,
  mixChannelsToMono,
  playCueBeep,
  playReferenceTone,
} from "../audio/pitchEngine";
import { AnalysisModal } from "../components/AnalysisModal";
import { LivePitchCanvas } from "../components/LivePitchCanvas";
import {
  CARNATIC_KATTAI_MAP,
  CARNATIC_SWARAS_AND_VARIANTS,
  FREE_PRACTICE_OPTION,
  calculateTargetFrequency,
  detectClosestSwaraAndNote,
  getCarnaticSwaraGrid,
  normalizeShrutiLabel,
} from "../constants/swara";
import { LocalPreferences, LocalSessionRecord, LocalUser, insertLocalSession } from "../storage/localDb";

interface PracticePageProps {
  user: LocalUser;
  preferences: LocalPreferences;
  onUpdateSettings: (preferredShruti: string, preferences: LocalPreferences) => void;
  onSessionSaved: (session: LocalSessionRecord) => Promise<void>;
}

type RecStatus = "idle" | "countin" | "recording" | "paused";

const SHRUTI_KEYS = Object.keys(CARNATIC_KATTAI_MAP);
const SWARA_KEYS = [...Object.keys(CARNATIC_SWARAS_AND_VARIANTS), FREE_PRACTICE_OPTION];
const SUPPORTED_AUDIO_EXTENSIONS = [".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".webm", ".3gp", ".amr"];

function formatAudioDuration(sec: number): string {
  if (!Number.isFinite(sec) || sec <= 0) return "--";
  const mins = Math.floor(sec / 60);
  const rem = Math.round(sec % 60);
  return mins > 0 ? `${mins}m ${String(rem).padStart(2, "0")}s` : `${sec.toFixed(1)}s`;
}

export const PracticePage: React.FC<PracticePageProps> = ({
  user,
  preferences,
  onUpdateSettings,
  onSessionSaved,
}) => {
  const [shruti, setShruti] = useState<string>(normalizeShrutiLabel(user.preferredShruti));
  const [selectedSwara, setSelectedSwara] = useState<string>("Sa (Shadjam)");
  const [selectedVariantIdx, setSelectedVariantIdx] = useState<number>(0);
  const [countInEnabled, setCountInEnabled] = useState<boolean>(preferences.countInEnabled);
  const [countInSoundEnabled, setCountInSoundEnabled] = useState<boolean>(preferences.countInSoundEnabled);

  const [status, setStatus] = useState<RecStatus>("idle");
  const [countInBanner, setCountInBanner] = useState<string>("");
  const [micError, setMicError] = useState<string | null>(null);
  const [isPlayingRefTone, setIsPlayingRefTone] = useState<boolean>(false);

  const [waveform, setWaveform] = useState<Float32Array | null>(null);
  const [livePoints, setLivePoints] = useState<LivePitchPoint[]>([]);
  const [liveReadout, setLiveReadout] = useState<{
    freq: number;
    swara: string;
    cents: number;
    voiced: boolean;
  }>({ freq: 0, swara: "--", cents: 0, voiced: false });
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [modalReport, setModalReport] = useState<OfflineEvaluationReport | null>(null);

  // Offline audio file upload state
  const [uploadedFile, setUploadedFile] = useState<{
    name: string;
    durationSec: number;
    url: string;
    file: File;
  } | null>(null);
  const [isPlayingUpload, setIsPlayingUpload] = useState<boolean>(false);
  const [analyzingUpload, setAnalyzingUpload] = useState<boolean>(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Audio refs
  const audioCtxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const scriptNodeRef = useRef<ScriptProcessorNode | null>(null);
  const silentGainRef = useRef<GainNode | null>(null);
  const refToneStopRef = useRef<(() => void) | null>(null);
  const rafRef = useRef<number | null>(null);
  const countInTimerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const uploadAudioElRef = useRef<HTMLAudioElement | null>(null);

  // Mutable recording state refs
  const statusRef = useRef<RecStatus>("idle");
  const pcmChunksRef = useRef<Float32Array[]>([]);
  const sampleRateRef = useRef<number>(44100);
  const pitchPointsRef = useRef<LivePitchPoint[]>([]);
  const activeElapsedMsRef = useRef<number>(0);
  const segmentStartMsRef = useRef<number>(0);
  const lastUiTickRef = useRef<number>(0);

  const isFreePractice = selectedSwara === FREE_PRACTICE_OPTION;
  const variants = useMemo(
    () => (isFreePractice ? [] : CARNATIC_SWARAS_AND_VARIANTS[selectedSwara] ?? []),
    [isFreePractice, selectedSwara]
  );
  const activeVariant = variants[selectedVariantIdx] ?? variants[0];

  const tonicHz = CARNATIC_KATTAI_MAP[shruti]?.frequencyHz ?? 261.63;
  // Madhya Sthayi internal default (octaveOffset = 0)
  const targetHz = isFreePractice
    ? null
    : calculateTargetFrequency(tonicHz, activeVariant?.ratio ?? 1, 0);

  const targetSwaraLabel = isFreePractice
    ? FREE_PRACTICE_OPTION
    : activeVariant
    ? `${selectedSwara} — ${activeVariant.name}`
    : selectedSwara;

  const swaraGrid = useMemo(
    () => getCarnaticSwaraGrid(tonicHz, selectedSwara, targetHz),
    [tonicHz, selectedSwara, targetHz]
  );

  const setStatusSynced = (next: RecStatus) => {
    statusRef.current = next;
    setStatus(next);
  };

  const cleanupAudioGraph = () => {
    if (rafRef.current != null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (countInTimerRef.current != null) {
      window.clearInterval(countInTimerRef.current);
      countInTimerRef.current = null;
    }
    if (scriptNodeRef.current) {
      try { scriptNodeRef.current.disconnect(); } catch { /* noop */ }
      scriptNodeRef.current.onaudioprocess = null;
      scriptNodeRef.current = null;
    }
    if (analyserRef.current) {
      try { analyserRef.current.disconnect(); } catch { /* noop */ }
      analyserRef.current = null;
    }
    if (silentGainRef.current) {
      try { silentGainRef.current.disconnect(); } catch { /* noop */ }
      silentGainRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      if (refToneStopRef.current) refToneStopRef.current();
      cleanupAudioGraph();
      if (uploadAudioElRef.current) {
        uploadAudioElRef.current.pause();
        uploadAudioElRef.current = null;
      }
      if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
        audioCtxRef.current.close().catch(() => {});
      }
    };
  }, []);

  useEffect(() => {
    return () => {
      if (uploadedFile?.url) {
        URL.revokeObjectURL(uploadedFile.url);
      }
    };
  }, [uploadedFile]);

  const ensureAudioContext = async (): Promise<AudioContext> => {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!audioCtxRef.current || audioCtxRef.current.state === "closed") {
      audioCtxRef.current = new AudioCtx();
    }
    if (audioCtxRef.current.state === "suspended") {
      await audioCtxRef.current.resume();
    }
    return audioCtxRef.current;
  };

  const handleShrutiChange = (nextShruti: string) => {
    const normalized = normalizeShrutiLabel(nextShruti);
    setShruti(normalized);
    onUpdateSettings(normalized, { countInEnabled, countInSoundEnabled });
  };

  const handleCountInChange = (enabled: boolean) => {
    setCountInEnabled(enabled);
    onUpdateSettings(shruti, { countInEnabled: enabled, countInSoundEnabled });
  };

  const handleCountInSoundChange = (enabled: boolean) => {
    setCountInSoundEnabled(enabled);
    onUpdateSettings(shruti, { countInEnabled, countInSoundEnabled: enabled });
  };

  const handleToggleRefTone = async () => {
    if (isPlayingRefTone && refToneStopRef.current) {
      refToneStopRef.current();
      refToneStopRef.current = null;
      setIsPlayingRefTone(false);
      return;
    }
    try {
      const ctx = await ensureAudioContext();
      const freq = targetHz ?? tonicHz;
      setIsPlayingRefTone(true);
      refToneStopRef.current = playReferenceTone(ctx, freq, 2.6, () => {
        setIsPlayingRefTone(false);
        refToneStopRef.current = null;
      });
    } catch (err) {
      setIsPlayingRefTone(false);
      setMicError(err instanceof Error ? err.message : "Could not initialize audio playback.");
    }
  };

  const startTrackingLoop = () => {
    const analyser = analyserRef.current;
    const ctx = audioCtxRef.current;
    if (!analyser || !ctx) return;

    const frameBuf = new Float32Array(analyser.fftSize);

    const tick = () => {
      if (statusRef.current !== "recording") return;

      analyser.getFloatTimeDomainData(frameBuf);
      const now = performance.now();
      const totalMs = activeElapsedMsRef.current + (now - segmentStartMsRef.current);
      const timeSec = totalMs / 1000;

      const det = detectPitchYin(frameBuf, ctx.sampleRate);
      let swaraName = "--";
      let displayFreq = 0;
      let semitones = 0;
      let cents = 0;

      if (det.voiced && det.freq > 0) {
        const closest = detectClosestSwaraAndNote(det.freq, tonicHz);
        swaraName = closest.swara;

        // Display in Madhya Sthayi register so octave wraps cleanly like live studio graph
        let f = det.freq;
        while (f < tonicHz * 0.78 && f > 0) f *= 2;
        while (f > tonicHz * 2.25) f /= 2;
        displayFreq = f;
        semitones = 12 * Math.log2(displayFreq / tonicHz);

        if (targetHz && targetHz > 0) {
          const ratios = [0.5, 1, 2];
          let bestCents = 1200;
          for (const mult of ratios) {
            const c = 1200 * Math.log2((det.freq * mult) / targetHz);
            if (Math.abs(c) < Math.abs(bestCents)) bestCents = c;
          }
          cents = bestCents;
        } else {
          cents = closest.centsOffset;
        }
      }

      const pt: LivePitchPoint = {
        time: timeSec,
        freq: det.freq,
        displayFreq,
        semitones,
        cents,
        swara: swaraName,
        voiced: det.voiced,
      };
      pitchPointsRef.current.push(pt);

      // Update React state at ~18 Hz to keep Android UI butter smooth
      if (now - lastUiTickRef.current >= 55) {
        lastUiTickRef.current = now;
        setElapsedSec(timeSec);
        setWaveform(new Float32Array(frameBuf));
        setLivePoints([...pitchPointsRef.current]);
        setLiveReadout({
          freq: det.voiced ? det.freq : 0,
          swara: swaraName,
          cents,
          voiced: det.voiced,
        });
      }

      rafRef.current = requestAnimationFrame(tick);
    };

    rafRef.current = requestAnimationFrame(tick);
  };

  const beginCaptureStream = async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("Microphone API is unavailable on this device/browser.");
    }

    const ctx = await ensureAudioContext();
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: false,
        noiseSuppression: false,
        autoGainControl: false,
      },
    });
    streamRef.current = stream;
    sampleRateRef.current = ctx.sampleRate;

    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    analyserRef.current = analyser;

    const scriptNode = ctx.createScriptProcessor(2048, 1, 1);
    scriptNodeRef.current = scriptNode;
    const silentGain = ctx.createGain();
    silentGain.gain.value = 0;
    silentGainRef.current = silentGain;

    scriptNode.onaudioprocess = (ev) => {
      if (statusRef.current !== "recording") return;
      const input = ev.inputBuffer.getChannelData(0);
      pcmChunksRef.current.push(new Float32Array(input));
    };

    source.connect(analyser);
    source.connect(scriptNode);
    scriptNode.connect(silentGain);
    silentGain.connect(ctx.destination);
  };

  const handleStart = async () => {
    setMicError(null);
    setModalReport(null);
    pcmChunksRef.current = [];
    pitchPointsRef.current = [];
    activeElapsedMsRef.current = 0;
    setLivePoints([]);
    setElapsedSec(0);
    setLiveReadout({ freq: 0, swara: "--", cents: 0, voiced: false });

    try {
      await beginCaptureStream();
      const ctx = await ensureAudioContext();

      if (!countInEnabled) {
        setCountInBanner("");
        setStatusSynced("recording");
        segmentStartMsRef.current = performance.now();
        startTrackingLoop();
        return;
      }

      setStatusSynced("countin");
      const beats = [
        { text: "Reference Swara...", isBeep: false },
        { text: "Ready... 3", isBeep: true },
        { text: "2", isBeep: true },
        { text: "1", isBeep: true },
      ];
      let stepIdx = 0;
      const runBeat = () => {
        if (statusRef.current !== "countin") return;
        if (stepIdx >= beats.length) {
          if (countInTimerRef.current != null) {
            window.clearInterval(countInTimerRef.current);
            countInTimerRef.current = null;
          }
          if (countInSoundEnabled) playCueBeep(ctx, 880, 0.16, 0.24);
          setCountInBanner("Sing Now!");
          window.setTimeout(() => setCountInBanner(""), 1100);
          setStatusSynced("recording");
          segmentStartMsRef.current = performance.now();
          startTrackingLoop();
          return;
        }
        const b = beats[stepIdx++];
        setCountInBanner(b.text);
        if (countInSoundEnabled) {
          if (!b.isBeep) {
            playReferenceTone(ctx, targetHz ?? tonicHz, 0.72);
          } else {
            playCueBeep(ctx, 560, 0.11, 0.18);
          }
        }
      };

      runBeat();
      countInTimerRef.current = window.setInterval(runBeat, 760);
    } catch (err) {
      cleanupAudioGraph();
      setStatusSynced("idle");
      setCountInBanner("");
      setMicError(
        err instanceof Error
          ? `${err.message}. Please allow microphone access in Android App Settings if denied.`
          : "Microphone access failed."
      );
    }
  };

  const handlePauseOrResume = async () => {
    if (status === "recording") {
      activeElapsedMsRef.current += performance.now() - segmentStartMsRef.current;
      setStatusSynced("paused");
      if (rafRef.current != null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    } else if (status === "paused") {
      await ensureAudioContext();
      setStatusSynced("recording");
      segmentStartMsRef.current = performance.now();
      startTrackingLoop();
    }
  };

  const persistEvaluationResult = async (
    report: OfflineEvaluationReport,
    wavBase64: string
  ) => {
    if (report.isValidAttempt) {
      const clientSyncId =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `ss_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;

      const sessionRecord: LocalSessionRecord = {
        clientSyncId,
        userId: user.id,
        timestamp: new Date().toISOString(),
        targetSwara: isFreePractice ? report.detectedSwara : selectedSwara,
        swaraVariant: isFreePractice ? "Auto-Detect" : activeVariant?.name ?? "",
        shruti,
        targetHz,
        detectedHz: report.representativeHz ?? 0,
        accuracyPercent: report.pitchAccuracyPercent ?? 0,
        pitchDiffCents: report.pitchDifferenceCents ?? 0,
        stabilityStd: report.centsStabilityStd ?? 0,
        durationSec: report.voicedDurationSeconds,
        resultLabel: report.simpleResult,
        feedbackMessage: report.feedbackMessage,
        audioBase64: wavBase64 || undefined,
        synced: 0,
      };

      await insertLocalSession(sessionRecord);
      await onSessionSaved(sessionRecord);
    }
    setModalReport(report);
  };

  const handleStopAndAnalyze = async () => {
    if (status === "countin") {
      cleanupAudioGraph();
      setCountInBanner("");
      setStatusSynced("idle");
      return;
    }

    if (status === "recording") {
      activeElapsedMsRef.current += performance.now() - segmentStartMsRef.current;
    }

    setStatusSynced("idle");
    setCountInBanner("");
    cleanupAudioGraph();

    const points = [...pitchPointsRef.current];
    const report = evaluateSwaraRecording(
      points,
      targetHz,
      tonicHz,
      targetSwaraLabel,
      isFreePractice
    );
    const wavBase64 = report.isValidAttempt
      ? encodeWavBase64(pcmChunksRef.current, sampleRateRef.current)
      : "";
    await persistEvaluationResult(report, wavBase64);
  };

  const handleRemoveUploadedFile = () => {
    if (uploadAudioElRef.current) {
      uploadAudioElRef.current.pause();
      uploadAudioElRef.current = null;
    }
    setIsPlayingUpload(false);
    setUploadError(null);
    setUploadedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleUploadFileSelected = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploadError(null);
    setModalReport(null);

    if (file.size === 0) {
      setUploadError("The selected file is empty.");
      return;
    }

    const lowerName = file.name.toLowerCase();
    const hasAudioMime = file.type.startsWith("audio/");
    const hasAudioExt = SUPPORTED_AUDIO_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
    if (!hasAudioMime && !hasAudioExt) {
      setUploadError(
        "Unsupported file format. Please choose a WAV, MP3, M4A, AAC, OGG, or FLAC singing recording."
      );
      return;
    }

    if (uploadAudioElRef.current) {
      uploadAudioElRef.current.pause();
      uploadAudioElRef.current = null;
    }
    setIsPlayingUpload(false);

    const url = URL.createObjectURL(file);
    let durationSec = 0;

    // Read duration reliably offline using metadata or AudioContext decode fallback
    try {
      durationSec = await new Promise<number>((resolve) => {
        const probe = new Audio();
        probe.preload = "metadata";
        const cleanupProbe = () => {
          probe.onloadedmetadata = null;
          probe.onerror = null;
        };
        probe.onloadedmetadata = () => {
          const d = Number.isFinite(probe.duration) ? probe.duration : 0;
          cleanupProbe();
          resolve(d);
        };
        probe.onerror = () => {
          cleanupProbe();
          resolve(0);
        };
        probe.src = url;
      });
    } catch {
      durationSec = 0;
    }

    if (durationSec <= 0) {
      try {
        const ctx = await ensureAudioContext();
        const raw = await file.arrayBuffer();
        const decoded = await ctx.decodeAudioData(raw.slice(0));
        durationSec = decoded.duration;
      } catch {
        URL.revokeObjectURL(url);
        setUploadError(
          "Could not read or decode this audio file. It may be corrupted or an unsupported codec."
        );
        return;
      }
    }

    setUploadedFile({
      name: file.name,
      durationSec,
      url,
      file,
    });
  };

  const handleToggleUploadPlayback = async () => {
    if (!uploadedFile) return;
    setUploadError(null);
    if (!uploadAudioElRef.current || uploadAudioElRef.current.src !== uploadedFile.url) {
      const audioEl = new Audio(uploadedFile.url);
      audioEl.onended = () => setIsPlayingUpload(false);
      audioEl.onerror = () => {
        setIsPlayingUpload(false);
        setUploadError("Unable to play this audio format directly, but you can still tap Analyze Uploaded Audio.");
      };
      uploadAudioElRef.current = audioEl;
    }
    const el = uploadAudioElRef.current;
    if (isPlayingUpload) {
      el.pause();
      setIsPlayingUpload(false);
    } else {
      try {
        await el.play();
        setIsPlayingUpload(true);
      } catch {
        setIsPlayingUpload(false);
        setUploadError("Playback was blocked or unsupported on this device.");
      }
    }
  };

  const handleAnalyzeUploadedAudio = async () => {
    if (!uploadedFile) return;
    setUploadError(null);
    setAnalyzingUpload(true);
    try {
      if (uploadAudioElRef.current && isPlayingUpload) {
        uploadAudioElRef.current.pause();
        setIsPlayingUpload(false);
      }

      const raw = await uploadedFile.file.arrayBuffer();
      const ctx = await ensureAudioContext();
      let decoded: AudioBuffer;
      try {
        decoded = await ctx.decodeAudioData(raw.slice(0));
      } catch {
        throw new Error(
          "Unable to decode this audio file locally. Please try a valid WAV, MP3, M4A, AAC, OGG, or FLAC file."
        );
      }

      const channels: Float32Array[] = [];
      for (let ch = 0; ch < decoded.numberOfChannels; ch++) {
        channels.push(decoded.getChannelData(ch));
      }
      const mono = mixChannelsToMono(channels);

      const { points, report, waveformPreview } = analyzeAudioPcm(
        mono,
        decoded.sampleRate,
        targetHz,
        tonicHz,
        targetSwaraLabel,
        isFreePractice
      );

      setWaveform(waveformPreview);
      setLivePoints(points);
      setElapsedSec(decoded.duration);
      setLiveReadout({
        freq: report.representativeHz ?? 0,
        swara: report.isValidAttempt ? report.detectedSwara : "--",
        cents: report.pitchDifferenceCents ?? 0,
        voiced: report.isValidAttempt,
      });

      let wavBase64 = "";
      if (report.isValidAttempt) {
        const compacted = downsampleMonoPcm(mono, decoded.sampleRate, 16000, 30);
        wavBase64 = encodeWavBase64([compacted.pcm], compacted.sampleRate);
      }
      await persistEvaluationResult(report, wavBase64);
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Failed to analyze the selected audio file."
      );
    } finally {
      setAnalyzingUpload(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: "16px" }}>
      {/* Practice Configuration */}
      <div className="ss-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "12px" }}>
          <h2 className="serif" style={{ margin: 0, fontSize: "1.35rem" }}>
            Swara Practice Studio
          </h2>
          <span className="pill" style={{ background: "rgba(166, 108, 255, 0.16)", color: "#D6BCFA", border: "1px solid rgba(166, 108, 255, 0.45)" }}>
            Madhya Sthayi • {tonicHz.toFixed(2)} Hz Sa
          </span>
        </div>

        <div className="controls-row-3">
          <div>
            <label className="ss-label" htmlFor="shruti-select">Select Shruti / Tonic</label>
            <select
              id="shruti-select"
              className="ss-select"
              value={shruti}
              disabled={status !== "idle"}
              onChange={(e) => handleShrutiChange(e.target.value)}
            >
              {SHRUTI_KEYS.map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="ss-label" htmlFor="swara-select">Target Swara</label>
            <select
              id="swara-select"
              className="ss-select"
              value={selectedSwara}
              disabled={status !== "idle"}
              onChange={(e) => {
                setSelectedSwara(e.target.value);
                setSelectedVariantIdx(0);
              }}
            >
              {SWARA_KEYS.map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="ss-label" htmlFor="variant-select">Swara Variant</label>
            <select
              id="variant-select"
              className="ss-select"
              value={selectedVariantIdx}
              disabled={status !== "idle" || isFreePractice || variants.length <= 1}
              onChange={(e) => setSelectedVariantIdx(Number(e.target.value))}
            >
              {isFreePractice ? (
                <option value={0}>Auto-Detect Swara</option>
              ) : (
                variants.map((v, idx) => (
                  <option key={v.id} value={idx}>
                    {v.name} ({calculateTargetFrequency(tonicHz, v.ratio, 0).toFixed(1)} Hz)
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "12px", marginTop: "14px", paddingTop: "12px", borderTop: "1px solid var(--border)" }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "16px", fontSize: "0.9rem" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={countInEnabled}
                onChange={(e) => handleCountInChange(e.target.checked)}
                style={{ width: "18px", height: "18px", accentColor: "#E9B44C" }}
              />
              Enable Count-In
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={countInSoundEnabled}
                onChange={(e) => handleCountInSoundChange(e.target.checked)}
                style={{ width: "18px", height: "18px", accentColor: "#E9B44C" }}
              />
              Count-In Sound
            </label>
          </div>

          <button type="button" className="btn btn-secondary" onClick={handleToggleRefTone}>
            {isPlayingRefTone ? "Stop Reference Swara" : "Preview Target Swara"}
          </button>
        </div>
      </div>

      {/* Microphone & Upload Errors */}
      {micError && (
        <div
          style={{
            background: "rgba(248, 113, 113, 0.14)",
            border: "1px solid #F87171",
            borderRadius: "14px",
            padding: "12px 14px",
            color: "#FECACA",
            fontSize: "0.88rem",
          }}
        >
          <strong>Microphone Issue:</strong> {micError}
        </div>
      )}
      {uploadError && (
        <div
          style={{
            background: "rgba(248, 113, 113, 0.14)",
            border: "1px solid #F87171",
            borderRadius: "14px",
            padding: "12px 14px",
            color: "#FECACA",
            fontSize: "0.88rem",
          }}
        >
          <strong>Audio Upload Issue:</strong> {uploadError}
        </div>
      )}

      {/* Recorder + Upload + Info Row */}
      <div className="split-grid">
        <div className="ss-card" style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", textAlign: "center", gap: "14px" }}>
          {countInBanner && (
            <div style={{ fontSize: "1.45rem", fontWeight: 800, color: "#FFB547", letterSpacing: "0.04em" }}>
              {countInBanner}
            </div>
          )}

          <button
            type="button"
            onClick={status === "idle" ? handleStart : handleStopAndAnalyze}
            aria-label={status === "idle" ? "Start Microphone Recording" : "Stop and Analyze"}
            style={{
              width: "122px",
              height: "122px",
              borderRadius: "50%",
              border: `3px solid ${status === "recording" ? "#F87171" : "#E9B44C"}`,
              background:
                status === "recording"
                  ? "radial-gradient(circle, rgba(248,113,113,0.3) 0%, #19132D 75%)"
                  : "radial-gradient(circle, rgba(233,180,76,0.22) 0%, #19132D 75%)",
              color: "#F7F1E8",
              cursor: "pointer",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              boxShadow:
                status === "recording"
                  ? "0 0 28px rgba(248, 113, 113, 0.4)"
                  : "0 0 24px rgba(233, 180, 76, 0.24)",
            }}
          >
            <span style={{ fontSize: "1.8rem", lineHeight: 1 }}>{status === "idle" ? "🎙" : "■"}</span>
            <span style={{ fontSize: "0.75rem", fontWeight: 700, marginTop: "6px", textTransform: "uppercase" }}>
              {status === "idle" ? "Tap to Sing" : status === "countin" ? "Cancel" : "Stop"}
            </span>
          </button>

          <div style={{ fontSize: "0.92rem", color: "#B8AECF" }}>
            {status === "idle" && "Ready for microphone recording or audio file upload"}
            {status === "countin" && "Preparing count-in cue..."}
            {status === "recording" && (
              <span style={{ color: "#4ADE80", fontWeight: 700 }}>
                Listening ({elapsedSec.toFixed(1)}s)
              </span>
            )}
            {status === "paused" && (
              <span style={{ color: "#FFB547", fontWeight: 700 }}>
                Paused at {elapsedSec.toFixed(1)}s
              </span>
            )}
          </div>

          {(status === "recording" || status === "paused") && (
            <div style={{ display: "flex", gap: "10px", width: "100%", maxWidth: "320px" }}>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ flex: 1 }}
                onClick={handlePauseOrResume}
              >
                {status === "recording" ? "Pause" : "Resume"}
              </button>
              <button
                type="button"
                className="btn btn-primary"
                style={{ flex: 1 }}
                onClick={handleStopAndAnalyze}
              >
                Stop & Analyze
              </button>
            </div>
          )}

          {/* Offline Audio File Upload Control */}
          {status === "idle" && (
            <div style={{ width: "100%", paddingTop: "10px", borderTop: "1px solid var(--border)" }}>
              <input
                ref={fileInputRef}
                type="file"
                accept="audio/*"
                style={{ display: "none" }}
                onChange={handleUploadFileSelected}
              />
              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%" }}
                disabled={analyzingUpload}
                onClick={() => fileInputRef.current?.click()}
              >
                Upload Audio (WAV, MP3, M4A)
              </button>

              {uploadedFile && (
                <div
                  className="ss-card-indigo"
                  style={{ marginTop: "10px", padding: "12px", textAlign: "left", display: "grid", gap: "8px" }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                    <div style={{ fontWeight: 700, fontSize: "0.88rem", color: "#F7F1E8", wordBreak: "break-word" }}>
                      {uploadedFile.name}
                    </div>
                    <span className="pill" style={{ background: "rgba(32, 217, 242, 0.14)", color: "#20D9F2", flexShrink: 0 }}>
                      {formatAudioDuration(uploadedFile.durationSec)}
                    </span>
                  </div>

                  <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      style={{ flex: 1, minHeight: "38px", padding: "6px 10px", fontSize: "0.82rem" }}
                      onClick={handleToggleUploadPlayback}
                    >
                      {isPlayingUpload ? "Pause" : "Play"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      style={{ minHeight: "38px", padding: "6px 12px", fontSize: "0.82rem", color: "#FECACA", borderColor: "rgba(248,113,113,0.45)" }}
                      disabled={analyzingUpload}
                      onClick={handleRemoveUploadedFile}
                    >
                      Remove
                    </button>
                  </div>

                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ width: "100%" }}
                    disabled={analyzingUpload}
                    onClick={handleAnalyzeUploadedAudio}
                  >
                    {analyzingUpload ? "Analyzing Uploaded Audio..." : "Analyze Uploaded Audio"}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Target Frequency Info + Live Accuracy Card */}
        <div style={{ display: "grid", gap: "12px" }}>
          <div className="ss-card-indigo">
            <div className="metric-label">Target Frequency Information</div>
            <div style={{ fontSize: "1.18rem", fontWeight: 800, color: "#F7F1E8" }}>
              {targetSwaraLabel}
            </div>
            <div style={{ fontSize: "0.9rem", color: "#E9B44C", marginTop: "4px", fontWeight: 700 }}>
              {targetHz ? `${targetHz.toFixed(2)} Hz` : `Auto-Detect around ${tonicHz.toFixed(2)} Hz`}
            </div>
            <div style={{ fontSize: "0.8rem", color: "#B8AECF", marginTop: "4px" }}>
              Shruti: {shruti} • Acceptable Zone: ±20 cents
            </div>
          </div>

          <div className="ss-card-indigo">
            <div className="metric-label">Live Accuracy Analysis</div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "8px", marginTop: "6px" }}>
              <div>
                <div style={{ fontSize: "0.72rem", color: "#B8AECF" }}>Detected</div>
                <div style={{ fontSize: "1rem", fontWeight: 800, color: "#20D9F2" }}>
                  {liveReadout.voiced ? liveReadout.swara : "--"}
                </div>
              </div>
              <div>
                <div style={{ fontSize: "0.72rem", color: "#B8AECF" }}>Pitch</div>
                <div style={{ fontSize: "1rem", fontWeight: 800 }}>
                  {liveReadout.voiced ? `${liveReadout.freq.toFixed(1)} Hz` : "--"}
                </div>
              </div>
              <div>
                <div style={{ fontSize: "0.72rem", color: "#B8AECF" }}>Deviation</div>
                <div
                  style={{
                    fontSize: "1rem",
                    fontWeight: 800,
                    color: !liveReadout.voiced
                      ? "#B8AECF"
                      : Math.abs(liveReadout.cents) <= 20
                      ? "#4ADE80"
                      : Math.abs(liveReadout.cents) <= 45
                      ? "#FFB547"
                      : "#F87171",
                  }}
                >
                  {liveReadout.voiced
                    ? `${liveReadout.cents > 0 ? "+" : ""}${liveReadout.cents.toFixed(0)}c`
                    : "--"}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Live Pitch & Waveform Canvases */}
      <LivePitchCanvas
        waveform={waveform}
        points={livePoints}
        swaraGrid={swaraGrid}
        tonicHz={tonicHz}
        targetHz={targetHz}
        targetSwaraLabel={targetSwaraLabel}
        isFreePractice={isFreePractice}
      />

      {modalReport && (
        <AnalysisModal
          report={modalReport}
          shrutiLabel={shruti}
          onPracticeAgain={() => {
            setModalReport(null);
            handleStart();
          }}
          onClose={() => setModalReport(null)}
        />
      )}
    </div>
  );
};
