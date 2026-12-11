"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { Logo } from "@/components/app/common";
import { ConsentCheckbox } from "@/components/public/consent";
import { AccountTypeSwitch, Field, FormError, passwordProblem } from "@/components/public/site";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api";
import type { Me } from "@/lib/types";

const BANDS = ["1-10", "11-50", "51-200", "201-1000", "1000+"];
const PHONE = /^\+?[0-9 ()-]{7,20}$/;
const EMAIL = /^\S+@\S+\.\S+$/;
const GSTIN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

const EMPTY = {
  company_name: "", industry: "", website: "", address: "", city: "", state: "", postal_code: "",
  business_email: "", business_phone: "", gstin: "", employee_count: "",
  name: "", email: "", phone: "", password: "", confirm: "",
};

export default function RegisterCompanyPage() {
  const { setMe } = useAuth();
  const router = useRouter();
  const [f, setF] = useState(EMPTY);
  const [consent, setConsent] = useState(false);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const gstin = f.gstin.trim().toUpperCase();
  const errs: Partial<Record<keyof typeof EMPTY | "consent", string>> = {
    company_name: f.company_name.trim().length < 2 ? "Enter the registered company name" : undefined,
    business_email: EMAIL.test(f.business_email) ? undefined : "Enter a valid business email",
    business_phone: f.business_phone && !PHONE.test(f.business_phone) ? "Enter a valid phone number" : undefined,
    gstin: gstin && !GSTIN.test(gstin) ? "GSTIN format looks wrong (15 characters, e.g. 27AAPFU0939F1ZV)" : undefined,
    postal_code: f.postal_code && !/^[0-9A-Za-z -]{3,16}$/.test(f.postal_code) ? "Enter a valid postal code" : undefined,
    name: f.name.trim().length < 2 ? "Enter your full name" : undefined,
    email: EMAIL.test(f.email) ? undefined : "Enter a valid email",
    phone: f.phone && !PHONE.test(f.phone) ? "Enter a valid phone number" : undefined,
    password: passwordProblem(f.password),
    confirm: f.confirm !== f.password ? "Passwords do not match" : undefined,
    consent: consent ? undefined : "You must accept the terms and privacy policy",
  };
  const valid = Object.values(errs).every((v) => !v);
  const show = (k: keyof typeof errs) => (touched ? errs[k] : undefined);
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!valid) {
      setError("Please fix the highlighted fields.");
      return;
    }
    setBusy(true);
    setError(null);
    const opt = (v: string) => v.trim() || null;
    try {
      const me = await api.post<Me>("/auth/register-company", {
        name: f.name.trim(), email: f.email.trim(), phone: opt(f.phone), password: f.password, consent,
        company_name: f.company_name.trim(), industry: opt(f.industry), website: opt(f.website), address: opt(f.address),
        city: opt(f.city), state: opt(f.state), postal_code: opt(f.postal_code), business_email: f.business_email.trim(),
        business_phone: opt(f.business_phone), gstin: gstin || null, employee_count: f.employee_count || null,
      });
      setMe(me);
      router.replace("/company");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <div className="px-4 py-4"><Logo /></div>
      <main id="main" className="mx-auto max-w-3xl px-4 pb-16">
        <div className="max-w-md"><AccountTypeSwitch current="company" /></div>
        <h1 className="text-2xl font-semibold">Register your company</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Sofzenix verifies every company before employee onboarding and bulk orders are enabled. You can set up branding
          and departments while verification is pending.
        </p>
        <form onSubmit={submit} noValidate className="mt-6 space-y-6">
          <fieldset className="rounded-2xl border bg-white p-5 sm:p-6">
            <legend className="px-1 text-sm font-semibold">Company details</legend>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="company_name" label="Company name" required value={f.company_name} onChange={set("company_name")} error={show("company_name")} className="sm:col-span-2" autoComplete="organization" />
              <Field id="industry" label="Industry" value={f.industry} onChange={set("industry")} />
              <Field id="website" label="Website" type="url" placeholder="https://example.com" value={f.website} onChange={set("website")} autoComplete="url" />
              <Field id="business_email" label="Business email" type="email" required value={f.business_email} onChange={set("business_email")} error={show("business_email")} />
              <Field id="business_phone" label="Business phone" type="tel" value={f.business_phone} onChange={set("business_phone")} error={show("business_phone")} />
              <Field id="gstin" label="GSTIN" value={f.gstin} onChange={set("gstin")} error={show("gstin")} hint="Optional" maxLength={15} />
              <div className="space-y-1.5">
                <Label htmlFor="employee_count">Number of employees</Label>
                <select id="employee_count" value={f.employee_count} onChange={set("employee_count")}
                        className="h-10 w-full rounded-lg border border-input bg-white px-2.5 text-sm">
                  <option value="">Select…</option>
                  {BANDS.map((b) => <option key={b} value={b}>{b}</option>)}
                </select>
              </div>
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="address">Address</Label>
                <Textarea id="address" rows={2} value={f.address} onChange={set("address")} autoComplete="street-address" />
              </div>
              <Field id="city" label="City" value={f.city} onChange={set("city")} autoComplete="address-level2" />
              <Field id="state" label="State" value={f.state} onChange={set("state")} autoComplete="address-level1" />
              <Field id="postal_code" label="PIN / postal code" value={f.postal_code} onChange={set("postal_code")} error={show("postal_code")} autoComplete="postal-code" />
            </div>
          </fieldset>
          <fieldset className="rounded-2xl border bg-white p-5 sm:p-6">
            <legend className="px-1 text-sm font-semibold">Company administrator (you)</legend>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="name" label="Full name" required value={f.name} onChange={set("name")} error={show("name")} autoComplete="name" />
              <Field id="email" label="Your email" type="email" required value={f.email} onChange={set("email")} error={show("email")} autoComplete="email" />
              <Field id="phone" label="Your mobile" type="tel" value={f.phone} onChange={set("phone")} error={show("phone")} autoComplete="tel" />
              <div />
              <Field id="password" label="Password" type="password" required value={f.password} onChange={set("password")} error={show("password")} autoComplete="new-password" hint="At least 8 characters with letters and numbers" />
              <Field id="confirm" label="Confirm password" type="password" required value={f.confirm} onChange={set("confirm")} error={show("confirm")} autoComplete="new-password" />
            </div>
            <div className="mt-4"><ConsentCheckbox checked={consent} onChange={setConsent} error={show("consent")} /></div>
          </fieldset>
          <FormError message={error} />
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" className="h-10 px-5" disabled={busy}>{busy ? "Submitting…" : "Register company"}</Button>
            <span className="text-sm text-muted-foreground">
              Registering as an individual? <Link href="/register" className="underline underline-offset-4">Create a personal account</Link>
            </span>
          </div>
        </form>
      </main>
    </div>
  );
}
