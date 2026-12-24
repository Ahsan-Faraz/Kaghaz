import type { Metadata } from "next";

import { SiteFooter } from "@/components/layout/site-footer";
import { PublicHeader } from "@/components/layout/site-header";
import { Honest } from "@/features/landing/honest";
import { Proof } from "@/features/landing/proof";
import { Years } from "@/features/landing/years";

export const metadata: Metadata = { title: "How it works" };

export default function HowItWorksPage() {
  return (
    <>
      <PublicHeader />
      <main>
        <h1 className="gutter pt-8 pb-12 text-5xl sm:text-6xl">How it works</h1>
        <Years />
        <Proof />
        <Honest />
      </main>
      <SiteFooter />
    </>
  );
}
