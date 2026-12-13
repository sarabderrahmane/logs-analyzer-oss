import Link from "next/link";

import { ApiKeyTable } from "@/components/settings/ApiKeyTable";
import { Button, Eyebrow, SectionCard } from "@/components/ui";

export const dynamic = "force-dynamic";

export default function ApiKeysPage() {
  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Eyebrow>Settings · API keys</Eyebrow>
          <h1 className="m-0 text-[20px] font-bold tracking-tight text-text">
            Clés API
          </h1>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            Génération copy-once : la clé n'est jamais réaffichée. Révoquez
            si compromission.
          </p>
        </div>
        <Button asChild variant="subtle" size="sm">
          <Link href="/settings">← Settings</Link>
        </Button>
      </header>

      <SectionCard
        eyebrow="Sécurité"
        title="Bearer tokens — scopes read/write/admin"
      >
        <ApiKeyTable />
      </SectionCard>
    </div>
  );
}
