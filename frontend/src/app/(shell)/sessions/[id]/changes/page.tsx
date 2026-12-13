import { redirect } from "next/navigation";

interface PageProps {
  params: Promise<{ id: string }>;
}

/** Refonte : la section ouvre directement son onglet par défaut. */
export default async function SectionIndexPage({ params }: PageProps) {
  const { id } = await params;
  redirect(`/sessions/${id}/changes/annotations`);
}
