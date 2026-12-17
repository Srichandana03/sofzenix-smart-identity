"use client";

/**
 * The client's physical visiting card (final scope add-on): CR80 landscape, 85.60 x 53.98 mm, 300 DPI PNGs built by
 * the backend from the PUBLISHED details (GET /admin/identities/{id}/visiting-card). Front: gold name, designation and
 * company in the chosen design. Back: the client's own Sofzenix QR, centred. Preview, PNG downloads, both sides (ZIP of the two
 * PNGs) and a print view that prints at the actual card size through the browser's own print dialog.
 */
import { CreditCard, Download, Printer } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Section } from "@/components/console/ui";
import { Button, buttonVariants } from "@/components/ui/button";
import { download, errorMessage, request } from "@/lib/api";
import { cn } from "@/lib/utils";

export type CardSide = "front" | "back";
type Sides = "both" | CardSide;
type Check = {
  design: { code: string; name: string };
  sides: Record<CardSide, { width: number; height: number; dpi: number[]; corner_colors: string[] }>;
  warnings: string[];
  qr: { status: string; expected: string; warning: string | null };
};

const LABEL: Record<CardSide, string> = { front: "Front", back: "Back" };

/** Loads one side as an object URL (authenticated request; the session refreshes if needed). */
export function useCardImage(id: string, side: CardSide, version: string | number, enabled = true) {
  const key = `${id}/${side}/${version}`;
  const [state, setState] = useState<{ key: string; src: string | null; error: string | null }>({ key: "", src: null, error: null });
  useEffect(() => {
    if (!enabled) return;
    let url: string | null = null;
    let alive = true;
    request<Response>(`/admin/identities/${id}/visiting-card`, { query: { side, inline: "true", v: version }, raw: true })
      .then((r) => r.blob())
      .then((b) => {
        if (!alive) return;
        url = URL.createObjectURL(b);
        setState({ key, src: url, error: null });
      })
      .catch((e) => alive && setState({ key, src: null, error: errorMessage(e) }));
    return () => {
      alive = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, side, version, enabled, key]);
  // a result for an older id/side/version is not shown
  return state.key === key ? { src: state.src, error: state.error } : { src: null, error: null };
}

function CardImage({ id, side, version, name }: { id: string; side: CardSide; version: string; name: string }) {
  const { src, error } = useCardImage(id, side, version);
  return (
    <figure className="space-y-1.5">
      <div className="aspect-[85.6/53.98] w-full max-w-md overflow-hidden rounded-[3.7%] bg-[#0b0b0c] shadow-md ring-1 ring-black/10">
        {/* eslint-disable-next-line @next/next/no-img-element -- object URL of an authenticated PNG */}
        {src && <img src={src} alt={`${LABEL[side]} of ${name}'s visiting card`} className="size-full" />}
        {!src && !error && <p className="grid size-full place-items-center text-xs text-[#c9a961]">Preparing {LABEL[side].toLowerCase()}…</p>}
        {error && <p role="alert" className="grid size-full place-items-center p-4 text-center text-xs text-red-300">{error}</p>}
      </div>
      <figcaption className="text-xs text-muted-foreground">{LABEL[side]} · 85.60 × 53.98 mm · 300 DPI PNG</figcaption>
    </figure>
  );
}

/** Section on the client management page. */
export function VisitingCardSection({ id, slug, name, published, version }: {
  id: string; slug: string; name: string; published: boolean; version: string;
}) {
  const [show, setShow] = useState(false);
  const [check, setCheck] = useState<Check | null>(null);
  const get = (side: Sides) => {
    const file = side === "both" ? `${slug}-visiting-card.zip` : `${slug}-visiting-card-${side}.png`;
    download(`/admin/identities/${id}/visiting-card`, file, { side }).catch((e) => toast.error(errorMessage(e)));
  };
  useEffect(() => {
    if (!show) return;
    request<Check>(`/admin/identities/${id}/visiting-card/check`).then(setCheck).catch(() => setCheck(null));
  }, [show, id, version]);

  return (
    <Section title="Physical visiting card"
             description="Built from the published details in the chosen card design: name, designation and company on the front, the client's own QR code on the back. CR80 size (85.60 × 53.98 mm), 300 DPI PNG.">
      {!published ? (
        <p className="text-sm text-muted-foreground">Publish the client first: the card uses the published details.</p>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant={show ? "secondary" : "default"} aria-expanded={show} onClick={() => setShow((s) => !s)}>
              <CreditCard aria-hidden /> {show ? "Hide preview" : "Preview Visiting Card"}
            </Button>
            <Button size="sm" variant="outline" onClick={() => get("front")}><Download aria-hidden /> Download Front (PNG)</Button>
            <Button size="sm" variant="outline" onClick={() => get("back")}><Download aria-hidden /> Download Back (PNG)</Button>
            <Button size="sm" variant="outline" onClick={() => get("both")}><Download aria-hidden /> Download Both Cards</Button>
            <Link href={`/admin/identities/${id}/print`} target="_blank" rel="noopener"
                  className={cn(buttonVariants({ variant: "outline", size: "sm" }))}>
              <Printer aria-hidden /> Print Visiting Card<span className="sr-only"> (opens a new tab)</span>
            </Link>
          </div>
          <p className="text-xs text-muted-foreground">&ldquo;Download Both Cards&rdquo; saves a ZIP file containing the front and back PNGs.
            Saved changes appear on the card after <strong>Publish changes</strong>; the QR code never changes.</p>
          {show && (
            <div className="space-y-3">
              <div className="grid gap-4 sm:grid-cols-2">
                <CardImage id={id} side="front" version={version} name={name} />
                <CardImage id={id} side="back" version={version} name={name} />
              </div>
              {check && (
                <ul role="status" className="space-y-1 text-xs">
                  <li className={check.qr.status === "pass" ? "text-emerald-700" : "text-destructive"}>
                    {check.qr.status === "pass" ? `QR on the back decoded by an independent reader: ${check.qr.expected}`
                      : `The QR on the back did not decode to ${check.qr.expected}.`}
                  </li>
                  <li className="text-muted-foreground">
                    Design: {check.design.name}. {check.sides.front.width} × {check.sides.front.height} px per side at {check.sides.front.dpi[0]} DPI.
                  </li>
                  {check.qr.warning && <li className="text-amber-700">{check.qr.warning}. Do not print final cards with this address.</li>}
                  {check.warnings.map((w) => <li key={w} className="text-amber-700">{w}</li>)}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
    </Section>
  );
}

/** Print view: each chosen side is one page of exactly 85.60 x 53.98 mm with no margins. */
export function VisitingCardPrint({ id }: { id: string }) {
  const [sides, setSides] = useState<Sides>("both");
  const [version] = useState(() => String(Date.now()));
  const front = useCardImage(id, "front", version);
  const back = useCardImage(id, "back", version);
  const [loaded, setLoaded] = useState<Record<CardSide, boolean>>({ front: false, back: false });
  const autoPrinted = useRef(false);
  const shown: CardSide[] = sides === "both" ? ["front", "back"] : [sides];
  const ready = shown.every((s) => loaded[s]);
  const error = front.error || back.error;
  const print = useCallback(() => window.print(), []);
  // The printer's overspill takes the card's own background colour, whatever the design.
  const [ground, setGround] = useState("#0b0b0c");
  useEffect(() => {
    request<Check>(`/admin/identities/${id}/visiting-card/check`)
      .then((c) => /^#[0-9a-f]{6}$/i.test(c.sides.front.corner_colors[0]) && setGround(c.sides.front.corner_colors[0])).catch(() => {});
  }, [id]);

  useEffect(() => {
    // Opened from "Print Visiting Card": show the browser's print dialog once both sides are ready.
    if (!ready || autoPrinted.current) return;
    const t = setTimeout(() => {
      autoPrinted.current = true;
      print();
    }, 300);
    return () => clearTimeout(t);
  }, [ready, print]);

  return (
    <div className="card-print">
      <style>{`
        @page { size: 85.6mm 53.98mm; margin: 0; }
        @media print {
          html, body { margin: 0 !important; padding: 0 !important; background: ${ground} !important; }
          .card-print-page { width: 85.6mm; height: 53.98mm; margin: 0; break-after: page; overflow: hidden; }
          .card-print-page:last-child { break-after: auto; }
          .card-print-page img { display: block; width: 85.6mm; height: 53.98mm; }
          * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
        }
      `}</style>
      <div className="mb-6 space-y-4 print:hidden">
        <div>
          <h1 className="font-heading text-2xl font-semibold">Print Visiting Card</h1>
          <p className="text-sm text-muted-foreground">Each side prints on its own page at the actual card size, 85.60 × 53.98 mm.</p>
        </div>
        <fieldset className="flex flex-wrap items-center gap-4">
          <legend className="mb-2 text-sm font-medium">Sides to print</legend>
          {([["both", "Front and back"], ["front", "Front only"], ["back", "Back only"]] as const).map(([v, l]) => (
            <label key={v} className="flex items-center gap-2 text-sm">
              <input type="radio" name="sides" value={v} checked={sides === v} onChange={() => setSides(v)} /> {l}
            </label>
          ))}
        </fieldset>
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={print} disabled={!ready}><Printer aria-hidden /> Print</Button>
          {!ready && !error && <span role="status" className="text-sm text-muted-foreground">Preparing the card…</span>}
          {error && <span role="alert" className="text-sm text-destructive">{error}</span>}
        </div>
        <div className="rounded-lg border bg-muted/40 p-3 text-sm">
          <p className="font-medium">In the print dialog:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground">
            <li>Scale: <strong>100%</strong> / <strong>Actual size</strong> (not &ldquo;Fit to page&rdquo;).</li>
            <li>Margins: <strong>None</strong>. Turn on <strong>Background graphics</strong> if it is offered.</li>
            <li>Paper: the card printer&apos;s CR80 card (85.60 × 53.98 mm), landscape. For a duplex card printer choose &ldquo;Front and back&rdquo;.</li>
          </ul>
        </div>
      </div>
      <div className="flex flex-wrap gap-6 print:block">
        {shown.map((s) => {
          const src = s === "front" ? front.src : back.src;
          return (
            <div key={s} className="card-print-page aspect-[85.6/53.98] w-full max-w-md bg-[#0b0b0c] shadow-md print:max-w-none print:shadow-none">
              {/* eslint-disable-next-line @next/next/no-img-element -- object URL of an authenticated PNG */}
              {src && <img src={src} alt={`${LABEL[s]} of the visiting card`} className="size-full"
                           onLoad={() => setLoaded((l) => ({ ...l, [s]: true }))} />}
            </div>
          );
        })}
      </div>
    </div>
  );
}
