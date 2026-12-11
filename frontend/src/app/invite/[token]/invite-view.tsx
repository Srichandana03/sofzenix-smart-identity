"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { Loading, useApi } from "@/components/app/common";
import { AuthCard, FormError } from "@/components/public/site";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { date } from "@/lib/format";
import { ButtonLink } from "@/components/public/button-link";

interface InviteInfo {
  company: string;
  email_hint: string;
  name: string | null;
  expires_at: string;
}

export function InviteView({ token }: { token: string }) {
  const { me, loading: authLoading, reload } = useAuth();
  const router = useRouter();
  const { data, error, loading } = useApi(() => api.get<InviteInfo>(`/company/invitations/lookup/${encodeURIComponent(token)}`), [token]);
  const [busy, setBusy] = useState(false);
  const [acceptError, setAcceptError] = useState<string | null>(null);
  const back = encodeURIComponent(`/invite/${token}`);

  async function accept() {
    setBusy(true);
    setAcceptError(null);
    try {
      await api.post("/company/invitations/accept", { token });
      await reload();
      router.replace("/dashboard");
    } catch (e) {
      setAcceptError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  if (loading || authLoading) return <Loading label="Checking invitation…" />;

  if (error || !data) {
    return (
      <AuthCard title="Invitation unavailable">
        <FormError message={errorMessage(error ?? new Error("This invitation is invalid, used or expired"))} />
        <p className="mt-4 text-sm text-muted-foreground">
          Invitations work once and expire after 14 days. Ask your company administrator to send a new one.
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title={`Join ${data.company}`}
      description={
        <>
          {data.name ? `${data.name}, you` : "You"} have been invited to join <strong>{data.company}</strong> on Sofzenix.
          The invitation was sent to <strong>{data.email_hint}</strong> and expires on {date(data.expires_at)}.
        </>
      }
    >
      {me ? (
        <div className="space-y-4">
          <p className="text-sm">
            Signed in as <strong>{me.email}</strong>. You must accept with the same email address the invitation was sent to.
          </p>
          <p className="text-sm text-muted-foreground">
            Your company can manage company-issued profiles it creates for you. Your personal profiles stay yours, even if
            you leave the company.
          </p>
          <FormError message={acceptError} />
          <Button className="h-10 w-full" onClick={accept} disabled={busy}>{busy ? "Joining…" : "Accept invitation"}</Button>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">Sign in or create an account with the invited email address to accept.</p>
          <ButtonLink className="h-10 w-full" href={`/register?next=${back}`}>Create account</ButtonLink>
          <ButtonLink variant="outline" className="h-10 w-full" href={`/login?next=${back}`}>I already have an account</ButtonLink>
        </div>
      )}
    </AuthCard>
  );
}
