"use client";

import Link from "next/link";

export function ConsentCheckbox({ checked, onChange, error }: { checked: boolean; onChange: (v: boolean) => void; error?: string }) {
  return (
    <div className="space-y-1">
      <label htmlFor="consent" className="flex items-start gap-2 text-sm">
        <input
          id="consent"
          type="checkbox"
          className="mt-0.5 size-4 accent-[#111827]"
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          aria-invalid={!!error || undefined}
          aria-describedby={error ? "consent-error" : undefined}
        />
        <span>
          I agree to the <Link href="/terms" className="underline underline-offset-4" target="_blank">Terms</Link> and{" "}
          <Link href="/privacy" className="underline underline-offset-4" target="_blank">Privacy Policy</Link>.
        </span>
      </label>
      {error && <p id="consent-error" className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
