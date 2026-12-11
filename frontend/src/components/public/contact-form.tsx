"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Field, FormError, FormSuccess } from "@/components/public/site";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api";

const TOPICS = [
  ["sales", "Sales & pricing"], ["corporate", "Company / bulk orders"], ["support", "Account support"],
  ["printing", "Printing & delivery"], ["other", "Something else"],
] as const;
type Topic = (typeof TOPICS)[number][0];

export function ContactForm() {
  const initial = useSearchParams().get("topic");
  const [f, setF] = useState({
    name: "", email: "", phone: "", company: "", message: "", website: "",
    topic: (TOPICS.some(([k]) => k === initial) ? initial : "sales") as Topic,
  });
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const errs = {
    name: f.name.trim().length < 2 ? "Enter your name" : undefined,
    email: /^\S+@\S+\.\S+$/.test(f.email) ? undefined : "Enter a valid email",
    message: f.message.trim().length < 10 ? "Tell us a little more (at least 10 characters)" : undefined,
  };
  const show = (k: keyof typeof errs) => (touched ? errs[k] : undefined);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (Object.values(errs).some(Boolean)) return;
    setBusy(true);
    setError(null);
    try {
      await api.post("/public/contact", {
        name: f.name.trim(), email: f.email.trim(), phone: f.phone.trim() || null, company: f.company.trim() || null,
        topic: f.topic, message: f.message.trim(), website: f.website,
      });
      setSent(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <div className="space-y-3">
        <FormSuccess>Thanks, {f.name.trim().split(" ")[0]}! Your message has been sent. We usually reply within one business day.</FormSuccess>
        <Button variant="outline" onClick={() => { setSent(false); setTouched(false); setF({ ...f, message: "" }); }}>Send another message</Button>
      </div>
    );
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="c-name" label="Name" required autoComplete="name" value={f.name} onChange={set("name")} error={show("name")} />
        <Field id="c-email" label="Email" type="email" required autoComplete="email" value={f.email} onChange={set("email")} error={show("email")} />
        <Field id="c-phone" label="Phone" type="tel" autoComplete="tel" value={f.phone} onChange={set("phone")} hint="Optional" />
        <Field id="c-company" label="Company" autoComplete="organization" value={f.company} onChange={set("company")} hint="Optional" />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="c-topic">Topic</Label>
        <select id="c-topic" value={f.topic} onChange={set("topic")}
                className="h-10 w-full rounded-lg border border-input bg-white px-3 text-sm focus-visible:outline-2 focus-visible:outline-gold">
          {TOPICS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="c-message">Message<span aria-hidden className="text-destructive">*</span></Label>
        <Textarea id="c-message" rows={5} className="min-h-32" maxLength={4000} value={f.message} onChange={set("message")}
                  aria-invalid={!!show("message") || undefined} aria-describedby={show("message") ? "c-message-error" : undefined} />
        {show("message") && <p id="c-message-error" className="text-xs text-destructive">{show("message")}</p>}
      </div>
      {/* honeypot: hidden from people and assistive tech */}
      <div aria-hidden className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
        <label htmlFor="c-website">Website</label>
        <input id="c-website" tabIndex={-1} autoComplete="off" value={f.website} onChange={set("website")} />
      </div>
      <FormError message={error} />
      <Button type="submit" className="h-11 px-6" disabled={busy}>{busy ? "Sending…" : "Send message"}</Button>
    </form>
  );
}
