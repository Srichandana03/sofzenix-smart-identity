"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, ApiError, mayHaveSession } from "@/lib/api";
import type { Me, MfaChallenge, Role } from "@/lib/types";

interface AuthState {
  me: Me | null;
  loading: boolean;
  /** Re-fetch /auth/me (after profile changes, MFA, invitations...). */
  reload: () => Promise<Me | null>;
  /** Returns the user, or an MFA challenge that must be completed with verifyMfa. */
  login: (email: string, password: string) => Promise<Me | MfaChallenge>;
  verifyMfa: (mfaToken: string, code: string) => Promise<Me>;
  setMe: (me: Me | null) => void;
  logout: () => Promise<void>;
  hasRole: (...roles: Role[]) => boolean;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    if (!mayHaveSession()) {
      setMe(null);
      setLoading(false);
      return null;
    }
    try {
      const m = await api.get<Me>("/auth/me");
      setMe(m);
      return m;
    } catch (e) {
      if (!(e instanceof ApiError) || e.status !== 401) console.error(e);
      setMe(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    // Visitors who never signed in (public profiles, homepage): no session probe, no 401s in the console.
    const probe = mayHaveSession() ? api.get<Me>("/auth/me") : Promise.resolve(null);
    probe.then(
      (m) => alive && setMe(m),
      (e) => {
        if (!(e instanceof ApiError) || e.status !== 401) console.error(e);
        if (alive) setMe(null);
      },
    ).finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api.post<Me | MfaChallenge>("/auth/login", { email, password });
    if (!("mfa_required" in r && r.mfa_required === true && "mfa_token" in r)) setMe(r as Me);
    return r;
  }, []);

  const verifyMfa = useCallback(async (mfa_token: string, code: string) => {
    const m = await api.post<Me>("/auth/mfa/verify", { mfa_token, code });
    setMe(m);
    return m;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      setMe(null);
    }
  }, []);

  const hasRole = useCallback((...roles: Role[]) => !!me && roles.some((r) => me.roles.includes(r)), [me]);

  const value = useMemo(
    () => ({ me, loading, reload, login, verifyMfa, setMe, logout, hasRole }),
    [me, loading, reload, login, verifyMfa, logout, hasRole],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used inside <AuthProvider>");
  return v;
}

/** Where to send a user after sign-in. */
export function homeFor(me: Me): string {
  if (me.roles.includes("admin")) return "/admin";
  if (me.roles.includes("operator")) return "/printing";
  if (me.membership?.role === "admin") return "/company";
  return "/dashboard";
}
