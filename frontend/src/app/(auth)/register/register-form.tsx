"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { AccountTypeSwitch, AuthCard, Field, FormError, passwordProblem, safeNext } from "@/components/public/site";
import { ConsentCheckbox } from "@/components/public/consent";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import type { Me } from "@/lib/types";

export function RegisterForm() {
  const { setMe } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const [f, setF] = useState({ name: "", email: "", phone: "", password: "", confirm: "" });
  const [consent, setConsent] = useState(false);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const errs = {
    name: f.name.trim().length < 2 ? "Enter your full name" : undefined,
    email: /^\S+@\S+\.\S+$/.test(f.email) ? undefined : "Enter a valid email",
    phone: f.phone && !/^\+?[0-9 ()-]{7,20}$/.test(f.phone) ? "Enter a valid phone number" : undefined,
    password: passwordProblem(f.password),
    confirm: f.confirm !== f.password ? "Passwords do not match" : undefined,
    consent: consent ? undefined : "You must accept the terms and privacy policy",
  };
  const valid = Object.values(errs).every((v) => !v);
  const show = (k: keyof typeof errs) => (touched ? errs[k] : undefined);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!valid) return;
    setBusy(true);
    setError(null);
    try {
      const me = await api.post<Me>("/auth/register", {
        name: f.name.trim(), email: f.email.trim(), phone: f.phone.trim() || null, password: f.password, consent,
      });
      setMe(me);
      router.replace(next ?? "/dashboard");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title="Create your account"
      description="Build your digital visiting card or resume card in minutes."
      footer={<>Already registered? <Link href={`/login${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="font-medium text-foreground underline underline-offset-4">Sign in</Link></>}
    >
      {!next && <AccountTypeSwitch current="individual" />}
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field id="name" label="Full name" autoComplete="name" required value={f.name} onChange={set("name")} error={show("name")} />
        <Field id="email" label="Email" type="email" autoComplete="email" required value={f.email} onChange={set("email")} error={show("email")} />
        <Field id="phone" label="Mobile number" type="tel" autoComplete="tel" value={f.phone} onChange={set("phone")} error={show("phone")} hint="Optional, e.g. +91 98765 43210" />
        <Field id="password" label="Password" type="password" autoComplete="new-password" required value={f.password} onChange={set("password")} error={show("password")} hint="At least 8 characters with letters and numbers" />
        <Field id="confirm" label="Confirm password" type="password" autoComplete="new-password" required value={f.confirm} onChange={set("confirm")} error={show("confirm")} />
        <ConsentCheckbox checked={consent} onChange={setConsent} error={show("consent")} />
        <FormError message={error} />
        <Button type="submit" className="h-10 w-full" disabled={busy}>{busy ? "Creating account…" : "Create account"}</Button>
      </form>
    </AuthCard>
  );
}
