import Link from "next/link";

import { ProjectsClient } from "@/components/projects/ProjectsClient";

export const dynamic = "force-dynamic";

/** Page Projets — refonte fidèle au design Claude Design. */
export default function ProjectsPage() {
  return (
    <div className="mx-auto w-full max-w-[1100px] px-[30px] py-[26px]">
      <div className="mb-[18px] flex items-end justify-between gap-4">
        <div>
          <h1 className="m-0 text-[20px] font-bold tracking-[-0.02em] text-text">
            Projets
          </h1>
          <div className="mt-1 text-[12.5px] text-text-3">
            Un projet regroupe les sessions, segments et intégrations d&apos;un
            site.
          </div>
        </div>
        <Link
          href="/projects/new"
          className="whitespace-nowrap rounded-[7px] bg-blue px-[13px] py-[7px] text-[12.5px] font-semibold text-white no-underline transition hover:brightness-110"
        >
          + Nouveau projet
        </Link>
      </div>
      <ProjectsClient />
    </div>
  );
}
