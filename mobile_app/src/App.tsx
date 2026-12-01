import React, { useCallback, useEffect, useState } from "react";
import { App as CapApp } from "@capacitor/app";
import { Network } from "@capacitor/network";
import { SplashScreen } from "@capacitor/splash-screen";
import { VeenaEmblem } from "./components/VeenaEmblem";
import { AuthPage } from "./pages/AuthPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryPage } from "./pages/HistoryPage";
import { PracticePage } from "./pages/PracticePage";
import { ProgressPage } from "./pages/ProgressPage";
import {
  deleteRemoteSessionIfOnline,
  isOnlineNow,
  syncPendingSessions,
  updatePreferencesOnline,
} from "./services/syncService";
import {
  LocalPreferences,
  LocalSessionRecord,
  LocalUser,
  clearAuthToken,
  deleteLocalSession,
  getLocalSessions,
  loadAuthState,
  saveAuthState,
} from "./storage/localDb";

type NavTab = "Home" | "Practice" | "History" | "Progress";

export const App: React.FC = () => {
  const [booting, setBooting] = useState(true);
  const [user, setUser] = useState<LocalUser | null>(null);
  const [preferences, setPreferences] = useState<LocalPreferences>({
    countInEnabled: true,
    countInSoundEnabled: true,
  });
  const [token, setToken] = useState<string | null>(null);
  const [sessions, setSessions] = useState<LocalSessionRecord[]>([]);
  const [activeTab, setActiveTab] = useState<NavTab>("Home");
  const [isOnline, setIsOnline] = useState<boolean>(true);
  const [syncing, setSyncing] = useState<boolean>(false);

  const reloadLocalSessions = useCallback(async (uid: number) => {
    const rows = await getLocalSessions(uid);
    setSessions(rows);
  }, []);

  const runSync = useCallback(
    async (currUser: LocalUser | null, currToken: string | null) => {
      if (!currUser || !currToken || currUser.isOfflineGuest) return;
      setSyncing(true);
      try {
        await syncPendingSessions(currUser, currToken);
        await reloadLocalSessions(currUser.id);
      } finally {
        setSyncing(false);
      }
    },
    [reloadLocalSessions]
  );

  // Bootstrap saved user & local sessions completely offline
  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const saved = await loadAuthState();
        const online = await isOnlineNow();
        if (!mounted) return;
        setIsOnline(online);
        if (saved) {
          setUser(saved.user);
          setPreferences(saved.preferences);
          setToken(saved.token);
          await reloadLocalSessions(saved.user.id);
          if (online && saved.token && !saved.user.isOfflineGuest) {
            runSync(saved.user, saved.token);
          }
        }
      } finally {
        if (mounted) {
          setBooting(false);
          SplashScreen.hide().catch(() => {});
        }
      }
    })();
    return () => {
      mounted = false;
    };
  }, [reloadLocalSessions, runSync]);

  // Network listener for automatic background sync when internet returns
  useEffect(() => {
    const handle = Network.addListener("networkStatusChange", (status) => {
      setIsOnline(Boolean(status.connected));
      if (status.connected && user && token && !user.isOfflineGuest) {
        runSync(user, token);
      }
    });
    return () => {
      handle.then((h) => h.remove()).catch(() => {});
    };
  }, [user, token, runSync]);

  // Native Android hardware back button handling
  useEffect(() => {
    const handle = CapApp.addListener("backButton", () => {
      if (activeTab !== "Home") {
        setActiveTab("Home");
      } else {
        CapApp.exitApp().catch(() => {});
      }
    });
    return () => {
      handle.then((h) => h.remove()).catch(() => {});
    };
  }, [activeTab]);

  const handleAuthenticated = async (
    nextUser: LocalUser,
    nextPrefs: LocalPreferences,
    nextToken: string | null
  ) => {
    setUser(nextUser);
    setPreferences(nextPrefs);
    setToken(nextToken);
    setActiveTab("Home");
    await reloadLocalSessions(nextUser.id);
  };

  const handleUpdateSettings = async (preferredShruti: string, nextPrefs: LocalPreferences) => {
    if (!user) return;
    const updatedUser: LocalUser = { ...user, preferredShruti };
    setUser(updatedUser);
    setPreferences(nextPrefs);
    await saveAuthState(updatedUser, nextPrefs, token);
    if (!user.isOfflineGuest) {
      updatePreferencesOnline(preferredShruti, nextPrefs, token).catch(() => {});
    }
  };

  const handleSessionSaved = async (session: LocalSessionRecord) => {
    if (!user) return;
    await reloadLocalSessions(user.id);
    if (isOnline && token && !user.isOfflineGuest) {
      await runSync(user, token);
    } else {
      // Keep local unsynced copy visible immediately
      setSessions((prev) => {
        const exists = prev.some((p) => p.clientSyncId === session.clientSyncId);
        return exists ? prev : [session, ...prev];
      });
    }
  };

  const handleDeleteSession = async (session: LocalSessionRecord) => {
    if (!user) return;
    await deleteLocalSession(user.id, session.clientSyncId);
    await deleteRemoteSessionIfOnline(session.serverId, token);
    await reloadLocalSessions(user.id);
  };

  const handleLogout = async () => {
    await clearAuthToken();
    setUser(null);
    setToken(null);
    setSessions([]);
    setActiveTab("Home");
  };

  if (booting) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", color: "#E9B44C" }}>
        Loading SwaraSadhana...
      </div>
    );
  }

  if (!user) {
    return <AuthPage onAuthenticated={handleAuthenticated} />;
  }

  return (
    <>
      <div className="app-shell">
        <header
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
            marginBottom: "16px",
            paddingBottom: "10px",
            borderBottom: "1px solid var(--border)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <VeenaEmblem size={42} />
            <div>
              <div className="serif" style={{ fontWeight: 700, fontSize: "1.18rem", lineHeight: 1.1 }}>
                SwaraSadhana
              </div>
              <div style={{ fontSize: "0.72rem", color: "#B8AECF" }}>
                {isOnline ? "Cloud Ready" : "Offline Active"} • {user.fullName}
              </div>
            </div>
          </div>

          <button
            type="button"
            className="btn btn-secondary"
            style={{ minHeight: "38px", padding: "6px 12px", fontSize: "0.8rem" }}
            onClick={handleLogout}
          >
            Logout
          </button>
        </header>

        {activeTab === "Home" && (
          <DashboardPage
            user={user}
            sessions={sessions}
            isOnline={isOnline}
            syncing={syncing}
            onSyncNow={() => runSync(user, token)}
            onStartPractice={() => setActiveTab("Practice")}
            onOpenHistory={() => setActiveTab("History")}
          />
        )}

        {activeTab === "Practice" && (
          <PracticePage
            user={user}
            preferences={preferences}
            onUpdateSettings={handleUpdateSettings}
            onSessionSaved={handleSessionSaved}
          />
        )}

        {activeTab === "History" && (
          <HistoryPage sessions={sessions} onDeleteSession={handleDeleteSession} />
        )}

        {activeTab === "Progress" && <ProgressPage sessions={sessions} />}
      </div>

      {/* Fixed 4-item navigation */}
      <nav className="bottom-nav" aria-label="Main Navigation">
        {(["Home", "Practice", "History", "Progress"] as NavTab[]).map((tab) => (
          <button
            key={tab}
            type="button"
            className={`nav-tab ${activeTab === tab ? "active" : ""}`}
            onClick={() => setActiveTab(tab)}
          >
            {tab}
          </button>
        ))}
      </nav>
    </>
  );
};
