import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ErrorView } from "@/features/shell/error-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("errorPage");
  return { title: t("notFound.title") };
}

export default function NotFound() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-background p-4">
      <ErrorView kind="notFound" />
    </main>
  );
}
