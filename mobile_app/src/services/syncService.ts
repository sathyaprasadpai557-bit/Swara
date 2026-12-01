import { Network } from "@capacitor/network";
import { normalizeShrutiLabel } from "../constants/swara";
import {
  LocalPreferences,
  LocalSessionRecord,
  LocalUser,
  cacheCloudUserOfflineCredentials,
  getLocalSessions,
  markSessionsSynced,
  mergeServerSessions,
  saveAuthState,
} from "../storage/localDb";

function isDisallowedProdHost(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  if (
    host === "localhost" ||
    host === "127.0.0.1" ||
    host === "::1" ||
    host === "0.0.0.0" ||
    host.endsWith(".local")
  ) {
    return true;
  }
  if (/^10\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(host)) return true;
  if (/^192\.168\.\d{1,3}\.\d{1,3}$/.test(host)) return true;
  if (/^169\.254\.\d{1,3}\.\d{1,3}$/.test(host)) return true;
  const match172 = host.match(/^172\.(\d{1,3})\.\d{1,3}\.\d{1,3}$/);
  if (match172) {
    const second = Number(match172[1]);
    if (second >= 16 && second <= 31) return true;
  }
  return false;
}

/**
 * Validates and normalizes the cloud API URL.
 * In production builds, enforces HTTPS and rejects localhost, loopback, and LAN IPs.
 */
export function validateProductionApiUrl(rawUrl?: string, isProd = import.meta.env.PROD): string {
  const configured = (rawUrl ?? "").trim().replace(/\/+$/, "");
  if (!configured) return "";

  let parsed: URL;
  try {
    parsed = new URL(configured);
  } catch {
    return "";
  }

  if (isProd) {
    if (parsed.protocol !== "https:") return "";
    if (isDisallowedProdHost(parsed.hostname)) return "";
  } else if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return "";
  }

  return configured;
}

export function getApiBaseUrl(): string {
  return validateProductionApiUrl(import.meta.env.VITE_API_BASE_URL, import.meta.env.PROD);
}

export function isCloudApiConfigured(): boolean {
  return Boolean(getApiBaseUrl());
}

export async function isOnlineNow(): Promise<boolean> {
  try {
    const status = await Network.getStatus();
    return Boolean(status.connected);
  } catch {
    return typeof navigator !== "undefined" ? navigator.onLine : false;
  }
}

async function apiFetch(path: string, init: RequestInit = {}, token?: string | null): Promise<Response> {
  const baseUrl = getApiBaseUrl();
  if (!baseUrl) {
    throw new Error(
      "Cloud API URL is not configured in this build. Set VITE_API_BASE_URL to your deployed HTTPS Flask backend URL and rebuild, or use Continue Offline below."
    );
  }
  const controller = new AbortController();
  const tid = globalThis.setTimeout(() => controller.abort(), 10000);
  try {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...((init.headers as Record<string, string>) ?? {}),
    };
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
    return await fetch(`${baseUrl}${path}`, {
      ...init,
      headers,
      signal: controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(
        "Cloud server request timed out. Please check your internet connection and verify the Flask backend is awake."
      );
    }
    throw new Error(
      "Unable to reach the cloud server. Check your internet connection or verify that the Flask backend is online."
    );
  } finally {
    globalThis.clearTimeout(tid);
  }
}

async function parseJsonResponse(res: Response, fallbackError: string): Promise<Record<string, any>> {
  const rawText = await res.text();
  let data: Record<string, any> = {};
  if (rawText) {
    try {
      data = JSON.parse(rawText);
    } catch {
      if (!res.ok) {
        throw new Error(
          `Cloud server returned an unexpected response (HTTP ${res.status}). Verify that the Flask backend is running properly.`
        );
      }
      throw new Error("Cloud server returned invalid JSON.");
    }
  }
  if (!res.ok) {
    if (res.status >= 500) {
      throw new Error(
        data.error ||
          `Cloud server error (HTTP ${res.status}). Please verify the backend service health and try again.`
      );
    }
    throw new Error(data.error || fallbackError);
  }
  return data;
}

export async function loginOnline(email: string, password: string): Promise<{
  user: LocalUser;
  preferences: LocalPreferences;
  token: string;
}> {
  const res = await apiFetch("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  const data = await parseJsonResponse(res, "Invalid email or password.");

  const user: LocalUser = {
    id: data.user.id,
    email: data.user.email,
    fullName: data.user.full_name,
    preferredShruti: normalizeShrutiLabel(data.user.preferred_shruti),
    avatarIcon: data.user.avatar_icon || "🎵",
  };
  const preferences: LocalPreferences = {
    countInEnabled: Boolean(data.preferences?.count_in_enabled ?? true),
    countInSoundEnabled: Boolean(data.preferences?.count_in_sound_enabled ?? true),
  };

  await cacheCloudUserOfflineCredentials(user, password);
  await saveAuthState(user, preferences, data.access_token);
  if (Array.isArray(data.sessions)) {
    await mergeServerSessions(user.id, data.sessions);
  }
  await syncPendingSessions(user, data.access_token);
  return { user, preferences, token: data.access_token };
}

export async function registerOnline(
  fullName: string,
  email: string,
  password: string
): Promise<{
  user: LocalUser;
  preferences: LocalPreferences;
  token: string;
}> {
  const res = await apiFetch("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ full_name: fullName, email, password }),
  });
  const data = await parseJsonResponse(res, "Registration failed.");

  const user: LocalUser = {
    id: data.user.id,
    email: data.user.email,
    fullName: data.user.full_name,
    preferredShruti: normalizeShrutiLabel(data.user.preferred_shruti),
    avatarIcon: data.user.avatar_icon || "🎵",
  };
  const preferences: LocalPreferences = {
    countInEnabled: Boolean(data.preferences?.count_in_enabled ?? true),
    countInSoundEnabled: Boolean(data.preferences?.count_in_sound_enabled ?? true),
  };

  await cacheCloudUserOfflineCredentials(user, password);
  await saveAuthState(user, preferences, data.access_token);
  return { user, preferences, token: data.access_token };
}

export async function resetPasswordOnline(email: string, newPassword: string): Promise<string> {
  const res = await apiFetch("/api/auth/reset-password", {
    method: "POST",
    body: JSON.stringify({ email, new_password: newPassword }),
  });
  const data = await parseJsonResponse(res, "Password reset failed.");
  return data.message || "Password updated.";
}

export async function updatePreferencesOnline(
  preferredShruti: string,
  preferences: LocalPreferences,
  token: string | null
): Promise<void> {
  if (!token || !getApiBaseUrl()) return;
  const online = await isOnlineNow();
  if (!online) return;
  try {
    await apiFetch(
      "/api/user/preferences",
      {
        method: "PUT",
        body: JSON.stringify({
          preferred_shruti: normalizeShrutiLabel(preferredShruti),
          count_in_enabled: preferences.countInEnabled,
          count_in_sound_enabled: preferences.countInSoundEnabled,
        }),
      },
      token
    );
  } catch {
    // Offline or network timeout; local preferences are already persisted safely
  }
}

export async function syncPendingSessions(
  user: LocalUser,
  token: string | null
): Promise<{ syncedCount: number; skippedOffline: boolean }> {
  if (!token || user.isOfflineGuest) {
    return { syncedCount: 0, skippedOffline: true };
  }
  const baseUrl = getApiBaseUrl();
  if (!baseUrl) {
    return { syncedCount: 0, skippedOffline: true };
  }
  const online = await isOnlineNow();
  if (!online) {
    return { syncedCount: 0, skippedOffline: true };
  }

  const allLocal: LocalSessionRecord[] = await getLocalSessions(user.id);
  const pending = allLocal.filter((s) => s.synced === 0);

  try {
    if (pending.length > 0) {
      const payload = {
        sessions: pending.map((s) => ({
          client_sync_id: s.clientSyncId,
          timestamp: s.timestamp,
          target_swara: s.targetSwara,
          swara_variant: s.swaraVariant,
          shruti: s.shruti,
          target_hz: s.targetHz,
          detected_hz: s.detectedHz,
          accuracy_percent: s.accuracyPercent,
          pitch_diff_cents: s.pitchDiffCents,
          stability_std: s.stabilityStd,
          duration_sec: s.durationSec,
          result_label: s.resultLabel,
          feedback_message: s.feedbackMessage,
          audio_base64: s.audioBase64 ?? null,
        })),
      };
      const res = await apiFetch(
        "/api/sessions/sync",
        { method: "POST", body: JSON.stringify(payload) },
        token
      );
      if (res.ok) {
        const data = await res.json();
        const syncedIds: string[] = Array.isArray(data.synced_ids) ? data.synced_ids : [];
        await markSessionsSynced(syncedIds);
        if (Array.isArray(data.sessions)) {
          await mergeServerSessions(user.id, data.sessions);
        }
        return { syncedCount: syncedIds.length, skippedOffline: false };
      }
      return { syncedCount: 0, skippedOffline: true };
    }

    const res = await apiFetch("/api/sessions", { method: "GET" }, token);
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data.sessions)) {
        await mergeServerSessions(user.id, data.sessions);
      }
    }
    return { syncedCount: 0, skippedOffline: false };
  } catch {
    // Never delete unsynced local records on network failures
    return { syncedCount: 0, skippedOffline: true };
  }
}

export async function deleteRemoteSessionIfOnline(
  serverId: number | undefined,
  token: string | null
): Promise<void> {
  if (!serverId || !token || !getApiBaseUrl()) return;
  const online = await isOnlineNow();
  if (!online) return;
  try {
    await apiFetch(`/api/sessions/${serverId}`, { method: "DELETE" }, token);
  } catch {
    // Offline or network timeout; local deletion already preserved
  }
}

export function createOfflineGuestUser(): { user: LocalUser; preferences: LocalPreferences } {
  return {
    user: {
      id: 0,
      email: "offline@swarasadhana.local",
      fullName: "Offline Sadhaka",
      preferredShruti: "1 Kattai (C)",
      avatarIcon: "🎵",
      isOfflineGuest: true,
    },
    preferences: {
      countInEnabled: true,
      countInSoundEnabled: true,
    },
  };
}
