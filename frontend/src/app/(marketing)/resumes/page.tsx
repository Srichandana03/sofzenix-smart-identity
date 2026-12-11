import { Award, Briefcase, Download, Eye, FileUp, GraduationCap, Languages, Lock, Wrench } from "lucide-react";
import type { Metadata } from "next";

import { CheckList, CtaBand, FeatureGrid, Section } from "@/components/public/marketing";
import { PageHero, SitePage } from "@/components/public/site";
import { ButtonLink } from "@/components/public/button-link";

export const metadata: Metadata = {
  title: "Digital resumes",
  description: "A structured digital resume with experience, education, skills, projects and a privacy-aware PDF download.",
};

export default function ResumesPage() {
  return (
    <SitePage>
      <PageHero eyebrow="Digital resume" title="A resume recruiters can open from a card."
                actions={<>
                  <ButtonLink size="lg" className="h-11 bg-gold px-5 text-[#111827] hover:bg-gold/90" href="/register">Build your resume</ButtonLink>
                  <ButtonLink size="lg" variant="outline" className="h-11 border-white/30 bg-transparent px-5 text-white hover:bg-white/10 hover:text-white" href="/p/asha-verma-demo01">See an example</ButtonLink>
                </>}>
        <p>Structured sections, a professional web page and a generated PDF — with you in control of who sees what.</p>
      </PageHero>
      <Section title="Every section a recruiter looks for">
        <FeatureGrid items={[
          { icon: Briefcase, title: "Experience timeline", body: "Roles, companies, dates and responsibilities, with current positions marked." },
          { icon: GraduationCap, title: "Education", body: "Institution, degree, specialization, dates and grade." },
          { icon: Wrench, title: "Skills", body: "Grouped by category with proficiency levels." },
          { icon: FileUp, title: "Projects & portfolio", body: "Descriptions, technologies and links to your work." },
          { icon: Award, title: "Certifications & achievements", body: "Issuer, dates and credential links." },
          { icon: Languages, title: "Languages", body: "The languages you speak and how well." },
        ]} />
      </Section>
      <Section title="Privacy on every download" tone="white">
        <div className="grid gap-10 md:grid-cols-2">
          <CheckList items={[
            "Make your resume public, unlisted, or private for approved viewers only.",
            "Hide individual fields such as phone, location or attachments.",
            "Approve access requests with an optional expiry, and revoke them anytime.",
            "Share time-limited private links with specific recruiters.",
          ]} />
          <ul className="grid gap-3 sm:grid-cols-3 md:grid-cols-1 lg:grid-cols-3">
            {[{ icon: Eye, t: "Live privacy", b: "Restrictive changes apply immediately." },
              { icon: Download, t: "Generated PDF", b: "Built from your approved profile, hidden fields left out." },
              { icon: Lock, t: "Your own PDF", b: "Attach an uploaded resume under the same rules." }].map((x) => (
              <li key={x.t} className="rounded-2xl bg-background p-4">
                <x.icon className="size-5 text-gold-ink" aria-hidden />
                <p className="mt-2 font-medium">{x.t}</p>
                <p className="text-sm text-muted-foreground">{x.b}</p>
              </li>
            ))}
          </ul>
        </div>
      </Section>
      <CtaBand title="Your next role starts with a scan." />
    </SitePage>
  );
}
