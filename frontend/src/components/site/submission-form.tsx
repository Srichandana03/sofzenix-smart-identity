"use client";

/**
 * "Get Your Card" form. The same fields and limits as the administrator's client form (components/admin/identity.tsx);
 * the backend validates again (POST /public/submissions). It only creates a private submission for review: no account,
 * no files, nothing published. One signed form token = one submission, so a double click or a retry after a lost
 * connection never creates a second one.
 */
import { Loader2, Plus, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

import { useCardChoice } from "@/components/site/choice";
import { ApiError, api } from "@/lib/api";
import { CARD_DESIGNS, designByCode, flatImage } from "@/lib/card-designs";
import { cn } from "@/lib/utils";

type Values = Record<"full_name" | "designation" | "company_name" | "mobile" | "whatsapp" | "email" | "website" | "office_address" | "about_company" | "notes", string>;
type LinkRow = { platform: string; url: string };
type Errors = Record<string, string>;

const BLANK: Values = { full_name: "", designation: "", company_name: "", mobile: "", whatsapp: "", email: "", website: "", office_address: "", about_company: "", notes: "" };
const PLATFORMS = [["linkedin", "LinkedIn"], ["instagram", "Instagram"], ["facebook", "Facebook"], ["twitter", "X (Twitter)"], ["youtube", "YouTube"], ["github", "GitHub"], ["behance", "Behance"], ["dribbble", "Dribbble"], ["portfolio", "Portfolio"], ["other", "Other"]];
const MAX_LINKS = 6;
const MIN_FILL_MS = 3200; // the server refuses forms sent faster than a person can type

const PHONE = /^\+?[0-9 ()-]{7,20}$/; // backend schemas.PHONE_RE
const WEB = /^(https?:\/\/)?[^\s/@]+\.[^\s/@.]{2,}([/?#]\S*)?$/i;

function validate(v: Values, links: LinkRow[], consent: boolean): Errors {
  const e: Errors = {};
  if (v.full_name.trim().length < 2) e.full_name = "Enter your full name.";
  if (!v.mobile.trim()) e.mobile = "Enter your mobile number.";
  else if (!PHONE.test(v.mobile.trim()) || v.mobile.replace(/\D/g, "").length < 7) e.mobile = "Enter a valid number, for example +91 98765 43210.";
  if (v.whatsapp.trim() && !PHONE.test(v.whatsapp.trim())) e.whatsapp = "Enter a valid number, for example +91 98765 43210.";
  if (!v.email.trim()) e.email = "Enter your email address.";
  else if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.email.trim())) e.email = "Enter a valid email address, for example name@company.com.";
  if (v.website.trim() && !WEB.test(v.website.trim())) e.website = "Enter a valid web address, for example www.company.com.";
  links.forEach((l, i) => {
    if (l.url.trim() && !WEB.test(l.url.trim())) e[`link_${i}`] = "Enter a valid web address, for example linkedin.com/in/yourname.";
  });
  if (!consent) e.consent = "Please agree before sending your details.";
  return e;
}

const without = (e: Errors, key: string): Errors => Object.fromEntries(Object.entries(e).filter(([k]) => k !== key));

/** Server messages back onto the fields they belong to. */
function serverErrors(detail: unknown, rows: number[]): Errors {
  const e: Errors = {};
  if (!Array.isArray(detail)) return e;
  for (const d of detail as { loc?: (string | number)[]; msg?: string }[]) {
    const [field, i] = d.loc ?? [];
    const msg = (d.msg ?? "Please check this field.").replace(/^Value error, /, "");
    if (field === "social_links" && typeof i === "number") e[`link_${rows[i] ?? i}`] = msg;
    else if (typeof field === "string") e[field] = msg;
  }
  return e;
}

const inputClass = "block w-full border border-cocoa/45 bg-white/70 px-3.5 text-base text-noir placeholder:text-cocoa/60 outline-none transition-colors hover:border-cocoa focus-visible:border-cocoa focus-visible:ring-2 focus-visible:ring-bronze aria-invalid:border-red-800 aria-invalid:ring-red-800/30";
const ringLight = "outline-none focus-visible:ring-2 focus-visible:ring-bronze focus-visible:ring-offset-2 focus-visible:ring-offset-ivory";

function TextInput({ id, name, label, error, hint, required, multiline, className, ...rest }: {
  id: string; name: string; label: string; error?: string; hint?: string; required?: boolean; multiline?: boolean; className?: string;
} & Omit<React.ComponentProps<"input">, "id" | "name" | "className">) {
  const described = [error && `${id}-e`, hint && `${id}-h`].filter(Boolean).join(" ") || undefined;
  const shared = { id, name, "aria-invalid": error ? true : undefined, "aria-describedby": described, "aria-required": required || undefined };
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-cocoa">
        {label}{required ? <span className="text-red-800" aria-hidden> *</span> : <span className="font-normal text-cocoa/75"> (optional)</span>}
      </label>
      {multiline
        ? <textarea rows={4} {...shared} {...(rest as unknown as React.ComponentProps<"textarea">)} className={cn(inputClass, "py-3 leading-relaxed")} />
        : <input {...shared} {...rest} className={cn(inputClass, "h-12")} />}
      {hint && <p id={`${id}-h`} className="mt-1.5 text-sm text-cocoa/80">{hint}</p>}
      {error && <p id={`${id}-e`} className="mt-1.5 text-sm font-medium text-red-800">{error}</p>}
    </div>
  );
}

function Group({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <fieldset className="border-t border-cocoa/25 pt-8">
      <legend className="float-left w-full font-display text-2xl font-bold tracking-[-0.02em] text-cocoa">{title}</legend>
      {note && <p className="clear-both pt-1 text-sm text-cocoa/80">{note}</p>}
      <div className="clear-both grid gap-x-6 gap-y-5 pt-5 sm:grid-cols-2">{children}</div>
    </fieldset>
  );
}

export function SubmissionForm() {
  const uid = useId();
  const { design, setDesign } = useCardChoice();
  const [v, setV] = useState<Values>(BLANK);
  const [links, setLinks] = useState<LinkRow[]>([{ platform: "linkedin", url: "" }]);
  const [consent, setConsent] = useState(false);
  const [trap, setTrap] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ reference: string; design: string } | null>(null);
  const token = useRef<{ value: Promise<string>; at: number } | null>(null);
  const sending = useRef(false);
  const form = useRef<HTMLFormElement>(null);
  const doneHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (done) doneHeading.current?.focus();
  }, [done]);

  /** A form token is fetched when someone starts filling in the form, not on every page view. */
  function start(renew = false) {
    if (token.current && !renew) return token.current;
    const entry = { value: api.get<{ token: string }>("/public/submission-form").then((r) => r.token), at: Date.now() };
    entry.value.catch(() => {
      if (token.current === entry) token.current = null; // try again at the next step
    });
    token.current = entry;
    return entry;
  }

  const field = (name: keyof Values) => ({
    id: `${uid}-${name}`, name, value: v[name], error: errors[name],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
      const value = e.target.value;
      setV((x) => ({ ...x, [name]: value }));
      if (errors[name]) setErrors((x) => without(x, name));
    },
    onBlur: () => {
      // check a field once it has been filled in; missing fields are reported on submit
      if (!v[name].trim()) return;
      const msg = validate(v, links, consent)[name];
      setErrors((x) => (msg ? { ...x, [name]: msg } : without(x, name)));
    },
  });

  function showErrors(e: Errors) {
    setErrors(e);
    setProblem(Object.keys(e).length ? "Some details need your attention. They are marked below." : null);
    requestAnimationFrame(() => form.current?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus());
  }

  async function send(retried = false): Promise<{ reference: string }> {
    const t = start(retried);
    const value = await t.value;
    const wait = t.at + MIN_FILL_MS - Date.now();
    if (wait > 0) await new Promise((r) => setTimeout(r, wait));
    const text = (s: string) => s.trim() || null;
    const filled = links.filter((l) => l.url.trim());
    try {
      return await api.post<{ reference: string }>("/public/submissions", {
        ...Object.fromEntries(Object.entries(v).map(([k, s]) => [k, text(s)])),
        social_links: filled.map((l) => ({ platform: l.platform, url: l.url.trim() })),
        card_design: design, consent: true, form_token: value, reference_code: trap,
      });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && !retried) return send(true); // the form was open for hours
      throw e;
    }
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    if (sending.current) return;
    const found = validate(v, links, consent);
    if (Object.keys(found).length) return showErrors(found);
    sending.current = true;
    setBusy(true);
    setErrors({});
    setProblem(null);
    try {
      const r = await send();
      setDone({ reference: r.reference, design });
      token.current = null;
    } catch (e) {
      const rows = links.map((l, i) => (l.url.trim() ? i : -1)).filter((i) => i >= 0);
      if (e instanceof ApiError && e.status === 422) {
        const mapped = serverErrors(e.detail, rows);
        showErrors(mapped);
        setProblem("Some details need your attention. They are marked below.");
      } else if (e instanceof ApiError && e.status < 500) setProblem(e.message);
      else setProblem("Your details could not be sent. Check your connection and try again. Nothing you typed is lost.");
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  function again() {
    setV(BLANK);
    setLinks([{ platform: "linkedin", url: "" }]);
    setConsent(false);
    setDone(null);
    requestAnimationFrame(() => document.getElementById("form-heading")?.focus());
  }

  if (done) {
    const d = designByCode(done.design);
    return (
      <div data-testid="submission-success" className="grid gap-8 border-t border-cocoa/25 pt-10 sm:grid-cols-[1fr_16rem]">
        <div className="success-in">
          <span className="tick-circle grid size-12 place-items-center rounded-full bg-cocoa text-ivory">
            <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <path className="tick-path" d="M5 12.5l4.5 4.5L19 7.5" />
            </svg>
          </span>
          <h3 ref={doneHeading} tabIndex={-1} style={{ "--i": 1 } as React.CSSProperties} className="mt-6 font-display text-4xl font-extrabold tracking-[-0.035em] text-cocoa outline-none">Thank you. We have your details.</h3>
          <p role="status" style={{ "--i": 2 } as React.CSSProperties} className="mt-4 max-w-[52ch] leading-relaxed text-cocoa/90">
            The Sofzenix team will review them and prepare your profile and card. Nothing is public yet: your profile is
            published only after the review.</p>
          <p style={{ "--i": 3 } as React.CSSProperties} className="mt-6 text-cocoa">Your reference: <strong className="whitespace-nowrap font-mono text-lg" data-testid="submission-reference">{done.reference}</strong></p>
          <button type="button" onClick={again} style={{ "--i": 4 } as React.CSSProperties} className={cn("mt-8 inline-flex min-h-11 items-center border-b border-bronze font-medium text-cocoa", ringLight)}>Send details for another person</button>
        </div>
        <figure className="success-in">
          {/* eslint-disable-next-line @next/next/no-img-element -- pre-sized local file */}
          <img src={flatImage(d.code, "front")} width={1012} height={638} alt={`${d.name} design, shown with Sofzenix branding`} style={{ "--i": 2 } as React.CSSProperties} className="w-full rounded-[3.7%] shadow-[0_18px_40px_-18px_rgba(40,21,12,.6)]" />
          <figcaption style={{ "--i": 3 } as React.CSSProperties} className="mt-3 text-sm text-cocoa/80">Design chosen: {d.name}</figcaption>
        </figure>
      </div>
    );
  }

  return (
    <form ref={form} onSubmit={submit} onFocusCapture={() => void start()} noValidate aria-labelledby="form-heading" className="space-y-10">
      <p className="text-sm text-cocoa/80">Fields marked <span className="text-red-800">*</span> are needed. Everything else can be added later.</p>
      {problem && <p role="alert" className="border-l-4 border-red-800 bg-white/70 px-4 py-3 text-red-900">{problem}</p>}

      <fieldset className="border-t border-cocoa/25 pt-8">
        <legend className="float-left w-full font-display text-2xl font-bold tracking-[-0.02em] text-cocoa">Your card design</legend>
        <div className="clear-both grid items-start gap-6 pt-5 sm:grid-cols-[1fr_15rem]">
          <div className="grid grid-cols-[repeat(auto-fill,minmax(8.75rem,1fr))] gap-2">
            {CARD_DESIGNS.map((d) => (
              <label key={d.code} className="relative cursor-pointer">
                <input type="radio" name="card_design" value={d.code} checked={design === d.code} onChange={() => setDesign(d.code)} className="peer sr-only" />
                <span className="flex min-h-12 items-center gap-2.5 border border-cocoa/30 px-2.5 py-2 text-sm leading-tight text-cocoa transition-colors hover:border-cocoa peer-checked:border-cocoa peer-checked:bg-white/80 peer-checked:ring-1 peer-checked:ring-cocoa motion-safe:transition-[transform,border-color,background-color] motion-safe:duration-300 motion-safe:peer-checked:-translate-y-0.5 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-bronze">
                  <span aria-hidden className="grid h-5 w-8 shrink-0 place-items-center ring-1 ring-cocoa/30" style={{ background: d.face }}><span className="h-0.5 w-4" style={{ background: d.ink }} /></span>
                  {d.short}
                </span>
              </label>
            ))}
          </div>
          <figure className="max-w-60">
            {/* eslint-disable-next-line @next/next/no-img-element -- pre-sized local file */}
            <img key={design} src={flatImage(design, "front")} width={1012} height={638} loading="lazy" alt={`${designByCode(design).name} design, shown with Sofzenix branding`} className="choice-pop w-full rounded-[3.7%] shadow-[0_18px_40px_-18px_rgba(40,21,12,.6)]" />
            <figcaption aria-live="polite" className="mt-3 text-sm text-cocoa/80">{designByCode(design).name}</figcaption>
          </figure>
        </div>
      </fieldset>

      <Group title="About you">
        <TextInput {...field("full_name")} label="Full name" required maxLength={200} autoComplete="name" placeholder="As it should appear on the card" className="sm:col-span-2" />
        <TextInput {...field("designation")} label="Designation" maxLength={200} autoComplete="organization-title" placeholder="For example, Managing Director" />
        <TextInput {...field("company_name")} label="Company or business name" maxLength={200} autoComplete="organization" placeholder="Your company" />
      </Group>

      <Group title="Contact details" note="These become the contact actions on your digital profile.">
        <TextInput {...field("mobile")} label="Mobile number" required type="tel" inputMode="tel" autoComplete="tel" maxLength={20} placeholder="+91 98765 43210" />
        <TextInput {...field("whatsapp")} label="WhatsApp or additional number" type="tel" inputMode="tel" autoComplete="off" maxLength={20} placeholder="+91 98765 43210" />
        <TextInput {...field("email")} label="Email address" required type="email" autoComplete="email" maxLength={254} placeholder="name@company.com" />
        <TextInput {...field("website")} label="Company website" type="url" inputMode="url" autoComplete="url" maxLength={500} placeholder="www.company.com" />
        <TextInput {...field("office_address")} label="Business address" multiline maxLength={1000} autoComplete="street-address" placeholder="Building, street, city and PIN code" className="sm:col-span-2" />
      </Group>

      <Group title="Professional links">
        <ul className="space-y-4 sm:col-span-2">
          {links.map((l, i) => {
            const id = `${uid}-link-${i}`;
            const error = errors[`link_${i}`];
            return (
              <li key={i}>
                <div className="grid grid-cols-[1fr_auto] gap-2 sm:grid-cols-[11rem_1fr_auto]">
                  <select aria-label={`Link ${i + 1}: platform`} value={l.platform} className={cn(inputClass, "col-span-2 h-12 sm:col-span-1")}
                          onChange={(e) => setLinks(links.map((x, j) => (j === i ? { ...x, platform: e.target.value } : x)))}>
                    {PLATFORMS.map(([p, label]) => <option key={p} value={p}>{label}</option>)}
                  </select>
                  <input aria-label={`Link ${i + 1}: web address`} id={id} type="url" inputMode="url" autoComplete="off" maxLength={500} value={l.url} placeholder="linkedin.com/in/yourname"
                         aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-e` : undefined} className={cn(inputClass, "h-12 min-w-0")}
                         onChange={(e) => {
                           setLinks(links.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)));
                           if (error) setErrors((x) => without(x, `link_${i}`));
                         }} />
                  <button type="button" aria-label={`Remove link ${i + 1}`} disabled={links.length === 1 && !l.url} className={cn("grid size-12 place-items-center text-cocoa disabled:opacity-30", ringLight)}
                          onClick={() => {
                            setLinks(links.length === 1 ? [{ platform: "linkedin", url: "" }] : links.filter((_, j) => j !== i));
                            setErrors((x) => Object.fromEntries(Object.entries(x).filter(([k]) => !k.startsWith("link_"))));
                          }}>
                    <X className="size-5" aria-hidden />
                  </button>
                </div>
                {error && <p id={`${id}-e`} className="mt-1.5 text-sm font-medium text-red-800">{error}</p>}
              </li>
            );
          })}
        </ul>
        {links.length < MAX_LINKS && (
          <button type="button" onClick={() => setLinks([...links, { platform: "instagram", url: "" }])} className={cn("inline-flex min-h-11 items-center gap-2 justify-self-start font-medium text-cocoa underline decoration-bronze underline-offset-4", ringLight)}>
            <Plus className="size-4" aria-hidden /> Add another link
          </button>
        )}
      </Group>

      <Group title="Anything else">
        <TextInput {...field("about_company")} label="About your business" multiline maxLength={3000} placeholder="What you do, in a few sentences" hint="Can be shown on your digital profile." className="sm:col-span-2" />
        <TextInput {...field("notes")} label="Notes for Sofzenix" multiline maxLength={2000} placeholder="Colours, requirements or questions" hint="Only the Sofzenix team sees this. It is never published." className="sm:col-span-2" />
      </Group>

      {/* Hidden from people and assistive technology; automated form fillers complete it and are ignored. */}
      <div aria-hidden className="absolute -left-[200vw] size-px overflow-hidden">
        <label htmlFor={`${uid}-ref`}>Leave this empty</label>
        <input id={`${uid}-ref`} name="reference_code" tabIndex={-1} autoComplete="off" value={trap} onChange={(e) => setTrap(e.target.value)} />
      </div>

      <div className="border-t border-cocoa/25 pt-8">
        <label className="flex cursor-pointer items-start gap-3 leading-relaxed text-cocoa">
          <input type="checkbox" checked={consent} aria-invalid={errors.consent ? true : undefined} aria-describedby={errors.consent ? `${uid}-consent-e` : undefined} aria-required
                 onChange={(e) => {
                   setConsent(e.target.checked);
                   if (errors.consent) setErrors((x) => without(x, "consent"));
                 }}
                 className={cn("mt-1 size-5 shrink-0 accent-cocoa", ringLight)} />
          <span>I agree that Sofzenix may store these details and use them to prepare my card and digital profile, as described in the{" "}
            <Link href="/privacy#website-form" target="_blank" className="font-medium underline decoration-bronze underline-offset-4">privacy notice<span className="sr-only"> (opens in a new tab)</span></Link>.
            <span className="text-red-800" aria-hidden> *</span></span>
        </label>
        {errors.consent && <p id={`${uid}-consent-e`} className="mt-1.5 text-sm font-medium text-red-800">{errors.consent}</p>}
        <button type="submit" disabled={busy} aria-busy={busy}
                className={cn("mt-8 inline-flex min-h-14 w-full items-center justify-center gap-2 bg-cocoa px-10 text-base font-medium text-ivory transition-colors hover:bg-noir disabled:opacity-80 sm:w-auto", ringLight)}>
          {busy && <Loader2 className="size-5 motion-safe:animate-spin" aria-hidden />}{busy ? "Sending your details…" : "Send my details"}
        </button>
        <p className="mt-3 text-sm text-cocoa/80">The Sofzenix team reviews every request before anything is published.</p>
      </div>
    </form>
  );
}
