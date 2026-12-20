"use client";

import { Bot, Network } from "@/components/icons";
import { useRealtimeStore } from "@/lib/realtime/store";
import { cn } from "@/lib/utils";

/** Whole classes (Tailwind sees only literal names); no inline style: the CSP forbids it. */
const SIZES: Record<number, string> = {
  18: "size-[18px] text-[9px]",
  20: "size-5 text-[10px]",
  22: "size-[22px] text-[11px]",
  24: "size-6 text-xs",
  28: "size-7 text-sm",
  36: "size-9 text-base",
  52: "size-13 text-xl",
};

/**
 * An agent's mark: the first letter of its name in a circle; the Orchestrator gets an icon, an
 * agent nobody lists any more a plain robot. Decorative: the name is always shown next to it.
 */
export function AgentMark({
  name,
  orchestrator = false,
  size = 28,
  className,
}: {
  name?: string | null;
  orchestrator?: boolean;
  size?: number;
  className?: string;
}) {
  const letter = name?.trim().charAt(0).toLocaleUpperCase("ru");
  const Icon = orchestrator ? Network : letter ? null : Bot;
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-flex shrink-0 select-none items-center justify-center rounded-full bg-accent font-semibold leading-none text-accent-foreground",
        SIZES[size] ?? SIZES[28],
        className,
      )}
      data-agent-mark
    >
      {Icon ? <Icon className="size-[55%]" /> : letter}
    </span>
  );
}

/** The mark of an agent by its id (also for one the office no longer lists). */
export function AgentAvatar({ agentId, size = 28, className }: { agentId: string | null | undefined; size?: number; className?: string }) {
  const agent = useRealtimeStore((s) => (agentId ? s.agents[agentId] : undefined));
  return <AgentMark name={agent?.name} orchestrator={agent?.agent_type === "orchestrator"} size={size} className={className} />;
}
