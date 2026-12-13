import { AlertsClient } from "@/components/alerts/AlertsClient";

export const dynamic = "force-dynamic";

/** Page Alertes — refonte fidèle au design Claude Design. */
export default function AlertsPage() {
  return (
    <div className="mx-auto w-full max-w-[1100px] px-[30px] py-[26px]">
      <AlertsClient />
    </div>
  );
}
