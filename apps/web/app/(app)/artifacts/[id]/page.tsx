import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ArtifactViewer } from "@/features/artifacts/artifact-viewer";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.artifacts");
  return { title: t("title") };
}

/** One artifact, full screen; `?v=` opens that version (a chat answer's card links its own). */
export default async function ArtifactPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ v?: string }>;
}) {
  const { id } = await params;
  const { v } = await searchParams;
  const version = Number(v);
  return <ArtifactViewer key={id} id={id} initialVersion={Number.isInteger(version) && version > 0 ? version : undefined} />;
}
