import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Page } from "@/components/layout/page";
import { GameReview } from "@/features/chess/game-review";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("pages.chess");
  return { title: t("game") };
}

export default async function ChessGamePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Page className="max-w-5xl">
      <GameReview key={id} gameId={id} />
    </Page>
  );
}
