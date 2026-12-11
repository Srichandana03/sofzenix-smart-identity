"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { homeFor, useAuth } from "@/components/app/auth-provider";
import { Loading } from "@/components/app/common";
import { AuthCard, FormError, FormSuccess } from "@/components/public/site";
import { api, errorMessage } from "@/lib/api";
import { ButtonLink } from "@/components/public/button-link";

export function VerifyEmail() {
  const token = useSearchParams().get("token");
  const { me, reload } = useAuth();
  const [state, setState] = useState<"working" | "ok" | "error">(token ? "working" : "error");
  const [error, setError] = useState<string | null>(token ? null : "This verification link is incomplete.");
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true; // tokens are single-use: never post twice (React strict mode)
    api.post("/auth/verify-email", { token })
      .then(() => {
        setState("ok");
        void reload();
      })
      .catch((e) => {
        setError(errorMessage(e));
        setState("error");
      });
  }, [token, reload]);

  return (
    <AuthCard title="Email verification">
      {state === "working" && <Loading label="Verifying your email…" />}
      {state === "ok" && (
        <div className="space-y-4">
          <FormSuccess>Your email address is verified. Thank you!</FormSuccess>
          <ButtonLink className="h-10 w-full" href={me ? homeFor(me) : "/login"}>
            {me ? "Continue" : "Sign in"}
          </ButtonLink>
        </div>
      )}
      {state === "error" && (
        <div className="space-y-4">
          <FormError message={error ?? "The link is invalid or has expired."} />
          <p className="text-sm text-muted-foreground">
            Links expire after 48 hours and work once. Sign in and use “Resend link” in the banner to get a new one.
          </p>
          <ButtonLink variant="outline" className="h-10 w-full" href={me ? homeFor(me) : "/login"}>
            {me ? "Back to dashboard" : "Sign in"}
          </ButtonLink>
        </div>
      )}
    </AuthCard>
  );
}
