import type { ReactNode } from "react";

import { Disclaimer } from "@/components/layout/disclaimer";
import { Providers } from "@/components/layout/providers";
import { SiteHeader } from "@/components/layout/site-header";
import { SessionButton } from "@/features/auth/session-button";
import { ReviewLink } from "@/features/mistakes/review-link";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <Providers>
      <Disclaimer />
      <SiteHeader links={<ReviewLink />}>
        <SessionButton />
      </SiteHeader>
      <main>{children}</main>
    </Providers>
  );
}
