"use client";

import { useTranslations } from "next-intl";
import type { ComponentProps } from "react";
import type { ExtraProps } from "react-markdown";

import { AlertTriangle, Info, Lightbulb, OctagonAlert, type IconComponent } from "@/components/icons";

import { isCallout, type CalloutKind, type Stat } from "./widgets";

const ICONS: Record<CalloutKind, IconComponent> = {
  note: Info,
  tip: Lightbulb,
  warning: AlertTriangle,
  caution: OctagonAlert,
};

/** A blockquote; a coloured callout box when remarkCallouts marked it (widgets.ts). */
export function Blockquote({ node, children }: ComponentProps<"blockquote"> & ExtraProps) {
  const t = useTranslations("chat.widgets");
  const kind = (node?.properties as { dataCallout?: unknown } | undefined)?.dataCallout;
  if (!isCallout(kind)) return <blockquote>{children}</blockquote>;
  const Icon = ICONS[kind];
  return (
    <aside className="callout" data-callout={kind} data-testid="callout">
      <p className="callout-title">
        <Icon className="size-4 shrink-0" />
        {t(`callout.${kind}`)}
      </p>
      {children}
    </aside>
  );
}

/** A ```stats block: a wrapping row of number cards. */
export function StatsBlock({ stats }: { stats: Stat[] }) {
  return (
    <div className="stats-row" data-testid="stats">
      {stats.map((s, i) => (
        <div key={i} className="stat-tile" data-testid="stat-tile">
          <p className="stat-value">{s.value}</p>
          <p className="stat-label">{s.label}</p>
        </div>
      ))}
    </div>
  );
}
