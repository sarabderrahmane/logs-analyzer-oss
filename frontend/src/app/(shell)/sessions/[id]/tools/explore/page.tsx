
import { ExploreClientLoader } from "@/components/explore/ExploreClientLoader";


interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function ExplorePage({ params }: PageProps) {
  const { id } = await params;

  return (
    <div className="flex h-full flex-col gap-4 p-6">
      <header className="flex items-end justify-between gap-3">
        <div>
          <p className="mt-1 text-[12px] text-text-3">
            Composer une analyse : filtres, resultats virtualises et
            agregations live.
          </p>
        </div>
      </header>

      <ExploreClientLoader sessionId={id} />
    </div>
  );
}
