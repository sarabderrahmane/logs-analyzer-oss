
import { SpoofRadarClientLoader } from "@/components/spoof/SpoofRadarClientLoader";
import { SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function SpoofRadarPage({ params }: PageProps) {
  const { id } = await params;
  return (
    <div className="content flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="mt-1 max-w-prose text-[12px] text-text-3">
            IPs qui pretendent etre un bot officiel, mais dont le reverse DNS
            et la plage IP ne sont pas verifies.
          </p>
        </div>
      </header>

      <SectionCard
        eyebrow="Sécurité"
        title="Spoof Radar - timeline + top IPs + export blocklist"
      >
        <SpoofRadarClientLoader sessionId={id} />
      </SectionCard>
    </div>
  );
}
