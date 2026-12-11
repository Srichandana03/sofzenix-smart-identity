"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { homeFor, useAuth } from "@/components/app/auth-provider";
import { AuthCard, Field, FormError, safeNext } from "@/components/public/site";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/api";
import { COMMERCE_ENABLED, PUBLIC_SIGNUP_ENABLED } from "@/lib/features";
import type { Me } from "@/lib/types";

export function LoginForm() {
  const { login, verifyMfa } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const done = (me: Me) => router.replace(next ?? homeFor(me));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await login(email.trim(), password);
      // Two-factor codes belong to the switched-off commercial scope; the administrator signs in with email + password.
      if (COMMERCE_ENABLED && "mfa_token" in r) setMfaToken(r.mfa_token);
      else if ("mfa_token" in r) setError("Sign-in could not be completed. Please try again.");
      else done(r);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function submitMfa(e: React.FormEvent) {
    e.preventDefault();
    if (!mfaToken) return;
    setError(null);
    setBusy(true);
    try {
      done(await verifyMfa(mfaToken, code.trim()));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (COMMERCE_ENABLED && mfaToken) {
    return (
      <AuthCard title="Two-factor authentication" description="Enter the 6-digit code from your authenticator app.">
        <form onSubmit={submitMfa} className="space-y-4" noValidate>
          <Field id="code" label="Authentication code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}"
                 maxLength={6} required value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} autoFocus />
          <FormError message={error} />
          <Button type="submit" className="h-10 w-full" disabled={busy || code.length !== 6}>
            {busy ? "Verifying…" : "Verify and sign in"}
          </Button>
          <button type="button" className="text-sm text-muted-foreground underline underline-offset-4"
                  onClick={() => { setMfaToken(null); setCode(""); }}>
            Use a different account
          </button>
        </form>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Sign in"
      description="Welcome back to Sofzenix Smart Digital Identity."
      footer={!PUBLIC_SIGNUP_ENABLED ? "This sign-in is for the Sofzenix administrator only." :
        <>
          New here? <Link className="font-medium text-foreground underline underline-offset-4" href={`/register${next ? `?next=${encodeURIComponent(next)}` : ""}`}>Create an account</Link>
          {" · "}
          <Link className="font-medium text-foreground underline underline-offset-4" href="/register/company">Register a company</Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field id="email" label="Email" type="email" autoComplete="email" required value={email}
               onChange={(e) => setEmail(e.target.value)} />
        <Field id="password" label="Password" type="password" autoComplete="current-password" required value={password}
               onChange={(e) => setPassword(e.target.value)} />
        <div className="text-right text-sm">
          <Link href="/forgot-password" className="text-muted-foreground underline underline-offset-4 hover:text-foreground">Forgot password?</Link>
        </div>
        <FormError message={error} />
        <Button type="submit" className="h-10 w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
    </AuthCard>
  );
}
