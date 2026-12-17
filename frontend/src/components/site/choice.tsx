"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";

import { DEFAULT_DESIGN } from "@/lib/card-designs";

/** The card design chosen on the page: "Select card" in the collection fills the submission form. */
const Ctx = createContext<{ design: string; setDesign: (code: string) => void; choose: (code: string) => void } | null>(null);

export function CardChoiceProvider({ children }: { children: React.ReactNode }) {
  const [design, setDesign] = useState(DEFAULT_DESIGN);
  const choose = useCallback((code: string) => {
    setDesign(code);
    const form = document.getElementById("get-your-card");
    form?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    document.getElementById("form-heading")?.focus({ preventScroll: true });
  }, []);
  return <Ctx.Provider value={useMemo(() => ({ design, setDesign, choose }), [design, choose])}>{children}</Ctx.Provider>;
}

export function useCardChoice() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useCardChoice must be used inside <CardChoiceProvider>");
  return v;
}
