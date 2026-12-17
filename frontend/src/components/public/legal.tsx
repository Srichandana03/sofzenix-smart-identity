import { COMMERCE_ENABLED } from "@/lib/features";
import { SiteFooter, SiteHeader } from "@/components/public/site";

export function LegalPage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <SiteHeader />
      <main id="main" className="mx-auto w-full max-w-3xl flex-1 px-4 py-12">
        <h1 className="text-3xl font-semibold">{title}</h1>
        {COMMERCE_ENABLED && <p role="note" className="mt-4 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Development build: this text is a plain-language summary of how the software behaves. It has not been
          reviewed by a lawyer and must be replaced with reviewed legal text before public launch.
        </p>}
        <div className="mt-8 space-y-6 text-sm leading-relaxed [&_h2]:text-lg [&_h2]:font-semibold [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:space-y-1">
          {children}
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
