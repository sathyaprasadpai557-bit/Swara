import { describe, expect, it, vi } from "vitest";
import {
  analyzeAudioPcm,
  detectPitchYin,
  downsampleMonoPcm,
  encodeWavBase64,
  evaluateSwaraRecording,
  LivePitchPoint,
  mixChannelsToMono,
} from "../audio/pitchEngine";
import { CARNATIC_KATTAI_MAP, normalizeShrutiLabel } from "../constants/swara";
import { loginOnline, validateProductionApiUrl } from "../services/syncService";
import {
  computeLocalStats,
  getLocalSessions,
  insertLocalSession,
  loadAuthState,
  LocalSessionRecord,
  loginLocalAccount,
  migrateLocalSessionsToUser,
  registerLocalAccount,
  resetLocalPasswordWithRecoveryCode,
} from "../storage/localDb";

function createMemoryStorage() {
  const store = new Map<string, string>();
  return {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => {
      store.set(k, v);
    },
    removeItem: (k: string) => {
      store.delete(k);
    },
    clear: () => {
      store.clear();
    },
  };
}

describe("SwaraSadhana Offline Core", () => {
  it("uses sharp notation only for all 12 Shruti options", () => {
    const keys = Object.keys(CARNATIC_KATTAI_MAP);
    expect(keys).toHaveLength(12);
    for (const k of keys) {
      expect(k).not.toMatch(/Db|Eb|Gb|Ab|Bb/);
    }
    expect(normalizeShrutiLabel("1.5 Kattai (C# / Db)")).toBe("1.5 Kattai (C#)");
    expect(normalizeShrutiLabel("6.5 Kattai (A# / Bb)")).toBe("6.5 Kattai (A#)");
  });

  it("detects synthetic 261.63 Hz sine wave accurately using YIN", () => {
    const sampleRate = 44100;
    const len = 2048;
    const buf = new Float32Array(len);
    const freq = 261.63;
    for (let i = 0; i < len; i++) {
      buf[i] = 0.35 * Math.sin((2 * Math.PI * freq * i) / sampleRate);
    }
    const res = detectPitchYin(buf, sampleRate);
    expect(res.voiced).toBe(true);
    expect(Math.abs(res.freq - freq)).toBeLessThan(2.0);
  });

  it("rejects silence and scores steady accurate singing cleanly", () => {
    const empty = evaluateSwaraRecording([], 261.63, 261.63, "Sa (Shadjam)", false);
    expect(empty.isValidAttempt).toBe(false);
    expect(empty.pitchAccuracyPercent).toBeNull();

    const pts: LivePitchPoint[] = Array.from({ length: 24 }, (_, i) => ({
      time: i * 0.06,
      freq: 261.63,
      displayFreq: 261.63,
      semitones: 0,
      cents: 0,
      swara: "Sa (S)",
      voiced: true,
    }));
    const valid = evaluateSwaraRecording(pts, 261.63, 261.63, "Sa (Shadjam)", false);
    expect(valid.isValidAttempt).toBe(true);
    expect(valid.pitchAccuracyPercent).toBeGreaterThanOrEqual(99);
    expect(valid.simpleResult).toBe("Excellent");
  });

  it("computes local statistics without network access", () => {
    const today = new Date().toISOString();
    const rows: LocalSessionRecord[] = [
      {
        clientSyncId: "a",
        userId: 1,
        timestamp: today,
        targetSwara: "Sa (Shadjam)",
        swaraVariant: "Sa",
        shruti: "1 Kattai (C)",
        targetHz: 261.63,
        detectedHz: 261.5,
        accuracyPercent: 95,
        pitchDiffCents: -0.9,
        stabilityStd: 2.1,
        durationSec: 2.5,
        resultLabel: "Very Accurate",
        feedbackMessage: "On pitch",
        synced: 0,
      },
      {
        clientSyncId: "b",
        userId: 1,
        timestamp: today,
        targetSwara: "Pa (Panchamam)",
        swaraVariant: "Pa",
        shruti: "1 Kattai (C)",
        targetHz: 392.44,
        detectedHz: 391.0,
        accuracyPercent: 85,
        pitchDiffCents: -6.4,
        stabilityStd: 4.5,
        durationSec: 3.0,
        resultLabel: "Very Accurate",
        feedbackMessage: "Good",
        synced: 1,
      },
    ];
    const stats = computeLocalStats(rows);
    expect(stats.totalSessions).toBe(2);
    expect(stats.avgAccuracy).toBe(90);
    expect(stats.bestAccuracy).toBe(95);
    expect(stats.currentStreakDays).toBe(1);
  });

  it("enforces HTTPS and rejects localhost/LAN IPs in production API URLs", () => {
    expect(validateProductionApiUrl("", true)).toBe("");
    expect(validateProductionApiUrl("http://localhost:5000", true)).toBe("");
    expect(validateProductionApiUrl("https://127.0.0.1:5000", true)).toBe("");
    expect(validateProductionApiUrl("https://192.168.1.25:5000", true)).toBe("");
    expect(validateProductionApiUrl("https://10.0.0.5:8000", true)).toBe("");
    expect(validateProductionApiUrl("http://api.swarasadhana.app", true)).toBe("");
    expect(validateProductionApiUrl("https://api.swarasadhana.app/", true)).toBe(
      "https://api.swarasadhana.app"
    );
    expect(validateProductionApiUrl("http://localhost:5000", false)).toBe("http://localhost:5000");
  });

  it("fails loginOnline explicitly when cloud URL is missing or server errors", async () => {
    await expect(loginOnline("a@b.com", "secret123")).rejects.toThrow(/VITE_API_BASE_URL/i);

    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com");
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ error: "Invalid email or password." }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", mockFetch);
    await expect(loginOnline("a@b.com", "wrong")).rejects.toThrow("Invalid email or password.");

    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("registers, authenticates, recovers offline accounts with PBKDF2, and migrates sessions", async () => {
    const storage = createMemoryStorage();
    vi.stubGlobal("localStorage", storage);
    vi.stubGlobal("window", { localStorage: storage });

    const reg = await registerLocalAccount("Ananya Rao", "ananya@sadhana.in", "ragaSecret1");
    expect(reg.user.id).toBeLessThan(0);
    expect(reg.recoveryCode).toMatch(/^SS-[A-Z0-9]{4}-[A-Z0-9]{4}$/);

    // Verify persistent auth state survives simulated app restart offline
    const restored = await loadAuthState();
    expect(restored?.user.email).toBe("ananya@sadhana.in");

    // Verify plain-text password was NOT stored
    const rawUsers = storage.getItem("swara_web_users_v1") ?? "";
    expect(rawUsers).not.toContain("ragaSecret1");
    expect(rawUsers).toContain("pbkdf2_sha256$100000$");

    // Wrong password rejected offline
    await expect(loginLocalAccount("ananya@sadhana.in", "wrongPass")).rejects.toThrow(
      "Invalid email or password."
    );

    // Valid password logs in offline
    const signedIn = await loginLocalAccount("ananya@sadhana.in", "ragaSecret1");
    expect(signedIn.user.fullName).toBe("Ananya Rao");

    // Wrong recovery code rejected
    await expect(
      resetLocalPasswordWithRecoveryCode("ananya@sadhana.in", "SS-0000-0000", "newSecret2")
    ).rejects.toThrow("Invalid recovery code.");

    // Valid recovery code resets password offline
    await resetLocalPasswordWithRecoveryCode("ananya@sadhana.in", reg.recoveryCode, "newSecret2");
    await expect(loginLocalAccount("ananya@sadhana.in", "ragaSecret1")).rejects.toThrow();
    const afterReset = await loginLocalAccount("ananya@sadhana.in", "newSecret2");
    expect(afterReset.user.email).toBe("ananya@sadhana.in");

    // Session stored offline migrates cleanly to cloud ID upon sync
    await insertLocalSession({
      clientSyncId: "offline-1",
      userId: reg.user.id,
      timestamp: new Date().toISOString(),
      targetSwara: "Sa (Shadjam)",
      swaraVariant: "Sa",
      shruti: "1 Kattai (C)",
      targetHz: 261.63,
      detectedHz: 261.5,
      accuracyPercent: 94.0,
      pitchDiffCents: -0.9,
      stabilityStd: 2.0,
      durationSec: 2.0,
      resultLabel: "Excellent",
      feedbackMessage: "On target",
      synced: 0,
    });
    await migrateLocalSessionsToUser(reg.user.id, 42);
    const migrated = await getLocalSessions(42);
    expect(migrated).toHaveLength(1);
    expect(migrated[0].clientSyncId).toBe("offline-1");

    vi.unstubAllGlobals();
  });

  it("analyzes uploaded offline stereo/mono PCM audio accurately without simulation", () => {
    const sampleRate = 44100;
    const durationSec = 1.6;
    const totalSamples = Math.floor(sampleRate * durationSec);
    const freqPa = 392.44; // Pa (3/2 * 261.63)

    const ch0 = new Float32Array(totalSamples);
    const ch1 = new Float32Array(totalSamples);
    for (let i = 0; i < totalSamples; i++) {
      const sample = 0.4 * Math.sin((2 * Math.PI * freqPa * i) / sampleRate);
      ch0[i] = sample;
      ch1[i] = sample;
    }

    const mono = mixChannelsToMono([ch0, ch1]);
    expect(mono.length).toBe(totalSamples);

    const { points, report } = analyzeAudioPcm(
      mono,
      sampleRate,
      freqPa,
      261.63,
      "Pa (Panchamam)",
      false
    );
    expect(points.length).toBeGreaterThan(15);
    expect(report.isValidAttempt).toBe(true);
    expect(report.detectedSwara).toContain("Pa");
    expect(report.pitchAccuracyPercent).toBeGreaterThan(95);

    const compacted = downsampleMonoPcm(mono, sampleRate, 16000, 30);
    expect(compacted.sampleRate).toBe(16000);
    const wavB64 = encodeWavBase64([compacted.pcm], compacted.sampleRate);
    expect(wavB64.startsWith("UklGR")).toBe(true); // "RIFF" header in base64

    // Short / empty uploaded audio rejected cleanly
    const tooShort = analyzeAudioPcm(new Float32Array(400), sampleRate, freqPa, 261.63, "Pa", false);
    expect(tooShort.report.isValidAttempt).toBe(false);
    expect(tooShort.report.pitchAccuracyPercent).toBeNull();
  });
});
