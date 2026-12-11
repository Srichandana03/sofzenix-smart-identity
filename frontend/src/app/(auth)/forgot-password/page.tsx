"use client";

import Link from "next/link";
import { useState } from "react";

import { AuthCard, Field, FormError, FormSuccess } from "@/components/public/site";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/forgot-password", { email: email.trim() });
      setSent(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title="Reset your password"
      description="We will email you a link to choose a new password."
      footer={<Link href="/login" className="underline underline-offset-4">Back to sign in</Link>}
    >
      {sent ? (
        <FormSuccess>
          If an account exists for <strong>{email}</strong>, a reset link is on its way. The link expires in 1 hour.
        </FormSuccess>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Field id="email" label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <FormError message={error} />
          <Button type="submit" className="h-10 w-full" disabled={busy}>{busy ? "Sending…" : "Send reset link"}</Button>
        </form>
      )}
    </AuthCard>
  );
}
