import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { QuickShell } from "@/features/quick/quick-shell";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("quick");
  return { title: t("title") };
}

/** A quick question, its answer and the approvals waiting — for the desktop window (apps/desktop);
 *  also works in a browser. Signed-out visitors go to /login?next=/quick. */
export default function QuickPage() {
  return <QuickShell />;
}
