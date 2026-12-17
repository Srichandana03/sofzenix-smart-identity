"use client";

import {
  Award, Briefcase, Clock, Download, ExternalLink, Eye, FileText, Globe, GraduationCap, Languages, Lock, Mail, MapPin,
  MessageCircle, Phone, Share2, UserPlus, Wrench,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { ErrorState, Loading, Logo, useApi } from "@/components/app/common";
import { FormError, FormSuccess } from "@/components/public/site";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { API, api, ApiError, errorMessage } from "@/lib/api";
import { PUBLIC_SIGNUP_ENABLED } from "@/lib/features";
import { brochureType, fileSize, humanize, initials } from "@/lib/format";
import type { Brochure, ProfileContent, ProfileTheme, PublicProfile, SectionRow } from "@/lib/types";
import { ButtonLink, ButtonA } from "@/components/public/button-link";

const str = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v : null);
/** Only http(s) URLs become links (defence in depth: the API validates too; older published versions may not). */
const link = (v: unknown): string | null => { const u = str(v); return u && /^https?:\/\//i.test(u.trim()) ? u.trim() : null; };

function digits(phone: string): string {
  return phone.replace(/[^0-9]/g, "");
}

function Shell({ children, noindex, wide, theme = "classic", embedded }: {
  children: React.ReactNode; noindex?: boolean; wide?: boolean; theme?: ProfileTheme; embedded?: boolean;
}) {
  const width = wide ? "max-w-5xl" : "max-w-3xl";
  const dark = theme === "signature";
  if (embedded) {  // admin preview: inside the console's own landmarks
    return (
      <div className={`bg-background ${dark ? "theme-signature" : ""}`}>
        <div className={`mx-auto w-full ${width} px-4 py-6 sm:py-10`}>{children}</div>
      </div>
    );
  }
  return (
    <div className={`flex min-h-screen flex-col bg-background ${dark ? "theme-signature" : ""}`}>
      {noindex && <meta name="robots" content="noindex, nofollow" />}
      <header className={dark ? "border-b border-border bg-[#0b0b0c]" : "border-b bg-white"}>
        <div className={`mx-auto flex h-14 ${width} items-center px-4`}><Logo light={dark} /></div>
      </header>
      <main id="main" className={`mx-auto w-full ${width} flex-1 px-4 py-6 sm:py-10`}>{children}</main>
      <footer className={dark ? "border-t border-border bg-[#050505] text-[#bba985]" : "border-t bg-[#111827] text-slate-300"}>
        <div className={`mx-auto flex ${width} flex-col items-center justify-between gap-3 px-4 py-5 text-sm sm:flex-row`}>
          <p>Digital identity by <Link href="/" className="font-semibold text-gold underline-offset-4 hover:underline">Sofzenix</Link></p>
          {PUBLIC_SIGNUP_ENABLED && <Link href="/register" className="underline underline-offset-4 hover:text-white">Create your own digital card</Link>}
        </div>
      </footer>
    </div>
  );
}

export function PublicProfileView({ slug }: { slug: string }) {
  return (
    <Suspense fallback={<Loading label="Loading profile…" />}>
      <ProfileLoader slug={slug} />
    </Suspense>
  );
}

function ProfileLoader({ slug }: { slug: string }) {
  const params = useSearchParams();
  const share = params.get("share");
  const src = params.get("src");
  const { data, error, loading, reload } = useApi(
    () => api.get<PublicProfile>(`/public/profiles/${encodeURIComponent(slug)}`, { share, src: src === "qr" || src === "share" ? src : undefined }),
    [slug, share, src],
  );

  if (loading && !data) return <Loading label="Loading profile…" />;
  if (error) {
    if (error instanceof ApiError && error.status === 404) {
      return (
        <Shell noindex>
          <div className="rounded-2xl border bg-white p-8 text-center">
            <h1 className="text-xl font-semibold">Profile not available</h1>
            <p className="mt-2 text-sm text-muted-foreground">This profile does not exist or is not published right now.</p>
          </div>
        </Shell>
      );
    }
    return <Shell noindex><ErrorState error={error} retry={reload} /></Shell>;
  }
  if (!data) return null;
  if (data.result === "restricted") return <Restricted profile={data} />;
  return <Profile profile={data} share={share} />;
}

// ------------------------------------------------------------------ restricted
function Restricted({ profile }: { profile: PublicProfile }) {
  const { me } = useAuth();
  const [message, setMessage] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function request(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post(`/public/profiles/${encodeURIComponent(profile.slug)}/access-requests`, { message: message.trim() || null });
      setSent(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const next = encodeURIComponent(`/p/${profile.slug}`);
  return (
    <Shell noindex>
      <div className="rounded-2xl border bg-white p-6 sm:p-8">
        <div className="flex items-center gap-3">
          <span className="grid size-12 place-items-center rounded-full bg-muted"><Lock className="size-5 text-slate" aria-hidden /></span>
          <div>
            <h1 className="text-xl font-semibold">{profile.display_name ?? "Private profile"}</h1>
            <p className="text-sm text-muted-foreground">This {profile.type === "resume" ? "resume" : "profile"} is private. The owner decides who can see it.</p>
          </div>
        </div>
        <div className="mt-6">
          {!me ? (
            <div className="flex flex-wrap gap-2">
              <ButtonLink href={`/login?next=${next}`}>Sign in to request access</ButtonLink>
              <ButtonLink variant="outline" href={`/register?next=${next}`}>Create an account</ButtonLink>
            </div>
          ) : sent ? (
            <FormSuccess>Request sent. You will be notified when the owner decides.</FormSuccess>
          ) : (
            <form onSubmit={request} className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="msg">Message to the owner (optional)</Label>
                <Textarea id="msg" maxLength={500} rows={3} value={message} onChange={(e) => setMessage(e.target.value)}
                          placeholder="e.g. We met at the Bengaluru tech expo." />
              </div>
              <FormError message={error} />
              <Button type="submit" disabled={busy}>{busy ? "Sending…" : "Request access"}</Button>
            </form>
          )}
        </div>
      </div>
    </Shell>
  );
}

// ------------------------------------------------------------------ full profile
function track(slug: string, detail: string) {
  api.post(`/public/profiles/${encodeURIComponent(slug)}/events`, { type: "contact_click", detail }).catch(() => {});
}

function ActionLink({ href, label, icon: Icon, onClick, external, download }: {
  href: string; label: string; icon: typeof Phone; onClick?: () => void; external?: boolean; download?: boolean;
}) {
  return (
    <a
      href={href}
      onClick={onClick}
      download={download || undefined}
      {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
      className="flex min-h-12 items-center gap-2.5 rounded-xl border border-border bg-card px-3.5 py-2 text-sm font-medium text-card-foreground transition-colors hover:border-gold hover:bg-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold"
    >
      <Icon className="size-4 shrink-0 text-gold-ink" aria-hidden />
      <span>{label}</span>
      {external && <span className="sr-only">(opens in a new tab)</span>}
    </a>
  );
}

function Section({ title, icon: Icon, children }: { title: string; icon: typeof Phone; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-5 text-card-foreground sm:p-6" aria-labelledby={`h-${title}`}>
      <h2 id={`h-${title}`} className="mb-4 flex items-center gap-2 text-base font-semibold">
        <Icon className="size-4 text-gold-ink" aria-hidden /> {title}
      </h2>
      {children}
    </section>
  );
}

/** Optional company brochure, shown only when the published profile has one. Viewing uses the browser's own PDF/image
 * viewer in a new tab (all pages, native zoom); downloading gives the original file. Browsers without an inline PDF
 * viewer simply download it from either button. */
function BrochureSection({ brochure, slug, signature }: { brochure: Brochure; slug: string; signature: boolean }) {
  return (
    <section data-testid="brochure-section" aria-labelledby="h-brochure"
             className="rounded-2xl border border-border bg-card p-5 text-card-foreground sm:p-6">
      <div className="flex items-start gap-4">
        <div className="grid size-12 shrink-0 place-items-center rounded-xl border border-gold/60 bg-[#0b0b0c]">
          <FileText className="size-6 text-gold" aria-hidden />
        </div>
        <div className="min-w-0 flex-1">
          <h2 id="h-brochure" className="text-base font-semibold">Company Brochure</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">Explore our company, products and services.</p>
          <p className="mt-1 truncate text-xs text-muted-foreground" title={brochure.name}>
            {brochure.name} · {brochureType(brochure.mime)} · {fileSize(brochure.bytes)}</p>
        </div>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        <ButtonA href={brochure.view_url} target="_blank" rel="noopener noreferrer"
                 className={signature ? "bg-gold text-[#0b0b0c] hover:bg-gold/90" : undefined}
                 onClick={() => track(slug, "brochure:view")}>
          <Eye aria-hidden /> View Brochure<span className="sr-only"> (opens in a new tab)</span>
        </ButtonA>
        <ButtonA variant="outline" href={brochure.download_url} download={brochure.name}
                 onClick={() => track(slug, "brochure:download")}>
          <Download aria-hidden /> Download Brochure
        </ButtonA>
      </div>
    </section>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2022-01" -> "Jan 2022", "2021" stays "2021"; anything else is shown as entered. */
function ym(v: unknown): string | null {
  const t = str(v);
  if (!t) return null;
  const m = /^(\d{4})-(\d{2})/.exec(t);
  return m && Number(m[2]) >= 1 && Number(m[2]) <= 12 ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : t;
}

function period(r: SectionRow): string {
  const start = ym(r.start_date);
  const end = r.is_current ? "Present" : ym(r.end_date);
  return [start, end].filter(Boolean).join(" – ");
}

const PLATFORMS: Record<string, string> = {
  linkedin: "LinkedIn", github: "GitHub", gitlab: "GitLab", twitter: "X (Twitter)", x: "X", instagram: "Instagram",
  facebook: "Facebook", youtube: "YouTube", behance: "Behance", dribbble: "Dribbble", medium: "Medium",
  stackoverflow: "Stack Overflow", website: "Website", portfolio: "Portfolio",
};
const platformName = (p: string | null) => (p ? PLATFORMS[p.toLowerCase()] ?? humanize(p) : "Link");

export function PublicProfileCard(props: { profile: PublicProfile; share: string | null }) {
  return <Profile {...props} embedded />;
}

function Profile({ profile, share, embedded }: { profile: PublicProfile; share: string | null; embedded?: boolean }) {
  const c = profile.content as ProfileContent;
  const v = c.visiting;
  const r = c.resume;
  const sec = c.sections ?? {};
  const slug = profile.slug;
  const whatsapp = v?.whatsapp ?? r?.whatsapp ?? null;
  const website = link(v?.website) ?? link(r?.portfolio_url);
  const org = v?.business_name ?? c.company?.name ?? r?.current_company ?? null;
  const shareQs = share ? `?share=${encodeURIComponent(share)}` : "";
  const [copied, setCopied] = useState(false);
  const signature = c.theme === "signature";
  // A photo that fails to load (expired link, removed file) is hidden instead of showing a broken image.
  const [photoFailed, setPhotoFailed] = useState(false);
  const photo = photoFailed ? null : profile.photo_url;
  // Signature (client) profiles show the personal photo only when one is published: no placeholder, no empty frame.
  const avatar = !signature || !!photo;
  // Directions: the owner's own Maps link, else a Maps search for the address they published (never invented).
  const directions = link(v?.maps_url) ?? (v?.address ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(v.address)}` : null);

  async function doShare() {
    const url = profile.page_url ?? window.location.href.split("?")[0];
    api.post(`/public/profiles/${encodeURIComponent(slug)}/events`, { type: "share" }).catch(() => {});
    if (navigator.share) {
      try {
        await navigator.share({ title: c.display_name, url });
        return;
      } catch {
        /* cancelled: fall back to copy */
      }
    }
    await navigator.clipboard?.writeText(url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  const skillGroups = Object.entries(
    (sec.skills ?? []).reduce<Record<string, SectionRow[]>>((acc, sk) => {
      const k = str(sk.category) ?? "Skills";
      (acc[k] ??= []).push(sk);
      return acc;
    }, {}),
  );
  const resumeMain = (
    <>
        {(sec.experience?.length ?? 0) > 0 && (
          <Section title="Experience" icon={Briefcase}>
            <ol className="space-y-4">
              {sec.experience!.map((e) => (
                <li key={e.id} className="border-l-2 border-gold pl-4">
                  <p className="font-medium">{str(e.role)}</p>
                  <p className="text-sm text-muted-foreground">{str(e.company)}{period(e) ? ` · ${period(e)}` : ""}</p>
                  {str(e.responsibilities) && <p className="mt-1 whitespace-pre-line text-sm">{str(e.responsibilities)}</p>}
                </li>
              ))}
            </ol>
          </Section>
        )}
        {(sec.education?.length ?? 0) > 0 && (
          <Section title="Education" icon={GraduationCap}>
            <ul className="space-y-3">
              {sec.education!.map((e) => (
                <li key={e.id}>
                  <p className="font-medium">{[str(e.degree), str(e.specialization)].filter(Boolean).join(", ") || str(e.institution)}</p>
                  <p className="text-sm text-muted-foreground">
                    {[str(e.institution), period(e), str(e.grade)].filter(Boolean).join(" · ")}
                  </p>
                </li>
              ))}
            </ul>
          </Section>
        )}
        {(sec.projects?.length ?? 0) > 0 && (
          <Section title="Projects" icon={FileText}>
            <ul className="space-y-4">
              {sec.projects!.map((p) => (
                <li key={p.id}>
                  <p className="font-medium">
                    {link(p.link) ? (
                      <a href={link(p.link)!} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline underline-offset-4">
                        {str(p.title)} <ExternalLink className="size-3.5" aria-hidden /><span className="sr-only">(opens in a new tab)</span>
                      </a>
                    ) : str(p.title)}
                  </p>
                  {str(p.description) && <p className="mt-1 text-sm">{str(p.description)}</p>}
                  {Array.isArray(p.technologies) && p.technologies.length > 0 && (
                    <p className="mt-1 text-xs text-muted-foreground">{(p.technologies as string[]).join(" · ")}</p>
                  )}
                </li>
              ))}
            </ul>
          </Section>
        )}
        {(sec.achievements?.length ?? 0) > 0 && (
          <Section title="Achievements" icon={Award}>
            <ul className="space-y-2">
              {sec.achievements!.map((a) => (
                <li key={a.id} className="text-sm">
                  <span className="font-medium">{str(a.title)}</span>
                  {str(a.description) && <span className="text-muted-foreground"> — {str(a.description)}</span>}
                </li>
              ))}
            </ul>
          </Section>
        )}
      </>
  );
  const resumeSide = (
    <>
        {skillGroups.length > 0 && (
          <Section title="Skills" icon={Wrench}>
            <div className="space-y-4">
              {skillGroups.map(([cat, rows]) => (
                <div key={cat}>
                  {skillGroups.length > 1 && <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{cat}</h3>}
                  <ul className="flex flex-wrap gap-2">
                    {rows.map((sk) => (
                      <li key={sk.id} className="rounded-full bg-muted px-3 py-1 text-sm">
                        {str(sk.name)}{str(sk.proficiency) && <span className="ml-1 text-xs text-muted-foreground">· {humanize(str(sk.proficiency))}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </Section>
        )}
        {(sec.certifications?.length ?? 0) > 0 && (
          <Section title="Certifications" icon={Award}>
            <ul className="space-y-3">
              {sec.certifications!.map((ce) => (
                <li key={ce.id} className="text-sm">
                  <p className="font-medium">{str(ce.name)}</p>
                  <p className="text-muted-foreground">
                    {[str(ce.issuer), ym(ce.issue_date)].filter(Boolean).join(" · ")}
                    {link(ce.credential_url) && (
                      <a href={link(ce.credential_url)!} target="_blank" rel="noopener noreferrer" className="ml-2 text-foreground underline underline-offset-4">Verify<span className="sr-only"> {str(ce.name)} (opens in a new tab)</span></a>
                    )}
                  </p>
                </li>
              ))}
            </ul>
          </Section>
        )}
        {(sec.languages?.length ?? 0) > 0 && (
          <Section title="Languages" icon={Languages}>
            <ul className="flex flex-wrap gap-2">
              {sec.languages!.map((l) => (
                <li key={l.id} className="rounded-full bg-muted px-3 py-1 text-sm">
                  {str(l.name)}{str(l.proficiency) && <span className="ml-1 text-xs text-muted-foreground">· {humanize(str(l.proficiency))}</span>}
                </li>
              ))}
            </ul>
          </Section>
        )}
      </>
  );
  const social = (
    <>
        {(sec.social_links ?? []).some((s) => link(s.url)) && (
          <Section title="Links" icon={Globe}>
            <ul className="flex flex-wrap gap-2">
              {sec.social_links!.filter((s) => link(s.url)).map((s) => (
                <li key={s.id}>
                  <a href={link(s.url)!} target="_blank" rel="noopener noreferrer me" onClick={() => track(slug, `social:${str(s.platform)}`)}
                     className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-border bg-card px-3 text-sm hover:border-gold">
                    {platformName(str(s.platform))} <ExternalLink className="size-3.5" aria-hidden /><span className="sr-only">(opens in a new tab)</span>
                  </a>
                </li>
              ))}
            </ul>
          </Section>
        )}
      </>
  );
  return (
    <Shell noindex={profile.noindex} wide={profile.type === "resume"} theme={c.theme ?? "classic"} embedded={embedded}>
      <div className="space-y-5">
        {/* hero */}
        <section className="overflow-hidden rounded-2xl border border-border bg-card text-card-foreground">
          <div className={`relative ${profile.cover_url ? "h-36 sm:h-48" : "h-24 sm:h-28"} ${signature ? "bg-[#0b0b0c]" : "bg-gradient-to-br from-[#111827] via-[#1f2937] to-[#111827]"}`}
               style={!profile.cover_url && !signature && c.company?.brand_primary ? { background: c.company.brand_primary } : undefined}>
            {profile.cover_url && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={profile.cover_url} alt="" className="absolute inset-0 size-full object-cover" />
            )}
            <div aria-hidden className={`absolute inset-x-0 bottom-0 ${signature ? "h-px bg-gold/70" : "h-1 bg-gold"}`} />
          </div>
          <div className={`px-5 pb-6 sm:px-8 ${signature ? "text-center" : ""}`}>
            {avatar && (
              <div className={`relative z-10 flex items-end gap-4 ${signature ? "-mt-14 justify-center sm:-mt-18" : "-mt-11"}`}>
                {photo ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={photo} alt={`Photo of ${c.display_name}`} onError={() => setPhotoFailed(true)}
                       data-testid="profile-photo"
                       className={signature ? "size-28 rounded-full border-2 border-gold bg-[#0b0b0c] object-cover ring-4 ring-card sm:size-36"
                         : "size-22 rounded-full border-4 border-white object-cover sm:size-24"} />
                ) : (
                  <span aria-hidden className="grid size-22 place-items-center rounded-full border-4 border-white bg-gold text-2xl font-semibold text-[#111827] sm:size-24">
                    {initials(c.display_name)}
                  </span>
                )}
                {profile.logo_url && !signature && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={profile.logo_url} alt={org ? `${org} logo` : "Logo"} className="ml-auto h-10 max-w-32 object-contain" />
                )}
              </div>
            )}
            <h1 className={`${avatar ? "mt-4" : "mt-6"} font-[family-name:var(--font-poppins)] font-semibold tracking-tight ${signature ? "text-3xl text-gold sm:text-4xl" : "text-2xl"}`}>
              {c.display_name}
            </h1>
            {c.title && <p className={signature ? "mt-1 text-base text-foreground" : "text-muted-foreground"}>{c.title}{!signature && org ? ` · ${org}` : ""}</p>}
            {(signature || !c.title) && org && <p className={signature ? "mt-0.5 text-sm tracking-wide text-muted-foreground" : "text-muted-foreground"}>{org}</p>}
            {profile.logo_url && signature && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={profile.logo_url} alt={org ? `${org} logo` : "Logo"} className="mx-auto mt-4 h-10 max-w-36 object-contain" />
            )}
            {c.location && (
              <p className={`mt-2 flex items-center gap-1 text-sm text-muted-foreground ${signature ? "justify-center" : ""}`}>
                <MapPin className="size-3.5" aria-hidden />{c.location}
              </p>
            )}
            {r?.availability === "open_to_work" && (
              <p className="mt-2 inline-flex rounded-full bg-green-50 px-2.5 py-0.5 text-xs font-medium text-green-800 ring-1 ring-green-200">Open to work</p>
            )}
            <nav aria-label="Contact actions" className="mt-6 grid grid-cols-2 gap-2 text-left sm:grid-cols-3">
              {c.phone && <ActionLink href={`tel:${c.phone.replace(/[^+0-9]/g, "")}`} label="Call Now" icon={Phone} onClick={() => track(slug, "phone")} />}
              {whatsapp && <ActionLink href={`https://wa.me/${digits(whatsapp)}`} label="WhatsApp" icon={MessageCircle} onClick={() => track(slug, "whatsapp")} external />}
              {c.email && <ActionLink href={`mailto:${c.email}`} label="Send Email" icon={Mail} onClick={() => track(slug, "email")} />}
              {website && <ActionLink href={website} label={v?.website ? "Visit Website" : "Portfolio"} icon={Globe} onClick={() => track(slug, "website")} external />}
              {directions && <ActionLink href={directions} label="Get Directions" icon={MapPin} onClick={() => track(slug, "maps")} external />}
            </nav>
            <div className={`mt-3 flex flex-wrap gap-2 ${signature ? "justify-center" : ""}`}>
              <ButtonA href={`${API}/public/profiles/${encodeURIComponent(slug)}/vcard${shareQs}`} download
                       className={signature ? "bg-gold text-[#0b0b0c] hover:bg-gold/90" : undefined}
                       onClick={() => track(slug, "vcard")}>
                <UserPlus aria-hidden /> Save Contact
              </ButtonA>
              <Button variant="outline" onClick={doShare}>
                <Share2 aria-hidden /> {copied ? "Link copied" : profile.type === "resume" ? "Share Resume" : "Share Profile"}
              </Button>
              {profile.type === "resume" && (
                <ButtonA variant="outline" href={`${API}/public/profiles/${encodeURIComponent(slug)}/resume${shareQs}`} download>
                  <Download aria-hidden /> Resume PDF
                </ButtonA>
              )}
              {profile.type === "resume" && profile.has_resume_file && (
                <ButtonA variant="outline" href={`${API}/public/profiles/${encodeURIComponent(slug)}/resume?kind=uploaded${share ? `&share=${encodeURIComponent(share)}` : ""}`} download>
                  <FileText aria-hidden /> Uploaded resume
                </ButtonA>
              )}
            </div>
            <span className="sr-only" aria-live="polite">{copied ? "Profile link copied to clipboard" : ""}</span>
          </div>
        </section>

        {(c.about || r?.summary || r?.objective || v?.business_description) && (
          <section className="space-y-3 rounded-2xl border border-border bg-card p-5 text-card-foreground sm:p-6" aria-label="About">
            {c.about && <div><h2 className="text-sm font-semibold">{profile.type === "resume" ? "About" : "Introduction"}</h2><p className="mt-1 whitespace-pre-line text-sm leading-relaxed">{c.about}</p></div>}
            {r?.summary && <div><h2 className="text-sm font-semibold">Summary</h2><p className="mt-1 whitespace-pre-line text-sm leading-relaxed">{r.summary}</p></div>}
            {r?.objective && <div><h2 className="text-sm font-semibold">Objective</h2><p className="mt-1 whitespace-pre-line text-sm leading-relaxed">{r.objective}</p></div>}
            {v?.business_description && <div><h2 className="text-sm font-semibold">About {v.business_name ?? "the business"}</h2><p className="mt-1 whitespace-pre-line text-sm leading-relaxed">{v.business_description}</p></div>}
            {r?.experience_years != null && <p className="text-sm text-muted-foreground">{r.experience_years}+ years of experience</p>}
          </section>
        )}
        {str(c.additional_info) && (
          <section className="rounded-2xl border border-border bg-card p-5 text-card-foreground sm:p-6" aria-label="Additional information">
            <h2 className="text-sm font-semibold">Additional information</h2>
            <p className="mt-1 whitespace-pre-line text-sm leading-relaxed">{str(c.additional_info)}</p>
          </section>
        )}

        {/* visiting card sections */}
        {(["service", "product"] as const).map((kind) => {
          const rows = (sec.services ?? []).filter((x) => (str(x.kind) ?? "service") === kind);
          if (!rows.length) return null;
          return (
            <Section key={kind} title={kind === "service" ? "Services" : "Products"} icon={Wrench}>
              <ul className="grid gap-3 sm:grid-cols-2">
                {rows.map((x) => (
                  <li key={x.id} className="rounded-xl border-l-2 border-gold bg-muted p-3">
                    <p className="text-sm font-medium">{str(x.name)}</p>
                    {str(x.description) && <p className="mt-1 text-sm text-muted-foreground">{str(x.description)}</p>}
                  </li>
                ))}
              </ul>
            </Section>
          );
        })}
        {(v?.hours?.length ?? 0) > 0 && (
          <Section title="Business hours" icon={Clock}>
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
              {v!.hours!.map((h, i) => (
                <div key={i} className="contents"><dt className="font-medium">{h.day}</dt><dd className="text-muted-foreground">{h.time}</dd></div>
              ))}
            </dl>
          </Section>
        )}
        {v?.address && (
          <Section title="Address" icon={MapPin}>
            <p className="whitespace-pre-line text-sm">{v.address}</p>
          </Section>
        )}
        {(profile.gallery?.length ?? 0) > 0 && (
          <Section title="Gallery" icon={Globe}>
            <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              {profile.gallery!.filter((g) => g.url).map((g, i) => (
                <li key={i}>
                  <figure>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={g.url!} alt={g.caption ?? `Gallery image ${i + 1}`} className="aspect-square w-full rounded-xl object-cover" loading="lazy" />
                    {g.caption && <figcaption className="mt-1 text-xs text-muted-foreground">{g.caption}</figcaption>}
                  </figure>
                </li>
              ))}
            </ul>
          </Section>
        )}

        {/* resume sections: main column + sidebar on large screens */}
        {profile.type === "resume" ? (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_19rem]">
            <div className="space-y-5">{resumeMain}</div>
            <aside className="space-y-5" aria-label="Skills and details">{resumeSide}{social}</aside>
          </div>
        ) : social}
        {profile.brochure && <BrochureSection brochure={profile.brochure} slug={slug} signature={signature} />}
      </div>
    </Shell>
  );
}
