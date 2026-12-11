"use client";

/** Accessible daily views/scans chart: SVG bars plus a visually hidden data table. */
export function DailyChart({ data }: { data: { date: string; views: number; scans: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.views + d.scans)) * 1.15;
  const slots = Math.max(data.length, 14);
  const w = 100 / slots;
  const off = slots - data.length;
  return (
    <figure>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" className="h-40 w-full" aria-hidden>
        {data.map((d, i) => {
          const hv = (d.views / max) * 40;
          const hs = (d.scans / max) * 40;
          return (
            <g key={d.date}>
              <rect x={(off + i) * w + w * 0.15} width={w * 0.7} y={40 - hv - hs} height={hv} fill="#111827" />
              <rect x={(off + i) * w + w * 0.15} width={w * 0.7} y={40 - hs} height={hs} fill="#C6A15B" />
            </g>
          );
        })}
      </svg>
      <figcaption className="mt-2 flex gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-[#111827]" />Page views</span>
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-[#C6A15B]" />QR scans</span>
      </figcaption>
      <table className="sr-only">
        <caption>Daily page views and QR scans</caption>
        <thead><tr><th>Date</th><th>Views</th><th>Scans</th></tr></thead>
        <tbody>{data.map((d) => <tr key={d.date}><td>{d.date}</td><td>{d.views}</td><td>{d.scans}</td></tr>)}</tbody>
      </table>
    </figure>
  );
}
