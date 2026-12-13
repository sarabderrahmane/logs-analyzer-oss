import { ReplayTourButton } from "@/components/onboarding/ReplayTourButton";
import { PerformanceDiagnostics } from "@/components/performance/PerformanceDiagnostics";
import { ProfileCard } from "@/components/settings/ProfileCard";
import { ApiKeyTable } from "@/components/settings/ApiKeyTable";
import { TelemetrySettings } from "@/components/telemetry/TelemetrySettings";

export const dynamic = "force-dynamic";

/** Page Réglages — refonte fidèle au design Claude Design. */
export default function SettingsPage() {
  return (
    <div className="mx-auto w-full max-w-[820px] px-[30px] py-[26px]">
      <h1 className="m-0 mb-[18px] text-[20px] font-bold tracking-[-0.02em] text-text">
        Réglages
      </h1>

      <div className="mb-3.5 rounded-[10px] border border-line bg-bg-2 p-[18px]">
        <div className="mb-3 text-[13px] font-bold text-text">Profil</div>
        <ProfileCard />
      </div>

      <div className="mb-3.5 rounded-[10px] border border-line bg-bg-2 p-[18px]">
        <ApiKeyTable />
      </div>

      <div className="mb-3.5 rounded-[10px] border border-line bg-bg-2 p-[18px]">
        <div className="mb-3 text-[13px] font-bold text-text">
          Tour de prise en main
        </div>
        <p className="mb-2 mt-0 text-[12px] text-text-3">
          Tour interactif en 8 étapes — le skip persiste localement.
        </p>
        <ReplayTourButton />
      </div>

      <div className="mb-3.5 rounded-[10px] border border-line bg-bg-2 p-[18px]">
        <div className="mb-3 text-[13px] font-bold text-text">
          Télémétrie anonyme (opt-in)
        </div>
        <p className="mb-3 mt-0 text-[12px] text-text-3">
          Aide les mainteneurs OSS en partageant des données d&apos;usage
          anonymes. Aucun identifiant utilisateur, aucune URL ni log
          n&apos;est envoyé. Révocable à tout moment.
        </p>
        <TelemetrySettings />
      </div>

      <div className="rounded-[10px] border border-line bg-bg-2 p-[18px]">
        <div className="mb-3 text-[13px] font-bold text-text">
          Diagnostics locaux
        </div>
        <p className="mb-3 mt-0 text-[12px] text-text-3">
          Mesures locales de navigation, paint, requêtes API et longues
          tâches main thread — rien n&apos;est envoyé.
        </p>
        <PerformanceDiagnostics />
      </div>
    </div>
  );
}
