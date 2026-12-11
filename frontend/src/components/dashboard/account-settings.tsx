"use client";

import { ShieldAlert, ShieldCheck } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { roleLabel } from "@/components/app/app-shell";
import { useAuth } from "@/components/app/auth-provider";
import { Loading, PageHeader } from "@/components/app/common";
import { Field } from "@/components/dashboard/fields";
import { ADMIN_MIN_PASSWORD } from "@/components/public/site";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, download, errorMessage } from "@/lib/api";
import { COMMERCE_ENABLED } from "@/lib/features";
import { date } from "@/lib/format";
import type { Me } from "@/lib/types";

function ContactForm({ me, onSaved }: { me: Me; onSaved: (m: Me) => void }) {
  const [name, setName] = useState(me.name);
  const [phone, setPhone] = useState(me.phone ?? "");
  const [busy, setBusy] = useState(false);
  return (
    <form className="grid max-w-xl gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      try {
        onSaved(await api.patch<Me>("/auth/me", { name, phone: phone.trim() || null }));
        toast.success("Account updated");
      } catch (err) {
        toast.error(errorMessage(err));
      } finally {
        setBusy(false);
      }
    }}>
      <Field label="Name" value={name} onChange={setName} required />
      <Field label="Phone" type="tel" value={phone} onChange={setPhone} />
      <Button type="submit" disabled={busy || name.trim().length < 2}>{busy ? "Saving…" : "Save"}</Button>
    </form>
  );
}

function PrivacyCard({ onDeleted }: { onDeleted: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Your data</CardTitle>
        <CardDescription>Download a copy of everything we hold about you, or permanently delete your account.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <Button variant="outline" onClick={() => download("/auth/me/export", "sofzenix-my-data.json").catch((e) => toast.error(errorMessage(e)))}>
          Download my data (JSON)
        </Button>
        {!open ? (
          <div>
            <Button variant="destructive" onClick={() => setOpen(true)}>Delete my account…</Button>
          </div>
        ) : (
          <form className="max-w-md space-y-3 rounded-lg border border-red-200 bg-red-50 p-4" onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            try {
              await api.post("/auth/me/delete", { password, confirm: confirmText });
              toast.success("Your account has been deleted");
              await onDeleted();
            } catch (err) {
              toast.error(errorMessage(err));
            } finally {
              setBusy(false);
            }
          }}>
            <p className="text-sm text-red-900">
              Your personal profiles, QR codes, card designs and uploads are deleted and your public pages stop working at once.
              Orders and invoices are kept for tax records. Company-issued profiles stay with your company. This cannot be undone.
            </p>
            <Field label="Current password" type="password" value={password} onChange={setPassword} required />
            <Field label='Type DELETE to confirm' value={confirmText} onChange={setConfirmText} required />
            <div className="flex gap-2">
              <Button type="submit" variant="destructive" disabled={busy || confirmText !== "DELETE" || !password}>{busy ? "Deleting…" : "Permanently delete"}</Button>
              <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  );
}

function PasswordCard({ onChanged, min }: { onChanged: (m: Me) => void; min: number }) {
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Change password</CardTitle>
        <CardDescription>Changing your password signs you out of every other device.</CardDescription>
      </CardHeader>
      <CardContent>
        <form className="max-w-sm space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          if (next !== confirm) return toast.error("The new passwords do not match");
          if (next.length < min) return toast.error(`Use at least ${min} characters`);
          setBusy(true);
          try {
            onChanged(await api.post<Me>("/auth/change-password", { current_password: cur, new_password: next }));
            setCur(""); setNext(""); setConfirm("");
            toast.success("Password changed");
          } catch (err) {
            toast.error(errorMessage(err));
          } finally {
            setBusy(false);
          }
        }}>
          <Field label="Current password" type="password" required value={cur} onChange={setCur} />
          <Field label="New password" type="password" required value={next} onChange={setNext}
                 hint={`At least ${min} characters, with letters and numbers.`} />
          <Field label="Confirm new password" type="password" required value={confirm} onChange={setConfirm} />
          <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Change password"}</Button>
        </form>
      </CardContent>
    </Card>
  );
}

function MfaCard({ me, required, onEnabled }: { me: Me; required: boolean; onEnabled: (m: Me) => void }) {
  const [setup, setSetup] = useState<{ secret: string; qr_svg: string } | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Card id="mfa" className={required && !me.mfa_enabled ? "border-amber-400" : ""}>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {me.mfa_enabled ? <ShieldCheck className="size-5 text-success" aria-hidden /> : <ShieldAlert className="size-5 text-amber-600" aria-hidden />}
          Two-factor authentication
        </CardTitle>
        <CardDescription>
          {me.mfa_enabled ? "Enabled. You will be asked for a code from your authenticator app when you sign in." :
            required ? "Your role requires two-factor authentication. Set it up to continue." :
              "Protect your account with a code from an authenticator app."}
        </CardDescription>
      </CardHeader>
      {!me.mfa_enabled && (
        <CardContent className="space-y-4">
          {!setup ? (
            <Button disabled={busy} onClick={async () => {
              setBusy(true);
              try {
                setSetup(await api.post<{ secret: string; qr_svg: string }>("/auth/mfa/setup"));
              } catch (e) {
                toast.error(errorMessage(e));
              } finally {
                setBusy(false);
              }
            }}>Set up two-factor authentication</Button>
          ) : (
            <div className="flex flex-col gap-4 sm:flex-row">
              {/* eslint-disable-next-line @next/next/no-img-element -- signed/backend URL, not optimisable */}
              <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(setup.qr_svg)}`} alt="Authenticator setup QR code"
                   className="size-44 rounded border bg-white p-1" />
              <form className="space-y-3" onSubmit={async (e) => {
                e.preventDefault();
                setBusy(true);
                try {
                  onEnabled(await api.post<Me>("/auth/mfa/enable", { code: code.trim() }));
                  toast.success("Two-factor authentication enabled");
                } catch (err) {
                  toast.error(errorMessage(err));
                } finally {
                  setBusy(false);
                }
              }}>
                <p className="text-sm">Scan the code with Google Authenticator, Microsoft Authenticator or 1Password, or enter this key:</p>
                <code className="block break-all rounded bg-muted p-2 text-xs">{setup.secret}</code>
                <Field label="6-digit code" value={code} onChange={setCode} required placeholder="123456" />
                <Button type="submit" disabled={busy || code.trim().length < 6}>Verify and enable</Button>
              </form>
            </div>
          )}
        </CardContent>
      )}
    </Card>
  );
}

export function AccountSettings() {
  const { me, setMe, logout } = useAuth();
  const params = useSearchParams();
  const router = useRouter();
  if (!me) return <Loading />;
  const required = params.get("mfa") === "required" || me.mfa_required;
  return (
    <div className="space-y-6">
      <PageHeader title={COMMERCE_ENABLED ? "Account & security" : "Settings"}
                  description={COMMERCE_ENABLED ? undefined : "Your administrator account: name, password and sessions."} />
      <Card>
        <CardHeader><CardTitle>Account</CardTitle></CardHeader>
        <CardContent className="space-y-5">
          <ContactForm me={me} onSaved={setMe} />
          <dl className="grid gap-3 text-sm sm:grid-cols-2">

            <div><dt className="text-muted-foreground">Email</dt>
              <dd className="flex flex-wrap items-center gap-2">{me.email}
                {me.email_verified ? <span className="text-xs text-success">verified</span> : (
                  <Button size="xs" variant="outline" onClick={() => api.post("/auth/resend-verification")
                    .then(() => toast.success("Verification email sent")).catch((e) => toast.error(errorMessage(e)))}>Resend verification</Button>
                )}</dd></div>
            <div><dt className="text-muted-foreground">Roles</dt><dd>{me.roles.map(roleLabel).join(", ")}</dd></div>
            {me.membership && <div><dt className="text-muted-foreground">Company</dt><dd>{me.membership.company.name}</dd></div>}
            <div><dt className="text-muted-foreground">Member since</dt><dd>{date(me.created_at)}</dd></div>
          </dl>
        </CardContent>
      </Card>
      {me.must_change_password && (
        <p role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Please set a new password before continuing.</p>
      )}
      {COMMERCE_ENABLED && <MfaCard me={me} required={required} onEnabled={(m) => { setMe(m); if (params.get("mfa")) router.replace(window.location.pathname); }} />}
      <PasswordCard onChanged={setMe} min={me.roles.some((r) => r === "admin" || r === "operator") ? ADMIN_MIN_PASSWORD : 8} />
      {/* The single administrator cannot delete their own account here (it would lock everyone out). */}
      {COMMERCE_ENABLED && <PrivacyCard onDeleted={logout} />}
      <Card>
        <CardHeader>
          <CardTitle>Sessions</CardTitle>
          <CardDescription>Sign out everywhere if you used a shared device or think your account is at risk.</CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="destructive" onClick={async () => {
            if (!confirm("Sign out of all devices, including this one?")) return;
            try {
              await api.post("/auth/logout-all");
            } catch (e) {
              toast.error(errorMessage(e));
              return;
            }
            await logout();
          }}>Sign out of all devices</Button>
        </CardContent>
      </Card>
    </div>
  );
}
