"use client";

import { useEffect } from "react";

import { Logo } from "@/components/app/common";
import { ButtonLink } from "@/components/public/button-link";
import { Button } from "@/components/ui/button";

/** Root error boundary: a friendly page instead of a blank screen; details stay in the server/browser logs. */
export default function GlobalRouteError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <div className="flex min-h-screen flex-col">
      <div className="px-4 py-4"><Logo /></div>
      <main id="main" className="flex flex-1 items-center justify-center px-4 pb-16">
        <div className="max-w-md text-center" role="alert">
          <p className="text-sm font-semibold text-gold-ink">Something went wrong</p>
          <h1 className="mt-2 text-2xl font-semibold">We could not load this page</h1>
          <p className="mt-2 text-muted-foreground">
            Please try again. If the problem continues, contact support{error.digest ? ` and quote reference ${error.digest}` : ""}.
          </p>
          <div className="mt-6 flex justify-center gap-2">
            <Button onClick={reset}>Try again</Button>
            <ButtonLink variant="outline" href="/">Back to home</ButtonLink>
          </div>
        </div>
      </main>
    </div>
  );
}
