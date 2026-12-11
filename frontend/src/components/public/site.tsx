"use client";

import { Menu } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState } from "react";

import { useAuth, homeFor } from "@/components/app/auth-provider";
import { Logo } from "@/components/app/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { COMMERCE_ENABLED, PUBLIC_SIGNUP_ENABLED } from "@/lib/features";
import { cn } from "@/lib/utils";
import { ButtonLink } from "@/components/public/button-link";

// Marketing pages belong to the switched-off commercial scope (src/lib/features.ts).
const NAV_LINKS = !COMMERCE_ENABLED ? [] : [
  { href: "/visiting-cards", label: "Visiting cards" },
  { href: "/resumes", label: "Resumes" },
  { href: "/templates", label: "Templates" },
  { href: "/pricing", label: "Pricing" },
  { href: "/about", label: "About" },
  { href: "/contact", label: "Contact" },
];

function NavItems({ onNavigate, className, linkClass }: { onNavigate?: () => void; className?: string; linkClass?: string }) {
  const pathname = usePathname();
  return (
    <ul className={className}>
      {NAV_LINKS.map((l) => {
        const active = pathname === l.href;
        return (
          <li key={l.href}>
            <Link href={l.href} onClick={onNavigate} aria-current={active ? "page" : undefined}
                  className={cn(linkClass, active && "font-semibold text-foreground")}>
              {l.label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function SiteHeader() {
  const { me } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 border-b bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4">
        <Logo />
        <nav aria-label="Main" className="ml-6 hidden lg:block">
          <Suspense fallback={null}>
            <NavItems className="flex gap-6 text-sm text-muted-foreground" linkClass="hover:text-foreground" />
          </Suspense>
        </nav>
        <div className="flex-1" />
        {me ? (
          <ButtonLink className="hidden sm:inline-flex" href={homeFor(me)}>Go to dashboard</ButtonLink>
        ) : (
          <>
            <ButtonLink variant="ghost" className="hidden font-medium text-[#6b521c] hover:text-[#3d2e0d] sm:inline-flex" href="/login">{PUBLIC_SIGNUP_ENABLED ? "Sign in" : "Administrator sign in"}</ButtonLink>
            {PUBLIC_SIGNUP_ENABLED && <ButtonLink className="hidden sm:inline-flex" href="/register">Get started</ButtonLink>}
          </>
        )}
        <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)}>
          <Menu className="size-5" />
        </Button>
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetContent side="right" className="w-72">
            <SheetTitle className="px-4 pt-4">Menu</SheetTitle>
            <nav aria-label="Mobile" className="flex flex-col gap-6 p-4">
              <Suspense fallback={null}>
                <NavItems onNavigate={() => setOpen(false)} className="space-y-1"
                          linkClass="block rounded-lg px-3 py-2.5 text-base hover:bg-muted" />
              </Suspense>
              <div className="flex flex-col gap-2 border-t pt-4">
                {me ? (
                  <ButtonLink className="h-11" href={homeFor(me)} onClick={() => setOpen(false)}>Go to dashboard</ButtonLink>
                ) : (
                  <>
                    {PUBLIC_SIGNUP_ENABLED && <ButtonLink className="h-11" href="/register" onClick={() => setOpen(false)}>Get started free</ButtonLink>}
                    <ButtonLink variant="outline" className="h-11" href="/login" onClick={() => setOpen(false)}>{PUBLIC_SIGNUP_ENABLED ? "Sign in" : "Administrator sign in"}</ButtonLink>
                  </>
                )}
              </div>
            </nav>
          </SheetContent>
        </Sheet>
      </div>
    </header>
  );
}

export function SiteFooter() {
  if (!COMMERCE_ENABLED) {
    return (
      <footer className="border-t border-[#2a2414] bg-[#0b0b0c] text-sm text-[#bba985]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-8">
          <Logo light />
          <p className="flex-1 text-[#8f8162]">Digital visiting cards with permanent QR codes, managed by Sofzenix.</p>
          <nav aria-label="Legal" className="flex gap-4">
            <Link href="/privacy" className="hover:text-[#e6d3a3]">Privacy</Link>
            <Link href="/terms" className="hover:text-[#e6d3a3]">Terms</Link>
          </nav>
        </div>
      </footer>
    );
  }
  return (
    <footer className="border-t bg-[#111827] text-sm text-slate-300">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-12 sm:grid-cols-2 lg:grid-cols-4">
        <div className="space-y-3">
          <Logo light />
          <p className="max-w-xs text-slate-400">Digital visiting cards, resume cards and print-ready PVC cards with secure QR codes.</p>
        </div>
        <nav aria-label="Products">
          <p className="font-semibold text-white">Products</p>
          <ul className="mt-3 space-y-2">
            <li><Link href="/visiting-cards" className="hover:text-white">Digital visiting cards</Link></li>
            <li><Link href="/resumes" className="hover:text-white">Digital resumes</Link></li>
            <li><Link href="/templates" className="hover:text-white">PVC card templates</Link></li>
            <li><Link href="/pricing" className="hover:text-white">Pricing</Link></li>
          </ul>
        </nav>
        <nav aria-label="Company">
          <p className="font-semibold text-white">Company</p>
          <ul className="mt-3 space-y-2">
            <li><Link href="/about" className="hover:text-white">About Sofzenix</Link></li>
            <li><Link href="/contact" className="hover:text-white">Contact</Link></li>
            <li><Link href="/register/company" className="hover:text-white">Register a company</Link></li>
          </ul>
        </nav>
        <nav aria-label="Legal">
          <p className="font-semibold text-white">Legal</p>
          <ul className="mt-3 space-y-2">
            <li><Link href="/privacy" className="hover:text-white">Privacy</Link></li>
            <li><Link href="/terms" className="hover:text-white">Terms</Link></li>
          </ul>
        </nav>
      </div>
      <div className="border-t border-white/10">
        <p className="mx-auto max-w-6xl px-4 py-4 text-xs text-slate-400">© Sofzenix. Made in India.</p>
      </div>
    </footer>
  );
}

/** Standard public page frame: header, main landmark, footer. */
export function SitePage({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <SiteHeader />
      <main id="main" className="flex-1">{children}</main>
      <SiteFooter />
    </div>
  );
}

/** Dark hero band used at the top of marketing pages. */
export function PageHero({ eyebrow, title, children, actions }: {
  eyebrow?: string; title: string; children?: React.ReactNode; actions?: React.ReactNode;
}) {
  return (
    <section className="bg-[#111827] text-white">
      <div className="mx-auto max-w-6xl px-4 py-14 sm:py-20">
        {eyebrow && <p className="text-sm font-semibold uppercase tracking-wider text-gold">{eyebrow}</p>}
        <h1 className="mt-3 max-w-3xl text-4xl font-semibold leading-tight sm:text-5xl">{title}</h1>
        {children && <div className="mt-5 max-w-2xl text-lg text-slate-300">{children}</div>}
        {actions && <div className="mt-8 flex flex-wrap gap-3">{actions}</div>}
      </div>
    </section>
  );
}

export function AuthCard({ title, description, children, footer }: {
  title: string; description?: React.ReactNode; children: React.ReactNode; footer?: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <div className="px-4 py-4"><Logo /></div>
      <main id="main" className="flex flex-1 items-start justify-center px-4 pb-12 pt-4 sm:pt-10">
        <div className="w-full max-w-md rounded-2xl border bg-white p-6 shadow-sm sm:p-8">
          <h1 className="text-2xl font-semibold">{title}</h1>
          {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
          <div className="mt-6">{children}</div>
          {footer && <div className="mt-6 border-t pt-4 text-sm text-muted-foreground">{footer}</div>}
        </div>
      </main>
    </div>
  );
}

export function Field({ id, label, error, hint, className, ...props }: React.ComponentProps<"input"> & {
  id: string; label: string; error?: string; hint?: string;
}) {
  const describedBy = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id}>
        {label}
        {props.required && <span aria-hidden className="text-destructive">*</span>}
      </Label>
      <Input id={id} name={id} aria-invalid={!!error || undefined} aria-describedby={describedBy} className="h-10" {...props} />
      {hint && !error && <p id={`${id}-hint`} className="text-xs text-muted-foreground">{hint}</p>}
      {error && <p id={`${id}-error`} className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{message}</p>
  );
}

export function FormSuccess({ children }: { children: React.ReactNode }) {
  return (
    <p role="status" className="rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">{children}</p>
  );
}

/** Administrator accounts need 12 characters on every path (backend security.ADMIN_MIN_PASSWORD_LENGTH). */
export const ADMIN_MIN_PASSWORD = 12;

/** Client-side mirror of backend validate_password_strength (backend remains authoritative). */
export function passwordProblem(pw: string, min = 8): string | undefined {
  if (pw.length < min) return `Use at least ${min} characters`;
  if (pw.length > 128) return "Use at most 128 characters";
  if (!/[A-Za-z]/.test(pw) || !/[0-9]/.test(pw)) return "Include both letters and numbers";
  return undefined;
}

/** Only allow same-site relative redirects from ?next=. */
export function safeNext(next: string | null): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
}

/** Registration type chooser shown at the top of both sign-up forms. */
export function AccountTypeSwitch({ current }: { current: "individual" | "company" }) {
  const items = [
    { key: "individual", href: "/register", title: "Individual", body: "Visiting card or resume" },
    { key: "company", href: "/register/company", title: "Company", body: "Teams and bulk cards" },
  ] as const;
  return (
    <nav aria-label="Account type" className="mb-6 grid grid-cols-2 gap-2">
      {items.map((it) => {
        const active = it.key === current;
        return (
          <Link key={it.key} href={it.href} aria-current={active ? "page" : undefined}
                className={cn("rounded-xl border p-3 text-left transition-colors",
                  active ? "border-gold bg-gold/10 ring-1 ring-gold" : "bg-white hover:border-slate-300")}>
            <span className="block text-sm font-semibold">{it.title}</span>
            <span className="block text-xs text-muted-foreground">{it.body}</span>
          </Link>
        );
      })}
    </nav>
  );
}
