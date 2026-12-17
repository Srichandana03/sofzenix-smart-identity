"use client";

/** The card collection: studio pictures (Sofzenix branding only), a large detail view whose printed card flips between
 * front and back, and "Select card". */
import { ArrowRight, RefreshCw, X } from "lucide-react";
import { useRef, useState } from "react";

import { lineButton, solidButton } from "@/components/site/chrome";
import { useCardChoice } from "@/components/site/choice";
import { Tilt } from "@/components/site/motion";
import { CARD_DESIGNS, CUSTOM_DESIGNS, designByCode, flatImage, studioImage, type CardDesign } from "@/lib/card-designs";
import { cn } from "@/lib/utils";

const CUSTOM: CardDesign = {
  ...CUSTOM_DESIGNS[0], name: "Customized", short: "Customized",
  description: "Modern lettering with a slim colour band on the edge, in four colourways. Tell us in your notes if you have another colour in mind.",
  look: "Espresso, midnight navy, forest green or burgundy",
};
// Luxury Black opens the collection; the signature card and the customised colourways close it.
const ORDER = ["luxury_black", "sleek_silver", "aura_white", "royal_gold", "black_gold"];
const SHOWN: CardDesign[] = [...ORDER.map((c) => designByCode(c)), CUSTOM];

const ring = "outline-none focus-visible:ring-2 focus-visible:ring-bronze-light focus-visible:ring-offset-4 focus-visible:ring-offset-noir";

function Swatches({ designs }: { designs: CardDesign[] }) {
  return (
    <span className="flex shrink-0 gap-1.5 pt-2" aria-hidden>
      {designs.map((d) => (
        <span key={d.code} className="flex size-7 items-center justify-center ring-1 ring-ivory/30" style={{ background: d.face }}>
          <span className="h-0.5 w-3.5" style={{ background: d.ink }} />
        </span>
      ))}
    </span>
  );
}

export function Collection() {
  const { choose } = useCardChoice();
  const [shown, setShown] = useState<CardDesign | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const open = (d: CardDesign) => {
    setShown(d);
    dialog.current?.showModal();
  };
  const select = (code: string) => {
    dialog.current?.close();
    choose(code);
  };
  return (
    <>
      <ul className="grid gap-x-6 gap-y-16 md:grid-cols-2 lg:gap-x-10 lg:gap-y-24">
        {SHOWN.map((d, i) => {
          const custom = d === CUSTOM;
          return (
            <li key={d.name} style={{ "--i": i % 2 } as React.CSSProperties} className="rise group">
              <Tilt className="card-lift relative">
              <button type="button" onClick={() => open(d)} aria-label={`View ${d.name} in detail`} className={cn("block w-full overflow-hidden bg-cocoa text-left", ring)}>
                {/* eslint-disable-next-line @next/next/no-img-element -- pre-sized local file */}
                <img src={custom ? "/cards/custom.webp" : studioImage(d.code)} width={1280} height={960} loading="lazy" decoding="async"
                     alt={custom ? "Four customized cards in espresso, navy, forest green and burgundy, with the Sofzenix logo" : `${d.name} card: front with the Sofzenix logo, back with the Sofzenix QR code`}
                     className="aspect-[4/3] w-full object-cover transition-transform duration-700 ease-out motion-safe:group-hover:scale-[1.035]" />
              </button>
              </Tilt>
              <div className="mt-6 flex items-start justify-between gap-6">
                <h3 className="font-display text-2xl font-bold tracking-[-0.025em] text-ivory sm:text-3xl">{d.name}</h3>
                <Swatches designs={custom ? CUSTOM_DESIGNS : [d]} />
              </div>
              <p className="mt-3 max-w-[46ch] leading-relaxed text-ivory/75">{d.description}</p>
              <div className="mt-5 flex flex-wrap gap-x-7 gap-y-2 text-[0.95rem] font-medium">
                <button type="button" onClick={() => select(d.code)} className={cn("inline-flex min-h-11 items-center gap-2 border-b border-bronze-light text-ivory transition-colors hover:text-white", ring)}>
                  Select card<span className="sr-only">: {d.name}</span> <ArrowRight className="size-4 transition-transform motion-safe:group-hover:translate-x-1" aria-hidden />
                </button>
                <button type="button" onClick={() => open(d)} className={cn("inline-flex min-h-11 items-center text-ivory/75 transition-colors hover:text-white", ring)}>
                  View details<span className="sr-only"> of {d.name}</span>
                </button>
              </div>
            </li>
          );
        })}
      </ul>

      <dialog ref={dialog} aria-labelledby="card-detail-name" onClose={() => setShown(null)}
              onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()}
              className="site-dialog site-root m-auto max-h-[94dvh] w-[min(72rem,calc(100vw-1.5rem))] max-w-none overflow-y-auto overscroll-contain bg-noir text-ivory ring-1 ring-ivory/15 backdrop:bg-black/80">
        {shown && <Detail key={shown.name} design={shown} options={shown === CUSTOM ? CUSTOM_DESIGNS : [shown]} onSelect={select} onClose={() => dialog.current?.close()} />}
      </dialog>
    </>
  );
}

function Detail({ design, options, onSelect, onClose }: {
  design: CardDesign; options: CardDesign[]; onSelect: (code: string) => void; onClose: () => void;
}) {
  const [code, setCode] = useState(options[0].code);
  const d = CARD_DESIGNS.find((x) => x.code === code)!;
  return (
    <div className="relative">
      <button type="button" onClick={onClose} aria-label="Close details" className={cn("absolute right-3 top-3 z-10 grid size-11 place-items-center bg-noir/80", ring)}>
        <X className="size-5" aria-hidden />
      </button>
      {/* eslint-disable-next-line @next/next/no-img-element -- pre-sized local file */}
      <img key={code} src={studioImage(code)} width={1280} height={960} alt={`${d.name} card: front with the Sofzenix logo, back with the Sofzenix QR code`} className="view-in aspect-[4/3] w-full object-cover sm:aspect-[16/9]" />
      <div className="grid gap-10 p-5 sm:p-10 lg:grid-cols-[1fr_1.35fr] lg:gap-14">
        <div>
          <h2 id="card-detail-name" className="font-display text-4xl font-extrabold tracking-[-0.035em] sm:text-5xl">{design.name}</h2>
          <p className="mt-4 leading-relaxed text-ivory/80">{design.description}</p>
          {options.length > 1 && (
            <fieldset className="mt-6">
              <legend className="text-sm text-ivory/75">Colour: <span className="text-ivory">{d.short}</span></legend>
              <div className="mt-3 flex flex-wrap gap-2">
                {options.map((o) => (
                  <label key={o.code} className="cursor-pointer">
                    <input type="radio" name="colour" className="peer sr-only" checked={code === o.code} onChange={() => setCode(o.code)} aria-label={o.short} />
                    <span className="block size-11 ring-1 ring-ivory/30 peer-checked:ring-2 peer-checked:ring-ivory peer-focus-visible:outline-2 peer-focus-visible:outline-offset-4 peer-focus-visible:outline-bronze-light" style={{ background: o.face }} />
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          <dl className="mt-6 divide-y divide-ivory/10 border-y border-ivory/10 text-sm">
            {[["Colours", d.look], ["Front", "Name, designation and company"], ["Back", "Your personal QR code"], ["Size", "Standard card, 85.6 × 54 mm"]].map(([k, v]) => (
              <div key={k} className="grid grid-cols-[6rem_1fr] gap-3 py-3"><dt className="text-ivory/65">{k}</dt><dd>{v}</dd></div>
            ))}
          </dl>
          <div className="mt-8 flex flex-wrap gap-3">
            <button type="button" onClick={() => onSelect(code)} className={solidButton}>Get this card</button>
            <button type="button" onClick={onClose} className={lineButton}>Back to all cards</button>
          </div>
        </div>
        <FlipCard code={code} name={d.name} />
      </div>
    </div>
  );
}

/** The printed card at full size: it floats gently and turns over to show the back (button, or a click on the card). */
function FlipCard({ code, name }: { code: string; name: string }) {
  const [side, setSide] = useState<"front" | "back">("front");
  const other = side === "front" ? "back" : "front";
  return (
    <figure className="content-start">
      <div className="flip-float">
        <button type="button" onClick={() => setSide(other)} data-side={side} aria-label={`Turn the card over to see the ${other}`}
                className={cn("flip block w-full", ring)} data-testid="card-flip">
          <span className="flip-inner">
            {(["front", "back"] as const).map((s) => (
              // eslint-disable-next-line @next/next/no-img-element -- pre-sized local file
              <img key={s} src={flatImage(code, s)} width={1012} height={638} loading="lazy" aria-hidden={s !== side}
                   alt={`${name}: ${s} of the card, shown with ${s === "front" ? "the Sofzenix logo" : "the Sofzenix QR code"}`}
                   className={cn("w-full rounded-[3.7%] shadow-[0_30px_60px_-28px_rgba(0,0,0,.9)] ring-1 ring-ivory/15", s === "back" && "flip-back")} />
            ))}
          </span>
        </button>
      </div>
      <figcaption className="mt-5 flex flex-wrap items-center justify-between gap-3 text-sm text-ivory/75">
        <span>{side === "front" ? "Front" : "Back"}. Pictured with Sofzenix branding; your card carries your own details and QR code.</span>
        <button type="button" onClick={() => setSide(other)} className={cn("inline-flex min-h-11 items-center gap-2 border-b border-bronze-light font-semibold text-ivory", ring)}>
          <RefreshCw className="size-4" aria-hidden /> Show {other}
        </button>
      </figcaption>
    </figure>
  );
}
