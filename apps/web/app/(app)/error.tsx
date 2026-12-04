"use client";

import { ErrorView } from "@/features/shell/error-view";

/** A page inside the app crashed: the shell stays, the page says so instead of going blank. */
export default function AppError({ retry }: { error: unknown; retry: () => void }) {
  return <ErrorView kind="error" retry={retry} />;
}
