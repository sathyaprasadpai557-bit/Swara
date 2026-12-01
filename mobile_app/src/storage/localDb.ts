import { Capacitor } from "@capacitor/core";
import { CapacitorSQLite, SQLiteConnection, SQLiteDBConnection } from "@capacitor-community/sqlite";
import { Preferences } from "@capacitor/preferences";
import { normalizeShrutiLabel } from "../constants/swara";

export interface LocalUser {
  id: number;
  email: string;
  fullName: string;
  preferredShruti: string;
  avatarIcon: string;
  isOfflineGuest?: boolean;
  isLocalAccount?: boolean;
  cloudUserId?: number | null;
}

export interface LocalPreferences {
  countInEnabled: boolean;
  countInSoundEnabled: boolean;
}

export interface LocalSessionRecord {
  clientSyncId: string;
  serverId?: number;
  userId: number;
  timestamp: string;
  targetSwara: string;
  swaraVariant: string;
  shruti: string;
  targetHz: number | null;
  detectedHz: number;
  accuracyPercent: number;
  pitchDiffCents: number;
  stabilityStd: number;
  durationSec: number;
  resultLabel: string;
  feedbackMessage: string;
  audioBase64?: string;
  synced: number; // 0 = pending, 1 = synced
}

interface StoredLocalUserRow {
  id: number; // Negative integer (< 0) for offline-created local accounts; positive for synced cloud cache
  email: string;
  fullName: string;
  passwordHash: string;
  recoveryCodeHash: string;
  preferredShruti: string;
  avatarIcon: string;
  cloudUserId: number | null;
  createdAt: string;
}

const DB_NAME = "swarasadhana_offline_db";
const AUTH_KEY = "swara_auth_state_v1";
const WEB_SESSIONS_KEY = "swara_web_sessions_v1";
const WEB_USERS_KEY = "swara_web_users_v1";
const PBKDF2_ITERATIONS = 100000;

let sqliteConn: SQLiteConnection | null = null;
let dbInstance: SQLiteDBConnection | null = null;

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function fromHex(hex: string): Uint8Array {
  const clean = hex.trim();
  const out = new Uint8Array(clean.length / 2);
  for (let i = 0; i < out.length; i++) {
    out[i] = parseInt(clean.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

async function hashSecretPbkdf2(secret: string, saltBytes?: Uint8Array): Promise<string> {
  const salt = saltBytes ?? globalThis.crypto.getRandomValues(new Uint8Array(16));
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) {
    throw new Error("Secure Web Crypto API is unavailable in this environment.");
  }
  const encoded = new TextEncoder().encode(secret);
  const keyMaterial = await subtle.importKey("raw", encoded, { name: "PBKDF2" }, false, ["deriveBits"]);
  const derived = await subtle.deriveBits(
    {
      name: "PBKDF2",
      salt: new Uint8Array(salt),
      iterations: PBKDF2_ITERATIONS,
      hash: "SHA-256",
    },
    keyMaterial,
    256
  );
  return `pbkdf2_sha256$${PBKDF2_ITERATIONS}$${toHex(salt)}$${toHex(new Uint8Array(derived))}`;
}

async function verifySecretPbkdf2(secret: string, storedHash: string): Promise<boolean> {
  const parts = storedHash.split("$");
  if (parts.length !== 4 || parts[0] !== "pbkdf2_sha256") return false;
  const iterations = Number(parts[1]);
  const salt = fromHex(parts[2]);
  const expectedHex = parts[3];
  const subtle = globalThis.crypto?.subtle;
  if (!subtle || !iterations) return false;

  const encoded = new TextEncoder().encode(secret);
  const keyMaterial = await subtle.importKey("raw", encoded, { name: "PBKDF2" }, false, ["deriveBits"]);
  const derived = await subtle.deriveBits(
    {
      name: "PBKDF2",
      salt: new Uint8Array(salt),
      iterations,
      hash: "SHA-256",
    },
    keyMaterial,
    256
  );
  const actualHex = toHex(new Uint8Array(derived));
  if (actualHex.length !== expectedHex.length) return false;
  let diff = 0;
  for (let i = 0; i < actualHex.length; i++) {
    diff |= actualHex.charCodeAt(i) ^ expectedHex.charCodeAt(i);
  }
  return diff === 0;
}

function generateRecoveryCode(): string {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(8));
  let chars = "";
  for (let i = 0; i < 8; i++) {
    chars += alphabet[bytes[i] % alphabet.length];
  }
  return `SS-${chars.slice(0, 4)}-${chars.slice(4, 8)}`;
}

async function ensureNativeDb(): Promise<SQLiteDBConnection | null> {
  if (!Capacitor.isNativePlatform()) {
    return null;
  }
  if (dbInstance) {
    return dbInstance;
  }

  sqliteConn = sqliteConn ?? new SQLiteConnection(CapacitorSQLite);
  const ret = await sqliteConn.checkConnectionsConsistency();
  const isConn = (await sqliteConn.isConnection(DB_NAME, false)).result;

  if (ret.result && isConn) {
    dbInstance = await sqliteConn.retrieveConnection(DB_NAME, false);
  } else {
    dbInstance = await sqliteConn.createConnection(DB_NAME, false, "no-encryption", 1, false);
  }

  await dbInstance.open();
  await dbInstance.execute(`
    CREATE TABLE IF NOT EXISTS practice_sessions (
      client_sync_id TEXT PRIMARY KEY NOT NULL,
      server_id INTEGER,
      user_id INTEGER NOT NULL,
      timestamp TEXT NOT NULL,
      target_swara TEXT NOT NULL,
      swara_variant TEXT,
      shruti TEXT NOT NULL,
      target_hz REAL,
      detected_hz REAL NOT NULL,
      accuracy_percent REAL NOT NULL,
      pitch_diff_cents REAL NOT NULL,
      stability_std REAL NOT NULL,
      duration_sec REAL NOT NULL,
      result_label TEXT NOT NULL,
      feedback_message TEXT,
      audio_base64 TEXT,
      synced INTEGER NOT NULL DEFAULT 0
    );
  `);
  await dbInstance.execute(`
    CREATE TABLE IF NOT EXISTS local_users (
      id INTEGER PRIMARY KEY,
      email TEXT UNIQUE NOT NULL,
      full_name TEXT NOT NULL,
      password_hash TEXT NOT NULL,
      recovery_code_hash TEXT NOT NULL,
      preferred_shruti TEXT NOT NULL DEFAULT '1 Kattai (C)',
      avatar_icon TEXT NOT NULL DEFAULT '🎵',
      cloud_user_id INTEGER,
      created_at TEXT NOT NULL
    );
  `);
  return dbInstance;
}

// ---------- Local Account Management (SQLite + Web Fallback) ----------

async function loadWebUsers(): Promise<StoredLocalUserRow[]> {
  try {
    const raw = globalThis.localStorage?.getItem(WEB_USERS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

async function saveWebUsers(rows: StoredLocalUserRow[]): Promise<void> {
  if (typeof globalThis.localStorage !== "undefined") {
    globalThis.localStorage.setItem(WEB_USERS_KEY, JSON.stringify(rows));
  }
}

async function findStoredUserByEmail(email: string): Promise<StoredLocalUserRow | null> {
  const norm = email.trim().toLowerCase();
  const db = await ensureNativeDb();
  if (db) {
    const res = await db.query(`SELECT * FROM local_users WHERE email = ? LIMIT 1;`, [norm]);
    const row = res.values?.[0];
    if (!row) return null;
    return {
      id: Number(row.id),
      email: String(row.email),
      fullName: String(row.full_name),
      passwordHash: String(row.password_hash),
      recoveryCodeHash: String(row.recovery_code_hash),
      preferredShruti: normalizeShrutiLabel(String(row.preferred_shruti ?? "1 Kattai (C)")),
      avatarIcon: String(row.avatar_icon ?? "🎵"),
      cloudUserId: row.cloud_user_id != null ? Number(row.cloud_user_id) : null,
      createdAt: String(row.created_at),
    };
  }
  const all = await loadWebUsers();
  return all.find((u) => u.email.toLowerCase() === norm) ?? null;
}

async function nextOfflineUserId(): Promise<number> {
  const db = await ensureNativeDb();
  if (db) {
    const res = await db.query(`SELECT COALESCE(MIN(id), 0) AS min_id FROM local_users WHERE id < 0;`);
    const minId = Number(res.values?.[0]?.min_id ?? 0);
    return minId < 0 ? minId - 1 : -1;
  }
  const all = await loadWebUsers();
  const minId = all.reduce((min, u) => (u.id < min ? u.id : min), 0);
  return minId < 0 ? minId - 1 : -1;
}

async function upsertStoredUser(row: StoredLocalUserRow): Promise<void> {
  const db = await ensureNativeDb();
  if (db) {
    await db.run(
      `INSERT OR REPLACE INTO local_users (
        id, email, full_name, password_hash, recovery_code_hash,
        preferred_shruti, avatar_icon, cloud_user_id, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);`,
      [
        row.id,
        row.email.trim().toLowerCase(),
        row.fullName,
        row.passwordHash,
        row.recoveryCodeHash,
        normalizeShrutiLabel(row.preferredShruti),
        row.avatarIcon,
        row.cloudUserId ?? null,
        row.createdAt,
      ]
    );
    return;
  }
  const all = await loadWebUsers();
  const filtered = all.filter((u) => u.email.toLowerCase() !== row.email.toLowerCase());
  filtered.push({ ...row, email: row.email.trim().toLowerCase() });
  await saveWebUsers(filtered);
}

export async function registerLocalAccount(
  fullName: string,
  email: string,
  password: string
): Promise<{
  user: LocalUser;
  preferences: LocalPreferences;
  recoveryCode: string;
}> {
  const normEmail = email.trim().toLowerCase();
  if (!normEmail || !normEmail.includes("@")) {
    throw new Error("Please enter a valid email address.");
  }
  if (!fullName.trim()) {
    throw new Error("Full name is required.");
  }
  if (password.length < 6) {
    throw new Error("Password must be at least 6 characters.");
  }

  const existing = await findStoredUserByEmail(normEmail);
  if (existing) {
    throw new Error("An account with this email already exists on this device. Please sign in.");
  }

  const recoveryCode = generateRecoveryCode();
  const passwordHash = await hashSecretPbkdf2(password);
  const recoveryCodeHash = await hashSecretPbkdf2(recoveryCode.toUpperCase());
  const id = await nextOfflineUserId();

  const row: StoredLocalUserRow = {
    id,
    email: normEmail,
    fullName: fullName.trim(),
    passwordHash,
    recoveryCodeHash,
    preferredShruti: "1 Kattai (C)",
    avatarIcon: "🎵",
    cloudUserId: null,
    createdAt: new Date().toISOString(),
  };
  await upsertStoredUser(row);

  const user: LocalUser = {
    id,
    email: row.email,
    fullName: row.fullName,
    preferredShruti: row.preferredShruti,
    avatarIcon: row.avatarIcon,
    isLocalAccount: true,
    cloudUserId: null,
  };
  const preferences: LocalPreferences = {
    countInEnabled: true,
    countInSoundEnabled: true,
  };
  await saveAuthState(user, preferences, null);
  return { user, preferences, recoveryCode };
}

export async function loginLocalAccount(
  email: string,
  password: string
): Promise<{ user: LocalUser; preferences: LocalPreferences }> {
  const normEmail = email.trim().toLowerCase();
  if (!normEmail || !password) {
    throw new Error("Please enter both email and password.");
  }
  const stored = await findStoredUserByEmail(normEmail);
  if (!stored) {
    throw new Error("No local account found for this email on this device. Create an account or Sign In & Sync online.");
  }
  const ok = await verifySecretPbkdf2(password, stored.passwordHash);
  if (!ok) {
    throw new Error("Invalid email or password.");
  }

  const effectiveId = stored.cloudUserId != null && stored.cloudUserId > 0 ? stored.cloudUserId : stored.id;
  const user: LocalUser = {
    id: effectiveId,
    email: stored.email,
    fullName: stored.fullName,
    preferredShruti: normalizeShrutiLabel(stored.preferredShruti),
    avatarIcon: stored.avatarIcon,
    isLocalAccount: effectiveId < 0,
    cloudUserId: stored.cloudUserId,
  };
  const preferences: LocalPreferences = {
    countInEnabled: true,
    countInSoundEnabled: true,
  };
  await saveAuthState(user, preferences, null);
  return { user, preferences };
}

export async function resetLocalPasswordWithRecoveryCode(
  email: string,
  recoveryCode: string,
  newPassword: string
): Promise<void> {
  const normEmail = email.trim().toLowerCase();
  const cleanCode = recoveryCode.trim().toUpperCase();
  if (!normEmail || !cleanCode) {
    throw new Error("Email and recovery code are required.");
  }
  if (newPassword.length < 6) {
    throw new Error("New password must be at least 6 characters.");
  }

  const stored = await findStoredUserByEmail(normEmail);
  if (!stored) {
    throw new Error("No local account found for that email on this device.");
  }
  if (!stored.recoveryCodeHash) {
    throw new Error("This account was signed in from the cloud and does not have an offline recovery code. Use online reset.");
  }
  const ok = await verifySecretPbkdf2(cleanCode, stored.recoveryCodeHash);
  if (!ok) {
    throw new Error("Invalid recovery code.");
  }

  const nextHash = await hashSecretPbkdf2(newPassword);
  await upsertStoredUser({
    ...stored,
    passwordHash: nextHash,
  });
}

/**
 * Caches a PBKDF2 hash after successful online cloud login/signup/reset so that
 * the authenticated user can sign back in locally even in Airplane Mode.
 */
export async function cacheCloudUserOfflineCredentials(
  cloudUser: LocalUser,
  plainPasswordForLocalHash: string
): Promise<void> {
  const normEmail = cloudUser.email.trim().toLowerCase();
  const prev = await findStoredUserByEmail(normEmail);
  const passwordHash = await hashSecretPbkdf2(plainPasswordForLocalHash);

  if (prev && prev.id < 0 && cloudUser.id > 0) {
    await migrateLocalSessionsToUser(prev.id, cloudUser.id);
  }

  const row: StoredLocalUserRow = {
    id: prev ? prev.id : cloudUser.id,
    email: normEmail,
    fullName: cloudUser.fullName,
    passwordHash,
    recoveryCodeHash: prev?.recoveryCodeHash ?? "",
    preferredShruti: normalizeShrutiLabel(cloudUser.preferredShruti),
    avatarIcon: cloudUser.avatarIcon,
    cloudUserId: cloudUser.id > 0 ? cloudUser.id : prev?.cloudUserId ?? null,
    createdAt: prev?.createdAt ?? new Date().toISOString(),
  };
  await upsertStoredUser(row);
}

export async function migrateLocalSessionsToUser(oldUserId: number, newUserId: number): Promise<void> {
  if (oldUserId === newUserId) return;
  const db = await ensureNativeDb();
  if (db) {
    await db.run(
      `UPDATE practice_sessions SET user_id = ? WHERE user_id = ?;`,
      [newUserId, oldUserId]
    );
    return;
  }
  const all = await loadWebSessions();
  await saveWebSessions(all.map((s) => (s.userId === oldUserId ? { ...s, userId: newUserId } : s)));
}

// ---------- Auth State Persistence ----------

export async function saveAuthState(
  user: LocalUser,
  preferences: LocalPreferences,
  token: string | null
): Promise<void> {
  const payload = JSON.stringify({ user, preferences, token });
  await Preferences.set({ key: AUTH_KEY, value: payload });
}

export async function loadAuthState(): Promise<{
  user: LocalUser;
  preferences: LocalPreferences;
  token: string | null;
} | null> {
  const { value } = await Preferences.get({ key: AUTH_KEY });
  if (!value) return null;
  try {
    const parsed = JSON.parse(value);
    if (!parsed?.user) return null;
    parsed.user.preferredShruti = normalizeShrutiLabel(parsed.user.preferredShruti);
    return parsed;
  } catch {
    return null;
  }
}

export async function clearAuthToken(): Promise<void> {
  await Preferences.remove({ key: AUTH_KEY });
}

// ---------- Session Storage ----------

async function loadWebSessions(): Promise<LocalSessionRecord[]> {
  try {
    const raw = globalThis.localStorage?.getItem(WEB_SESSIONS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

async function saveWebSessions(rows: LocalSessionRecord[]): Promise<void> {
  if (typeof globalThis.localStorage !== "undefined") {
    globalThis.localStorage.setItem(WEB_SESSIONS_KEY, JSON.stringify(rows));
  }
}

export async function insertLocalSession(session: LocalSessionRecord): Promise<void> {
  const db = await ensureNativeDb();
  if (db) {
    await db.run(
      `INSERT OR REPLACE INTO practice_sessions (
        client_sync_id, server_id, user_id, timestamp, target_swara, swara_variant,
        shruti, target_hz, detected_hz, accuracy_percent, pitch_diff_cents,
        stability_std, duration_sec, result_label, feedback_message, audio_base64, synced
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);`,
      [
        session.clientSyncId,
        session.serverId ?? null,
        session.userId,
        session.timestamp,
        session.targetSwara,
        session.swaraVariant,
        normalizeShrutiLabel(session.shruti),
        session.targetHz,
        session.detectedHz,
        session.accuracyPercent,
        session.pitchDiffCents,
        session.stabilityStd,
        session.durationSec,
        session.resultLabel,
        session.feedbackMessage,
        session.audioBase64 ?? null,
        session.synced,
      ]
    );
    return;
  }

  const all = await loadWebSessions();
  const filtered = all.filter((r) => r.clientSyncId !== session.clientSyncId);
  filtered.unshift({ ...session, shruti: normalizeShrutiLabel(session.shruti) });
  await saveWebSessions(filtered);
}

export async function getLocalSessions(userId: number): Promise<LocalSessionRecord[]> {
  const db = await ensureNativeDb();
  if (db) {
    const res = await db.query(
      `SELECT * FROM practice_sessions WHERE user_id = ? ORDER BY timestamp DESC;`,
      [userId]
    );
    return (res.values ?? []).map((r) => ({
      clientSyncId: String(r.client_sync_id),
      serverId: r.server_id != null ? Number(r.server_id) : undefined,
      userId: Number(r.user_id),
      timestamp: String(r.timestamp),
      targetSwara: String(r.target_swara),
      swaraVariant: String(r.swara_variant ?? ""),
      shruti: normalizeShrutiLabel(String(r.shruti ?? "1 Kattai (C)")),
      targetHz: r.target_hz != null ? Number(r.target_hz) : null,
      detectedHz: Number(r.detected_hz),
      accuracyPercent: Number(r.accuracy_percent),
      pitchDiffCents: Number(r.pitch_diff_cents),
      stabilityStd: Number(r.stability_std),
      durationSec: Number(r.duration_sec),
      resultLabel: String(r.result_label),
      feedbackMessage: String(r.feedback_message ?? ""),
      audioBase64: r.audio_base64 ? String(r.audio_base64) : undefined,
      synced: Number(r.synced ?? 0),
    }));
  }

  const all = await loadWebSessions();
  return all
    .filter((s) => s.userId === userId)
    .sort((a, b) => b.timestamp.localeCompare(a.timestamp));
}

export async function markSessionsSynced(syncIds: string[]): Promise<void> {
  if (!syncIds.length) return;
  const db = await ensureNativeDb();
  if (db) {
    const placeholders = syncIds.map(() => "?").join(",");
    await db.run(
      `UPDATE practice_sessions SET synced = 1 WHERE client_sync_id IN (${placeholders});`,
      syncIds
    );
    return;
  }

  const set = new Set(syncIds);
  const all = await loadWebSessions();
  await saveWebSessions(all.map((s) => (set.has(s.clientSyncId) ? { ...s, synced: 1 } : s)));
}

export async function mergeServerSessions(
  userId: number,
  serverSessions: Array<{
    id: number;
    client_sync_id: string;
    timestamp: string;
    target_swara: string;
    swara_variant: string;
    shruti: string;
    target_hz: number | null;
    detected_hz: number;
    accuracy_percent: number;
    pitch_diff_cents: number;
    stability_std: number;
    duration_sec: number;
    result_label: string;
    feedback_message: string;
  }>
): Promise<void> {
  const existing = await getLocalSessions(userId);
  const bySyncId = new Map(existing.map((s) => [s.clientSyncId, s]));

  for (const srv of serverSessions) {
    const prev = bySyncId.get(srv.client_sync_id);
    if (prev) {
      if (prev.synced === 0 || !prev.serverId) {
        await insertLocalSession({
          ...prev,
          serverId: srv.id,
          synced: 1,
        });
      }
      continue;
    }

    await insertLocalSession({
      clientSyncId: srv.client_sync_id,
      serverId: srv.id,
      userId,
      timestamp: srv.timestamp,
      targetSwara: srv.target_swara,
      swaraVariant: srv.swara_variant ?? "",
      shruti: normalizeShrutiLabel(srv.shruti),
      targetHz: srv.target_hz,
      detectedHz: srv.detected_hz,
      accuracyPercent: srv.accuracy_percent,
      pitchDiffCents: srv.pitch_diff_cents,
      stabilityStd: srv.stability_std,
      durationSec: srv.duration_sec,
      resultLabel: srv.result_label,
      feedbackMessage: srv.feedback_message ?? "",
      synced: 1,
    });
  }
}

export async function deleteLocalSession(userId: number, clientSyncId: string): Promise<void> {
  const db = await ensureNativeDb();
  if (db) {
    await db.run(
      `DELETE FROM practice_sessions WHERE user_id = ? AND client_sync_id = ?;`,
      [userId, clientSyncId]
    );
    return;
  }
  const all = await loadWebSessions();
  await saveWebSessions(all.filter((s) => !(s.userId === userId && s.clientSyncId === clientSyncId)));
}

export function computeLocalStats(sessions: LocalSessionRecord[]) {
  const totalSessions = sessions.length;
  if (totalSessions === 0) {
    return {
      totalSessions: 0,
      avgAccuracy: 0,
      bestAccuracy: 0,
      totalPracticeTimeStr: "0s",
      currentStreakDays: 0,
      weeklySessions: 0,
      weeklyAvgAccuracy: 0,
      weeklyDurationMin: 0,
      activeDays7d: 0,
    };
  }

  const avgAccuracy =
    Math.round((sessions.reduce((s, r) => s + r.accuracyPercent, 0) / totalSessions) * 10) / 10;
  const bestAccuracy = Math.round(Math.max(...sessions.map((r) => r.accuracyPercent)) * 10) / 10;
  const totalSec = sessions.reduce((s, r) => s + r.durationSec, 0);

  let totalPracticeTimeStr = `${Math.floor(totalSec)}s`;
  if (totalSec >= 3600) totalPracticeTimeStr = `${(totalSec / 3600).toFixed(1)}h`;
  else if (totalSec >= 60) totalPracticeTimeStr = `${Math.floor(totalSec / 60)}m ${Math.floor(totalSec % 60)}s`;

  const dayStrings = Array.from(new Set(sessions.map((s) => s.timestamp.slice(0, 10)))).sort().reverse();
  const today = new Date().toISOString().slice(0, 10);
  const yesterday = new Date(Date.now() - 86400000).toISOString().slice(0, 10);

  let streak = 0;
  if (dayStrings[0] === today || dayStrings[0] === yesterday) {
    streak = 1;
    let curr = new Date(dayStrings[0]).getTime();
    for (let i = 1; i < dayStrings.length; i++) {
      const next = new Date(dayStrings[i]).getTime();
      if (Math.round((curr - next) / 86400000) === 1) {
        streak++;
        curr = next;
      } else {
        break;
      }
    }
  }

  const weekAgo = new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10);
  const weeklyRows = sessions.filter((s) => s.timestamp.slice(0, 10) >= weekAgo);
  const weeklyAvgAccuracy = weeklyRows.length
    ? Math.round((weeklyRows.reduce((s, r) => s + r.accuracyPercent, 0) / weeklyRows.length) * 10) / 10
    : 0;
  const weeklyDurationMin = Math.round((weeklyRows.reduce((s, r) => s + r.durationSec, 0) / 60) * 10) / 10;
  const activeDays7d = new Set(weeklyRows.map((s) => s.timestamp.slice(0, 10))).size;

  return {
    totalSessions,
    avgAccuracy,
    bestAccuracy,
    totalPracticeTimeStr,
    currentStreakDays: streak,
    weeklySessions: weeklyRows.length,
    weeklyAvgAccuracy,
    weeklyDurationMin,
    activeDays7d,
  };
}
