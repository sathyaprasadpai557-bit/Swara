import React, { useState } from "react";
import { VeenaEmblem } from "../components/VeenaEmblem";
import {
  createOfflineGuestUser,
  isCloudApiConfigured,
  isOnlineNow,
  loginOnline,
  registerOnline,
  resetPasswordOnline,
} from "../services/syncService";
import {
  LocalPreferences,
  LocalUser,
  loginLocalAccount,
  registerLocalAccount,
  resetLocalPasswordWithRecoveryCode,
  saveAuthState,
} from "../storage/localDb";

interface AuthPageProps {
  onAuthenticated: (user: LocalUser, preferences: LocalPreferences, token: string | null) => void;
}

export const AuthPage: React.FC<AuthPageProps> = ({ onAuthenticated }) => {
  const [mode, setMode] = useState<"login" | "register" | "reset">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  // Displayed once after creating a persistent offline account so the user can save it
  const [createdSessionInfo, setCreatedSessionInfo] = useState<{
    user: LocalUser;
    preferences: LocalPreferences;
    token: string | null;
    recoveryCode: string;
    cloudMessage: string;
  } | null>(null);

  const cloudConfigured = isCloudApiConfigured();

  const handleLocalLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);
    setLoading(true);
    try {
      const res = await loginLocalAccount(email.trim(), password);
      onAuthenticated(res.user, res.preferences, null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Offline login failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleSignInAndSync = async () => {
    setErrorMsg(null);
    setInfoMsg(null);
    if (!email.trim() || !password) {
      return setErrorMsg("Please enter your email and password before tapping Sign In & Sync.");
    }
    setLoading(true);
    try {
      const online = await isOnlineNow();
      if (!online) {
        throw new Error(
          "No internet connection detected. Use Login (Offline) if you already have a local account, or Continue Offline."
        );
      }
      const res = await loginOnline(email.trim(), password);
      onAuthenticated(res.user, res.preferences, res.token);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Cloud sign-in failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);

    if (!fullName.trim()) return setErrorMsg("Full name is required.");
    if (password.length < 6) return setErrorMsg("Password must be at least 6 characters.");
    if (password !== confirmPassword) return setErrorMsg("Passwords do not match.");

    setLoading(true);
    try {
      // 1. Always create persistent SQLite PBKDF2-hashed local account (works 100% offline)
      const localRes = await registerLocalAccount(fullName.trim(), email.trim(), password);

      let finalUser = localRes.user;
      let finalPrefs = localRes.preferences;
      let finalToken: string | null = null;
      let cloudMessage =
        "Local account saved to device SQLite storage (works completely offline in Airplane Mode).";

      // 2. If online and cloud API configured, also register in Flask cloud backend without faking it
      const online = await isOnlineNow();
      if (online && cloudConfigured) {
        try {
          const cloudRes = await registerOnline(fullName.trim(), email.trim(), password);
          finalUser = cloudRes.user;
          finalPrefs = cloudRes.preferences;
          finalToken = cloudRes.token;
          cloudMessage = "Account created in both cloud backend and local device SQLite storage.";
        } catch (cloudErr) {
          const detail = cloudErr instanceof Error ? cloudErr.message : "Cloud server unavailable.";
          cloudMessage = `Local account created for offline use, but cloud signup was not completed (${detail}). You can Sign In & Sync once the server is reachable.`;
        }
      } else if (!cloudConfigured) {
        cloudMessage =
          "Local account created in device SQLite storage (works offline). Cloud account sync will be available once a deployed HTTPS backend URL is configured.";
      } else {
        cloudMessage =
          "Offline mode: local account created in device SQLite storage. Use Sign In & Sync when internet returns.";
      }

      setCreatedSessionInfo({
        user: finalUser,
        preferences: finalPrefs,
        token: finalToken,
        recoveryCode: localRes.recoveryCode,
        cloudMessage,
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Account creation failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);

    if (password.length < 6) return setErrorMsg("New password must be at least 6 characters.");

    setLoading(true);
    try {
      if (recoveryCode.trim()) {
        // Offline local recovery using saved one-time recovery code
        await resetLocalPasswordWithRecoveryCode(email.trim(), recoveryCode.trim(), password);
        setInfoMsg(
          "Your local SQLite account password has been updated. You can now sign in offline with your new password."
        );
        setRecoveryCode("");
        setPassword("");
        setMode("login");
        return;
      }

      // Online cloud password reset (explicitly requires network + configured backend)
      const online = await isOnlineNow();
      if (!online) {
        throw new Error(
          "Internet is unavailable. Online password reset requires internet and the cloud backend (no reset email was sent). To reset a local offline account, enter your Recovery Code above."
        );
      }
      if (!cloudConfigured) {
        throw new Error(
          "Cloud password reset requires a configured Flask HTTPS backend (no reset email was sent). To reset a local offline account, enter your Recovery Code above."
        );
      }
      const msg = await resetPasswordOnline(email.trim(), password);
      setInfoMsg(msg);
      setPassword("");
      setMode("login");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Password recovery failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleOfflineGuest = async () => {
    const guest = createOfflineGuestUser();
    await saveAuthState(guest.user, guest.preferences, null);
    onAuthenticated(guest.user, guest.preferences, null);
  };

  if (createdSessionInfo) {
    return (
      <div
        style={{
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: "20px 16px",
        }}
      >
        <div className="ss-card" style={{ width: "100%", maxWidth: "430px", textAlign: "center" }}>
          <VeenaEmblem size={56} />
          <h2 className="serif" style={{ margin: "12px 0 6px 0", fontSize: "1.45rem" }}>
            Account Ready
          </h2>
          <p style={{ fontSize: "0.86rem", color: "#D6CEF0", marginBottom: "14px" }}>
            {createdSessionInfo.cloudMessage}
          </p>
          <div className="ss-card-indigo" style={{ padding: "14px", marginBottom: "16px" }}>
            <div className="metric-label">Save Your Offline Recovery Code</div>
            <div
              style={{
                fontSize: "1.3rem",
                fontWeight: 800,
                letterSpacing: "0.1em",
                color: "#FFB547",
                margin: "6px 0",
              }}
            >
              {createdSessionInfo.recoveryCode}
            </div>
            <div style={{ fontSize: "0.76rem", color: "#B8AECF" }}>
              Write this down. You can use it in Forgot Password to recover your local account in Airplane Mode without internet.
            </div>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            style={{ width: "100%" }}
            onClick={() =>
              onAuthenticated(
                createdSessionInfo.user,
                createdSessionInfo.preferences,
                createdSessionInfo.token
              )
            }
          >
            Enter Practice Studio
          </button>
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "20px 16px",
      }}
    >
      <div className="ss-card" style={{ width: "100%", maxWidth: "430px" }}>
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            marginBottom: "18px",
            textAlign: "center",
          }}
        >
          <VeenaEmblem size={68} />
          <h1 className="serif" style={{ margin: "10px 0 4px 0", fontSize: "1.8rem", color: "#F7F1E8" }}>
            SwaraSadhana
          </h1>
          <div style={{ fontSize: "0.84rem", color: "#B8AECF" }}>
            Carnatic Pitch Accuracy & Offline Sadhana Studio
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px", marginBottom: "16px" }}>
          <button
            type="button"
            className={`btn ${mode === "login" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => {
              setMode("login");
              setErrorMsg(null);
              setInfoMsg(null);
            }}
          >
            Login
          </button>
          <button
            type="button"
            className={`btn ${mode === "register" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => {
              setMode("register");
              setErrorMsg(null);
              setInfoMsg(null);
            }}
          >
            Create Account
          </button>
        </div>

        {!cloudConfigured && (
          <div
            style={{
              background: "rgba(255, 181, 71, 0.12)",
              border: "1px solid #FFB547",
              borderRadius: "10px",
              padding: "10px 12px",
              marginBottom: "12px",
              fontSize: "0.8rem",
              color: "#FDE68A",
            }}
          >
            Cloud sync backend URL is not configured in this APK yet. Local <strong>Create Account</strong>,{" "}
            <strong>Login</strong>, and <strong>Continue Offline</strong> work fully offline on your phone.
          </div>
        )}

        {errorMsg && (
          <div
            style={{
              background: "rgba(248, 113, 113, 0.14)",
              border: "1px solid #F87171",
              borderRadius: "10px",
              padding: "10px 12px",
              marginBottom: "12px",
              fontSize: "0.84rem",
              color: "#FECACA",
            }}
          >
            {errorMsg}
          </div>
        )}
        {infoMsg && (
          <div
            style={{
              background: "rgba(74, 222, 128, 0.14)",
              border: "1px solid #4ADE80",
              borderRadius: "10px",
              padding: "10px 12px",
              marginBottom: "12px",
              fontSize: "0.84rem",
              color: "#BBF7D0",
            }}
          >
            {infoMsg}
          </div>
        )}

        <form
          onSubmit={
            mode === "login"
              ? handleLocalLogin
              : mode === "register"
              ? handleRegister
              : handleResetPassword
          }
          style={{ display: "grid", gap: "12px" }}
        >
          {mode === "register" && (
            <div>
              <label className="ss-label" htmlFor="auth-name">
                Full Name
              </label>
              <input
                id="auth-name"
                className="ss-input"
                type="text"
                placeholder="e.g. Ananya Rao"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>
          )}

          <div>
            <label className="ss-label" htmlFor="auth-email">
              Email
            </label>
            <input
              id="auth-email"
              className="ss-input"
              type="email"
              placeholder="name@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          {mode === "reset" && (
            <div>
              <label className="ss-label" htmlFor="auth-recovery">
                Offline Recovery Code (Leave blank for Online Reset)
              </label>
              <input
                id="auth-recovery"
                className="ss-input"
                type="text"
                placeholder="SS-XXXX-XXXX"
                value={recoveryCode}
                onChange={(e) => setRecoveryCode(e.target.value.toUpperCase())}
              />
              <div style={{ fontSize: "0.74rem", color: "#B8AECF", marginTop: "4px" }}>
                Offline reset uses your saved SQLite recovery code. Cloud account recovery requires internet and the online backend.
              </div>
            </div>
          )}

          <div>
            <label className="ss-label" htmlFor="auth-pass">
              {mode === "reset" ? "New Password" : "Password"}
            </label>
            <input
              id="auth-pass"
              className="ss-input"
              type="password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          {mode === "register" && (
            <div>
              <label className="ss-label" htmlFor="auth-confirm">
                Confirm Password
              </label>
              <input
                id="auth-confirm"
                className="ss-input"
                type="password"
                placeholder="Repeat password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
            </div>
          )}

          {mode === "login" ? (
            <div style={{ display: "grid", gap: "8px" }}>
              <button type="submit" className="btn btn-primary" disabled={loading}>
                {loading ? "Signing In..." : "Login (Local / Offline Account)"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={loading}
                onClick={handleSignInAndSync}
              >
                {loading ? "Connecting..." : "Sign In & Sync (Cloud)"}
              </button>
            </div>
          ) : (
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading
                ? "Please wait..."
                : mode === "register"
                ? "Create Account"
                : recoveryCode.trim()
                ? "Reset Local Password"
                : "Reset Cloud Password"}
            </button>
          )}
        </form>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginTop: "12px",
            fontSize: "0.82rem",
          }}
        >
          <button
            type="button"
            onClick={() => {
              setMode(mode === "reset" ? "login" : "reset");
              setErrorMsg(null);
              setInfoMsg(null);
            }}
            style={{
              background: "none",
              border: "none",
              color: "#E9B44C",
              cursor: "pointer",
              padding: 0,
              fontWeight: 600,
            }}
          >
            {mode === "reset" ? "Back to Login" : "Forgot Password?"}
          </button>
        </div>

        <div
          style={{
            borderTop: "1px solid var(--border)",
            marginTop: "16px",
            paddingTop: "14px",
            textAlign: "center",
          }}
        >
          <button
            type="button"
            className="btn btn-secondary"
            style={{ width: "100%" }}
            onClick={handleOfflineGuest}
          >
            Continue Offline (Guest Mode)
          </button>
          <div style={{ fontSize: "0.75rem", color: "#B8AECF", marginTop: "8px" }}>
            All local accounts and sessions are saved persistently in device SQLite storage.
          </div>
        </div>
      </div>
    </div>
  );
};
