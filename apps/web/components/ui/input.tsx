// Adapted from shadcn/ui (MIT) — see THIRD_PARTY_NOTICES.md.
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return (
    <input
      className={cn(
        "field flex h-9 w-full px-3 text-sm",
        className,
      )}
      {...props}
    />
  );
}
