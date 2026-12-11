"use client";

import { EmptyState, ErrorState, Loading, PageHeader, StatusBadge, useApi } from "@/components/app/common";
import { LinkButton } from "@/components/console/ui";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import type { Design } from "@/lib/types";

type ProfileQueueItem = {
  id: string; display_name: string; type: string; status: string; owner: { name: string; email: string };
  company_issued: boolean; version_number: number | null; submitted_at: string | null; republish: boolean;
};

export default function ReviewsPage() {
  const profiles = useApi(() => api.get<ProfileQueueItem[]>("/admin/reviews/profiles"));
  const designs = useApi(() => api.get<Design[]>("/admin/reviews/designs"));
  return (
    <div className="space-y-6">
      <PageHeader title="Review queue" description="Profiles must be approved before they go public; card designs are reviewed separately before printing." />
      <Tabs defaultValue="profiles">
        <TabsList aria-label="Review queues">
          <TabsTrigger value="profiles">Profiles ({profiles.data?.length ?? "…"})</TabsTrigger>
          <TabsTrigger value="designs">Card designs ({designs.data?.length ?? "…"})</TabsTrigger>
        </TabsList>
        <TabsContent value="profiles" className="mt-4">
          {profiles.loading ? <Loading /> : profiles.error ? <ErrorState error={profiles.error} retry={profiles.reload} /> :
            !profiles.data?.length ? <EmptyState title="No profiles waiting" description="New submissions appear here." /> : (
              <div className="rounded-xl border bg-card">
                <Table>
                  <TableCaption className="sr-only">Profiles awaiting review, oldest first</TableCaption>
                  <TableHeader><TableRow><TableHead>Profile</TableHead><TableHead>Owner</TableHead><TableHead>Type</TableHead><TableHead>Version</TableHead><TableHead>Submitted</TableHead><TableHead>Status</TableHead><TableHead><span className="sr-only">Review</span></TableHead></TableRow></TableHeader>
                  <TableBody>
                    {profiles.data.map((p) => (
                      <TableRow key={p.id}>
                        <TableCell className="font-medium">{p.display_name}{p.company_issued && <span className="ml-2 rounded bg-sky-100 px-1.5 text-xs text-sky-800">company</span>}{p.republish && <span className="ml-1 rounded bg-slate-100 px-1.5 text-xs">update</span>}</TableCell>
                        <TableCell><div>{p.owner.name}</div><div className="text-xs text-muted-foreground">{p.owner.email}</div></TableCell>
                        <TableCell className="capitalize">{p.type}</TableCell>
                        <TableCell>v{p.version_number ?? "?"}</TableCell>
                        <TableCell>{date(p.submitted_at, true)}</TableCell>
                        <TableCell><StatusBadge status={p.status} /></TableCell>
                        <TableCell className="text-right"><LinkButton size="sm" href={`/admin/reviews/profiles/${p.id}`}>Review</LinkButton></TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
        </TabsContent>
        <TabsContent value="designs" className="mt-4">
          {designs.loading ? <Loading /> : designs.error ? <ErrorState error={designs.error} retry={designs.reload} /> :
            !designs.data?.length ? <EmptyState title="No card designs waiting" /> : (
              <div className="rounded-xl border bg-card">
                <Table>
                  <TableCaption className="sr-only">Card designs awaiting review</TableCaption>
                  <TableHeader><TableRow><TableHead>Design</TableHead><TableHead>Profile</TableHead><TableHead>Template</TableHead><TableHead>Version</TableHead><TableHead>Submitted</TableHead><TableHead><span className="sr-only">Review</span></TableHead></TableRow></TableHeader>
                  <TableBody>
                    {designs.data.map((d) => (
                      <TableRow key={d.id}>
                        <TableCell className="font-medium">{d.name}</TableCell>
                        <TableCell>{d.profile?.display_name} <span className="text-xs capitalize text-muted-foreground">({d.profile?.type})</span></TableCell>
                        <TableCell>{d.template.name} <span className="text-xs text-muted-foreground">({d.template.orientation})</span></TableCell>
                        <TableCell>v{d.version}</TableCell>
                        <TableCell>{date(d.submitted_at, true)}</TableCell>
                        <TableCell className="text-right"><LinkButton size="sm" href={`/admin/reviews/designs/${d.id}`}>Review</LinkButton></TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
