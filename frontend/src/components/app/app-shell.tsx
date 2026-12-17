"use client";

import {
  BarChart3, Bell, Building2, ClipboardCheck, CreditCard, FilePlus2, FileText, FileUser, Home, IdCard, Inbox, LayoutDashboard, LogOut,
  Menu, Package, Palette, Printer, QrCode, RotateCcw, Settings, Shield, ShieldCheck, Truck, Upload, UserCog, UserPlus, Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { Loading, Logo } from "@/components/app/common";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { api } from "@/lib/api";
import { COMMERCE_ENABLED } from "@/lib/features";
import type { Me, Role } from "@/lib/types";
import { cn } from "@/lib/utils";

export type Area = "dashboard" | "company" | "admin" | "printing";
type NavItem = { href: string; label: string; icon: LucideIcon };

const AREA_ICON: Record<Area, LucideIcon> = { dashboard: Home, company: Building2, admin: Shield, printing: Printer };

export const NAV: Record<Area, { title: string; items: NavItem[] }> = {
  dashboard: {
    title: "My identity",
    items: [
      { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
      ...(COMMERCE_ENABLED ? [
        { href: "/dashboard/profiles", label: "Profiles", icon: IdCard },
        { href: "/dashboard/designs", label: "Card designs", icon: Palette },
        { href: "/dashboard/orders", label: "Orders", icon: Package },
        { href: "/dashboard/access", label: "Access requests", icon: Shield },
      ] : []),
      { href: "/dashboard/notifications", label: "Notifications", icon: Bell },
      { href: "/dashboard/account", label: "Account & security", icon: Settings },
    ],
  },
  company: {
    title: "Company",
    items: [
      { href: "/company", label: "Overview", icon: Building2 },
      { href: "/company/employees", label: "Employees", icon: Users },
      { href: "/company/invitations", label: "Invitations", icon: FileText },
      { href: "/company/import", label: "Bulk import", icon: Upload },
      { href: "/company/profiles", label: "Company profiles", icon: IdCard },
      { href: "/company/orders", label: "Orders", icon: Package },
      { href: "/company/settings", label: "Branding & settings", icon: Settings },
    ],
  },
  admin: {
    title: COMMERCE_ENABLED ? "Sofzenix admin" : "Sofzenix",
    items: [
      // Final client scope: one administrator, seven menu entries (Logout is rendered by the sidebar).
      ...(COMMERCE_ENABLED ? [
        { href: "/admin", label: "Dashboard", icon: LayoutDashboard },
        { href: "/admin/cards/new", label: "Add visiting card", icon: UserPlus },
        { href: "/admin/cards", label: "Visiting cards", icon: IdCard },
        { href: "/admin/resumes/new", label: "Add employee resume", icon: FilePlus2 },
        { href: "/admin/resumes", label: "Employee resumes", icon: FileUser },
        { href: "/admin/qr", label: "QR codes", icon: QrCode },
        { href: "/admin/company", label: "Company settings", icon: Building2 },
        { href: "/admin/users", label: "Staff accounts", icon: Users },
        { href: "/admin/audit", label: "Audit log", icon: ShieldCheck },
        { href: "/admin/account", label: "Account settings", icon: UserCog },
      ] : [
        { href: "/admin", label: "Dashboard", icon: LayoutDashboard },
        { href: "/admin/clients/new", label: "Add Client", icon: UserPlus },
        { href: "/admin/submissions", label: "Customer Submissions", icon: Inbox },
        { href: "/admin/clients", label: "Manage Clients", icon: Users },
        { href: "/admin/qr", label: "QR Codes", icon: QrCode },
        { href: "/admin/settings", label: "Settings", icon: Settings },
      ]),
      // Commercial scope (off by default, see src/lib/features.ts)
      ...(COMMERCE_ENABLED ? [
        { href: "/admin/reviews", label: "Reviews", icon: ClipboardCheck },
        { href: "/admin/companies", label: "Companies", icon: Building2 },
        { href: "/admin/orders", label: "Orders", icon: Package },
        { href: "/admin/payments", label: "Payments", icon: CreditCard },
        { href: "/admin/refunds", label: "Refunds", icon: RotateCcw },
        { href: "/admin/shipments", label: "Shipments", icon: Truck },
        { href: "/admin/templates", label: "Templates", icon: Palette },
        { href: "/admin/products", label: "Products & settings", icon: Settings },
        { href: "/admin/reports", label: "Reports", icon: BarChart3 },
      ] : []),
    ],
  },
  printing: {
    title: "Print operations",
    items: [
      { href: "/printing", label: "My jobs", icon: Printer },
      { href: "/printing/done", label: "Completed", icon: QrCode },
    ],
  },
};

const AREA_ACCESS: Record<Area, (me: Me) => boolean> = {
  dashboard: () => true,
  company: (me) => !!me.membership && me.membership.role === "admin",
  admin: (me) => me.roles.includes("admin"),
  printing: (me) => me.roles.includes("operator") || me.roles.includes("admin"),
};

function areasFor(me: Me): Area[] {
  return (Object.keys(AREA_ACCESS) as Area[]).filter((a) => AREA_ACCESS[a](me));
}

function NavLinks({ area, onNavigate }: { area: Area; onNavigate?: () => void }) {
  const pathname = usePathname();
  const items = NAV[area].items;
  const match = (href: string) => (href === `/${area}` ? pathname === href : pathname === href || pathname.startsWith(`${href}/`));
  const current = items.filter((it) => match(it.href)).sort((a, b) => b.href.length - a.href.length)[0]?.href;
  return (
    <ul className="space-y-0.5">
      {items.map((it) => {
        const active = it.href === current;
        return (
          <li key={it.href}>
            <Link
              href={it.href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                active ? "bg-sidebar-accent text-white font-medium" : "text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-white",
              )}
            >
              <it.icon className={cn("size-4", active && "text-gold")} aria-hidden />
              {it.label}
              {it.href === "/admin/submissions" && <NewSubmissions />}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** Number of unread customer submissions, refreshed on navigation within the console and after a review. */
function NewSubmissions() {
  const pathname = usePathname();
  const [n, setN] = useState(0);
  useEffect(() => {
    let alive = true;
    const load = () => api.get<{ new: number }>("/admin/submissions/new-count").then((r) => alive && setN(r.new)).catch(() => {});
    void load();
    window.addEventListener("submissions-changed", load);
    return () => {
      alive = false;
      window.removeEventListener("submissions-changed", load);
    };
  }, [pathname]);
  if (!n) return null;
  return (
    <span className="ml-auto min-w-5 rounded-full bg-gold px-1.5 text-center text-[11px] font-semibold leading-5 text-[#111827]">
      {n > 99 ? "99+" : n}<span className="sr-only"> new</span>
    </span>
  );
}

function Sidebar({ area, me, onNavigate }: { area: Area; me: Me; onNavigate?: () => void }) {
  const others = COMMERCE_ENABLED ? areasFor(me).filter((a) => a !== area) : [];
  const { logout } = useAuth();
  const router = useRouter();
  return (
    <nav aria-label={`${NAV[area].title} navigation`} className="flex h-full flex-col gap-6 bg-sidebar p-4 text-sidebar-foreground">
      <Logo light />
      <div>
        <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-gold">{NAV[area].title}</p>
        <Suspense fallback={null}>
          <NavLinks area={area} onNavigate={onNavigate} />
        </Suspense>
        {!COMMERCE_ENABLED && (
          <button type="button" onClick={async () => { onNavigate?.(); await logout(); router.replace("/login"); }}
                  className="mt-0.5 flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent/60 hover:text-white">
            <LogOut className="size-4" aria-hidden /> Logout
          </button>
        )}
      </div>
      {others.length > 0 && (
        <div>
          <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-sidebar-foreground/60">Switch to</p>
          <ul className="space-y-0.5">
            {others.map((a) => (
              <li key={a}>
                <Link href={`/${a}`} onClick={onNavigate} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-white">
                  {(() => { const I = AREA_ICON[a]; return <I className="size-4" aria-hidden />; })()} {NAV[a].title}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </nav>
  );
}

function NotificationBell() {
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    let alive = true;
    const load = () =>
      api.get<{ unread: number }>("/notifications").then((r) => alive && setUnread(r.unread)).catch(() => {});
    void load();
    const t = setInterval(load, 60_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  return (
    <Link href="/dashboard/notifications" className="relative inline-flex size-9 items-center justify-center rounded-lg hover:bg-muted" aria-label={`Notifications, ${unread} unread`}>
      <Bell className="size-5" aria-hidden />
      {unread > 0 && (
        <span className="absolute -right-0.5 -top-0.5 min-w-5 rounded-full bg-gold px-1 text-center text-[11px] font-semibold leading-5 text-[#111827]">
          {unread > 99 ? "99+" : unread}
        </span>
      )}
    </Link>
  );
}

/** Authenticated area layout with sidebar, role guard and banners (verify email / MFA). */
export function AppShell({ area, children }: { area: Area; children: React.ReactNode }) {
  const { me, loading, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (loading) return;
    // Admins set up two-factor authentication on their account page inside the console.
    const mfaSetupPage = area === "admin" && ["/admin/account", "/admin/settings"].includes(window.location.pathname);
    if (!me) router.replace(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    else if (!AREA_ACCESS[area](me)) router.replace(COMMERCE_ENABLED ? "/dashboard" : "/login");
    else if (COMMERCE_ENABLED && (area === "admin" || area === "printing") && me.mfa_required && !me.mfa_verified && !mfaSetupPage)
      router.replace(area === "admin" ? `${COMMERCE_ENABLED ? "/admin/account" : "/admin/settings"}?mfa=required` : "/dashboard/account?mfa=required");
  }, [me, loading, area, router]);

  if (loading || !me || !AREA_ACCESS[area](me)) return <Loading label="Checking your session…" />;

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 lg:block print:hidden">
        <Sidebar area={area} me={me} />
      </aside>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="w-72 p-0 bg-sidebar border-sidebar-border">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <Sidebar area={area} me={me} onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b bg-white/90 px-4 backdrop-blur print:hidden">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation">
            <Menu className="size-5" />
          </Button>
          <Link href={`/${area}`} className="flex items-center gap-2 lg:hidden">
            <span className="font-heading text-base font-semibold tracking-tight">Sofzenix</span>
            <span className="text-xs text-muted-foreground">{NAV[area].title}</span>
          </Link>
          <div className="flex-1" />
          {COMMERCE_ENABLED && <NotificationBell />}
          <div className="hidden text-right sm:block">
            <p className="text-sm font-medium leading-tight">{me.name}</p>
            <p className="text-xs text-muted-foreground leading-tight">{me.email}</p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Sign out"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
          >
            <LogOut className="size-5" />
          </Button>
        </header>
        {!me.email_verified && (
          <div className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900 print:hidden">
            Please verify your email address — check your inbox.{" "}
            <button
              className="font-medium underline underline-offset-4"
              onClick={() => api.post("/auth/resend-verification").catch(() => {})}
            >
              Resend link
            </button>
          </div>
        )}
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 print:m-0 print:max-w-none print:p-0">
          {children}
        </main>
      </div>
    </div>
  );
}

export function roleLabel(r: Role): string {
  return { individual: "Individual", employee: "Employee", company_admin: "Company admin", admin: "Sofzenix admin", operator: "Print operator" }[r];
}
