"use client";

import { QrCode } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Loading, Logo } from "@/components/app/common";
import { api, ApiError } from "@/lib/api";
import { ButtonLink } from "@/components/public/button-link";

type Result = "ok" | "restricted" | "revoked" | "disabled" | "unavailable" | "unknown" | "error";

const MESSAGES: Record<Exclude<Result, "ok" | "restricted">, { title: string; body: string }> = {
  revoked: { title: "This QR code has been replaced", body: "The owner revoked this code, for example after a card was lost. Ask them for their current card or link." },
  disabled: { title: "This profile is not active", body: "The owner or their organisation has turned this profile off." },
  unavailable: { title: "Profile not available", body: "This profile is not published right now." },
  unknown: { title: "Unknown QR code", body: "We could not find a Sofzenix profile for this code. Check that the whole code was scanned." },
  error: { title: "Something went wrong", body: "We could not open this profile. Please try again in a moment." },
};

export function QrResolver({ token }: { token: string }) {
  const router = useRouter();
  const [result, setResult] = useState<Result | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // one scan = one log entry
    started.current = true;
    api.get<{ result: Result; path: string | null }>(`/public/qr/${encodeURIComponent(token)}`)
      .then((r) => {
        if ((r.result === "ok" || r.result === "restricted") && r.path) router.replace(r.path);
        else setResult(r.result);
      })
      .catch((e) => setResult(e instanceof ApiError && e.status === 404 ? "unknown" : "error"));
  }, [token, router]);

  if (!result || result === "ok" || result === "restricted") return <Loading label="Opening profile…" />;
  const m = MESSAGES[result];
  return (
    <div className="flex min-h-screen flex-col">
      <div className="px-4 py-4"><Logo /></div>
      <main id="main" className="flex flex-1 items-center justify-center px-4 pb-16">
        <div className="max-w-md rounded-2xl border bg-white p-8 text-center">
          <QrCode className="mx-auto size-10 text-slate" aria-hidden />
          <h1 className="mt-4 text-xl font-semibold">{m.title}</h1>
          <p className="mt-2 text-sm text-muted-foreground">{m.body}</p>
          <ButtonLink variant="outline" className="mt-6" href="/">Go to Sofzenix</ButtonLink>
        </div>
      </main>
    </div>
  );
}
