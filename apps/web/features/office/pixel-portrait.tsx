import { cn } from "@/lib/utils";

import { sheetUrl, variantOf } from "./model/look";

/** An agent's face from its office character (the head of the front-facing standing frame). */
export function PixelPortrait({ agentId, size = 32, className }: { agentId: string; size?: number; className?: string }) {
  const k = size / 16;
  return (
    <span
      aria-hidden
      className={cn("inline-block shrink-0 rounded-md bg-muted [image-rendering:pixelated]", className)}
      style={{
        width: size,
        height: size,
        backgroundImage: `url(${sheetUrl(variantOf(agentId))})`,
        backgroundSize: `${128 * k}px ${96 * k}px`,
        backgroundPosition: `${-16 * k}px ${-5 * k}px`,
        backgroundRepeat: "no-repeat",
      }}
    />
  );
}
