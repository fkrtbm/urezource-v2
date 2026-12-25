import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, setAuthToken, setUnauthorizedHandler } from "./api";
import { readToken, writeToken } from "./storage";
import { loginPurchases, logoutPurchases } from "./purchases";
import { unregisterPush } from "./push";
import type { User } from "./types";

type AuthResponse = { access_token: string; user: User };
type MfaResponse = { mfa_required: true; challenge_id: string; methods: string[] };
type MfaChallenge = { challengeId: string; methods: string[] };

type Ctx = {
  user: User | null;
  loading: boolean;
  needsVerification: boolean;
  pendingMfa: MfaChallenge | null;
  signIn: (email: string, password: string) => Promise<void>;
  completeMfa: (method: string, code: string) => Promise<void>;
  cancelMfa: () => void;
  signUp: (p: { email: string; password: string; display_name: string }) => Promise<void>;
  applyAuth: (r: AuthResponse) => Promise<void>;
  setUser: (u: User) => void;
  refreshUser: () => Promise<User>;
  signOut: () => Promise<void>;
  deleteAccount: (password: string) => Promise<void>;
};

const AuthContext = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [pendingMfa, setPendingMfa] = useState<MfaChallenge | null>(null);

  const clear = useCallback(async () => {
    await unregisterPush().catch(() => {});   // needs the token, so it runs first
    setAuthToken(null);
    await writeToken(null);
    void logoutPurchases();
    setPendingMfa(null);
    setUser(null);
  }, []);

  const applyAuth = useCallback(async (r: AuthResponse) => {
    setAuthToken(r.access_token);
    await writeToken(r.access_token);
    setUser(r.user);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => { void clear(); });
    (async () => {
      try {
        const token = await readToken();
        if (token) {
          setAuthToken(token);
          setUser(await api<User>("/auth/me"));
        }
      } catch {
        await clear();
      } finally {
        setLoading(false);
      }
    })();
    return () => setUnauthorizedHandler(null);
  }, [clear]);

  const userId = user?.id;
  useEffect(() => {
    if (userId) loginPurchases(userId).catch(() => {});
  }, [userId]);

  const value = useMemo<Ctx>(() => ({
    user,
    loading,
    needsVerification: !!user && user.role !== "admin" && !user.contact_verified,
    pendingMfa,
    signIn: async (email, password) => {
      const r = await api<AuthResponse | MfaResponse>("/auth/login", { body: { email, password } });
      if ("mfa_required" in r) {
        setPendingMfa({ challengeId: r.challenge_id, methods: r.methods });
        return;
      }
      await applyAuth(r);
    },
    completeMfa: async (method, code) => {
      if (!pendingMfa) return;
      const r = await api<AuthResponse>("/auth/2fa/verify", { body: { challenge_id: pendingMfa.challengeId, method, code } });
      setPendingMfa(null);
      await applyAuth(r);
    },
    cancelMfa: () => setPendingMfa(null),
    signUp: async (p) => applyAuth(await api<AuthResponse>("/auth/signup", { body: { ...p, age_confirmed: true } })),
    applyAuth,
    setUser,
    refreshUser: async () => {
      const u = await api<User>("/auth/me");
      setUser(u);
      return u;
    },
    signOut: clear,
    deleteAccount: async (password) => {
      await api("/auth/me", { method: "DELETE", body: { password } });
      await clear();
    },
  }), [user, loading, pendingMfa, applyAuth, clear]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Ctx {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
