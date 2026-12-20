import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { VideoEditor } from "@/features/videos/video-editor";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.videos");
  return { title: t("title") };
}

export default async function VideoPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Page width="wide">
      <VideoEditor key={id} projectId={id} />
    </Page>
  );
}
