import type { ReactNode } from "react";

import { Disclaimer } from "@/components/layout/disclaimer";
import { Providers } from "@/components/layout/providers";
import { SiteHeader } from "@/components/layout/site-header";
import { AdminLink } from "@/features/admin/admin-link";
import { SessionButton } from "@/features/auth/session-button";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <Providers>
      <Disclaimer />
      <SiteHeader links={<AdminLink />}>
        <SessionButton />
      </SiteHeader>
      <main>{children}</main>
    </Providers>
  );
}
