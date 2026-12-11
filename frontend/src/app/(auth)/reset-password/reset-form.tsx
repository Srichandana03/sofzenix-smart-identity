"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { ADMIN_MIN_PASSWORD, AuthCard, Field, FormError, FormSuccess, passwordProblem } from "@/components/public/site";
import { PUBLIC_SIGNUP_ENABLED } from "@/lib/features";

// Without public sign-up the only account is the administrator's.
const MIN = PUBLIC_SIGNUP_ENABLED ? 8 : ADMIN_MIN_PASSWORD;
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { ButtonLink } from "@/components/public/button-link";

export function ResetForm() {
  const token = useSearchParams().get("token");
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(token ? null : "This reset link is incomplete. Request a new one.");
  const [busy, setBusy] = useState(false);

  const pwErr = passwordProblem(pw, MIN);
  const confirmErr = confirm !== pw ? "Passwords do not match" : undefined;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!token || pwErr || confirmErr) return;
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/reset-password", { token, new_password: pw });
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Choose a new password" footer={<Link href="/forgot-password" className="underline underline-offset-4">Request a new link</Link>}>
      {done ? (
        <div className="space-y-4">
          <FormSuccess>Your password was changed. All other sessions were signed out.</FormSuccess>
          <ButtonLink className="h-10 w-full" href="/login">Sign in</ButtonLink>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          <Field id="password" label="New password" type="password" autoComplete="new-password" required value={pw}
                 onChange={(e) => setPw(e.target.value)} error={touched ? pwErr : undefined} hint={`At least ${MIN} characters with letters and numbers`} />
          <Field id="confirm" label="Confirm new password" type="password" autoComplete="new-password" required value={confirm}
                 onChange={(e) => setConfirm(e.target.value)} error={touched ? confirmErr : undefined} />
          <FormError message={error} />
          <Button type="submit" className="h-10 w-full" disabled={busy || !token}>{busy ? "Saving…" : "Set new password"}</Button>
        </form>
      )}
    </AuthCard>
  );
}
