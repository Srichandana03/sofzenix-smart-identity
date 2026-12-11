import { Check, type LucideIcon } from "lucide-react";

import { ButtonLink } from "@/components/public/button-link";

export function FeatureGrid({ items, columns = 3 }: {
  items: { icon: LucideIcon; title: string; body: string }[]; columns?: 2 | 3 | 4;
}) {
  const cols = { 2: "sm:grid-cols-2", 3: "sm:grid-cols-2 lg:grid-cols-3", 4: "sm:grid-cols-2 lg:grid-cols-4" }[columns];
  return (
    <ul className={`grid gap-4 ${cols}`}>
      {items.map((x) => (
        <li key={x.title} className="rounded-2xl border bg-white p-5 transition-shadow hover:shadow-md">
          <span className="grid size-10 place-items-center rounded-xl bg-gold/15">
            <x.icon className="size-5 text-gold-ink" aria-hidden />
          </span>
          <h3 className="mt-3 font-semibold">{x.title}</h3>
          <p className="mt-1 text-sm text-muted-foreground">{x.body}</p>
        </li>
      ))}
    </ul>
  );
}

export function CheckList({ items }: { items: string[] }) {
  return (
    <ul className="space-y-2.5">
      {items.map((t) => (
        <li key={t} className="flex gap-2.5 text-sm">
          <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
          <span>{t}</span>
        </li>
      ))}
    </ul>
  );
}

export function Section({ title, intro, children, tone = "plain", id }: {
  title: string; intro?: React.ReactNode; children: React.ReactNode; tone?: "plain" | "white"; id?: string;
}) {
  return (
    <section id={id} className={tone === "white" ? "border-y bg-white" : undefined}>
      <div className="mx-auto max-w-6xl px-4 py-14 sm:py-16">
        <h2 className="text-3xl font-semibold tracking-tight">{title}</h2>
        {intro && <p className="mt-3 max-w-2xl text-muted-foreground">{intro}</p>}
        <div className="mt-8">{children}</div>
      </div>
    </section>
  );
}

export function CtaBand({ title = "Ready to share who you are?", body = "Digital profiles are free. Pay only for printed PVC cards." }: {
  title?: string; body?: string;
}) {
  return (
    <section className="mx-auto max-w-6xl px-4 py-14">
      <div className="flex flex-col items-start gap-6 rounded-3xl bg-[#111827] px-6 py-10 text-white sm:flex-row sm:items-center sm:justify-between sm:px-10">
        <div>
          <h2 className="text-2xl font-semibold sm:text-3xl">{title}</h2>
          <p className="mt-2 text-slate-300">{body}</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <ButtonLink size="lg" className="h-11 bg-gold px-5 text-[#111827] hover:bg-gold/90" href="/register">Get started free</ButtonLink>
          <ButtonLink size="lg" variant="outline" className="h-11 border-white/30 bg-transparent px-5 text-white hover:bg-white/10 hover:text-white" href="/contact">Talk to us</ButtonLink>
        </div>
      </div>
    </section>
  );
}
