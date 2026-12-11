"use client";

import { Download, ExternalLink, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, Loading, PageHeader, useApi } from "@/components/app/common";
import { QrImage, StateBadge, type IdentitySummary } from "@/components/admin/identity";
import { selectClass } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, download, errorMessage } from "@/lib/api";
import { COMMERCE_ENABLED } from "@/lib/features";
import { cn } from "@/lib/utils";

export default function QrManagement() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [type, setType] = useState(COMMERCE_ENABLED ? "" : "visiting");
  useEffect(() => {
    const t = setTimeout(() => setQuery(q), 300);
    return () => clearTimeout(t);
  }, [q]);
  const list = useApi(() => api.get<{ total: number; items: IdentitySummary[] }>("/admin/identities", { q: query, type, limit: 200 }), [query, type]);
  return (
    <div className="space-y-5">
      <PageHeader title={COMMERCE_ENABLED ? "QR code management" : "QR Codes"}
                  description={COMMERCE_ENABLED
                    ? "Every profile has one permanent QR code. It encodes only the Sofzenix resolver address, so it keeps working when details change."
                    : "Every client has one permanent QR code that opens their Sofzenix page. It never changes when details are updated. Download it as PNG."} />
      <div className="flex flex-wrap items-end gap-3">
        <div className="relative min-w-60 flex-1">
          <Label htmlFor="qr-search" className="sr-only">Search</Label>
          <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-muted-foreground" aria-hidden />
          <Input id="qr-search" type="search" className="pl-8" placeholder="Search by name or company" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        {COMMERCE_ENABLED && <div>
          <Label htmlFor="qr-type" className="sr-only">Type</Label>
          <select id="qr-type" className={cn(selectClass, "w-52")} value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">Visiting cards and resumes</option>
            <option value="visiting">Visiting cards</option>
            <option value="resume">Employee resumes</option>
          </select>
        </div>}
      </div>
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} retry={list.reload} /> :
        list.data!.items.length === 0 ? <EmptyState title="No QR codes" description="QR codes are created with each profile." /> : (
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="QR codes">
            {list.data!.items.map((x) => (
              <li key={x.id} className="flex gap-3 rounded-xl border bg-card p-3">
                {x.qr && <QrImage id={x.id} token={x.qr.token} name={x.full_name} size={104} />}
                <div className="min-w-0 flex-1 space-y-1.5 text-sm">
                  <Link href={`/admin/identities/${x.id}`} className="block truncate font-medium hover:underline">{x.full_name}</Link>
                  <div className="flex items-center gap-2"><StateBadge state={x.state} /><span className="text-xs text-muted-foreground">{x.scans} scans</span></div>
                  <p className="truncate font-mono text-[11px] text-muted-foreground" title={x.qr?.url}>{x.qr?.url}</p>
                  <div className="flex flex-wrap gap-1.5">
                    <Button size="xs" onClick={() => download(`/admin/identities/${x.id}/qr.png`, `${x.slug}-qr.png`).catch((e) => toast.error(errorMessage(e)))}>
                      <Download aria-hidden /> PNG<span className="sr-only"> QR code of {x.full_name}</span>
                    </Button>
                    {x.published && x.active && (
                      <a href={`/p/${x.slug}`} target="_blank" rel="noopener noreferrer" className="inline-flex h-6 items-center gap-1 rounded-md border px-2 text-xs hover:bg-muted">
                        Open <ExternalLink className="size-3" aria-hidden /><span className="sr-only"> profile of {x.full_name} (new tab)</span>
                      </a>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
    </div>
  );
}
