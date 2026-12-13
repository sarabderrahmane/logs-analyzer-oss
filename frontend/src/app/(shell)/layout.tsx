import type { ReactNode } from "react";

import { CommandPalette } from "@/components/dashboard/CommandPalette";
import { GlobalSidebar } from "@/components/dashboard/GlobalSidebar";
import { Tour } from "@/components/onboarding/Tour";
import { TelemetryConsentDialog } from "@/components/telemetry/TelemetryConsent";
import { SkipLink } from "@/components/ui";

export default function ShellLayout({ children }: { children: ReactNode }) {
  return (
    <div className="app">
      <SkipLink />
      <GlobalSidebar />
      {/* pt-14 compense le header mobile fixe de GlobalSidebar (phase 5.5). */}
      <main id="main-content" className="main pt-14 lg:pt-0" tabIndex={-1}>
        {children}
      </main>
      <CommandPalette />
      <Tour />
      <TelemetryConsentDialog />
    </div>
  );
}
