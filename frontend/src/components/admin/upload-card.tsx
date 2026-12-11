"use client";

/**
 * Upload Visiting Card: the administrator uploads a client's card (front, optional back; PNG), the server reads it
 * with OCR, and the suggested details open in the editable client form. Nothing is saved until "Save client".
 * If reading fails, or the administrator prefers, the same form opens empty for manual entry.
 */
import { ScanText } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/app/common";
import { CardImageUpload, type Extraction, IdentityEditor, type IdentityForm } from "@/components/admin/identity";
import { Section } from "@/components/console/ui";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";

type Img = { id: string; url: string } | null;

export function UploadVisitingCard() {
  const [front, setFront] = useState<Img>(null);
  const [back, setBack] = useState<Img>(null);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [review, setReview] = useState<{ prefill: Partial<IdentityForm>; extraction: Extraction | null } | null>(null);

  async function read() {
    if (!front) return;
    setError(null);
    setReading(true);
    try {
      const x = await api.post<Extraction>("/admin/identities/extract", { front_asset_id: front.id, back_asset_id: back?.id ?? null });
      const v = (k: keyof Extraction["fields"]) => x.fields?.[k] ?? "";
      setReview({
        extraction: x,
        prefill: {
          full_name: v("full_name"), designation: v("designation"), company_name: v("company_name"), mobile: v("mobile"),
          whatsapp: v("whatsapp"), email: v("email"), website: v("website"), office_address: v("office_address"),
          ocr_text: x.text ?? "", card_qr_text: (x.qr_codes ?? []).map((q) => q.text).join("\n"),
          card_front_asset_id: front.id, card_back_asset_id: back?.id ?? null,
        },
      });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setReading(false);
    }
  }

  function manual() {
    setReview({ extraction: null, prefill: { card_front_asset_id: front?.id ?? null, card_back_asset_id: back?.id ?? null } });
  }

  if (review)
    return (
      <div className="space-y-5">
        <PageHeader title="Review client details"
                    description={review.extraction ? "Details read from the card are filled in below. Check and correct them, add anything missing, then save."
                      : "Enter the client's details from the card, then save."}
                    actions={<Button variant="outline" onClick={() => setReview(null)}>Start over</Button>} />
        <IdentityEditor type="visiting" prefill={review.prefill} extraction={review.extraction}
                        cardUrls={{ front: front?.url ?? null, back: back?.url ?? null }}
                        onSaved={() => {
                          // Saved: the next visit to this page starts with an empty upload (Next.js keeps the
                          // page's state alive between visits; the old card must never be saved twice).
                          setReview(null);
                          setFront(null);
                          setBack(null);
                          setError(null);
                        }} />
      </div>
    );

  return (
    <div className="space-y-5">
      <PageHeader title="Upload Visiting Card"
                  description="Upload the client's visiting card as PNG. The details are read automatically for you to review." />
      <Section title="1. Card images" description="Front is required to read the details; add the back if it has more information.">
        <div className="grid gap-6 md:grid-cols-2">
          <CardImageUpload side="front" required assetId={front?.id ?? null} url={front?.url ?? null} onChange={setFront} />
          <CardImageUpload side="back" assetId={back?.id ?? null} url={back?.url ?? null} onChange={setBack} />
        </div>
      </Section>
      <Section title="2. Read the details">
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button disabled={!front || reading} onClick={read}><ScanText aria-hidden /> {reading ? "Reading the card…" : "Read details from card"}</Button>
            <Button variant="outline" disabled={reading} onClick={manual}>Enter details manually</Button>
          </div>
          {reading && <p role="status" className="text-sm text-muted-foreground">Reading text and QR codes from the card. This usually takes 5–30 seconds.</p>}
          {error && <p role="alert" className="text-sm text-destructive">{error} You can enter the details manually instead.</p>}
          <p className="text-xs text-muted-foreground">Text recognition runs on this server (no outside service). Only text that is on the card is filled in.</p>
        </div>
      </Section>
    </div>
  );
}
