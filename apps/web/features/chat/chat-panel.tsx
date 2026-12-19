"use client";

import type { ConversationOut, MessageOut, ModelOut, PersonaOut } from "@moloko/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import type { ReactNode } from "react";

import { Network } from "@/components/icons";
import { TaskPanel } from "@/features/tasks/task-sidebar";
import { getRunTree, runKeys } from "@/lib/api/runs";
import { useRealtimeStore } from "@/lib/realtime/store";
import { taskHref } from "@/lib/routes";

import { usedSummary } from "./memory-used";
import { modelLabel } from "./model-picker";

function Section({ title, children, testId }: { title: string; children: ReactNode; testId?: string }) {
  return (
    <section className="flex flex-col gap-1.5 border-b px-3 py-3 last:border-b-0" data-testid={testId}>
      <h3 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{title}</h3>
      {children}
    </section>
  );
}

/** The latest work handed to the agents from this chat: its task's panel. */
function RunPanel({ runId }: { runId: string }) {
  const t = useTranslations("chat.panel");
  const tree = useQuery({ queryKey: runKeys.tree(runId), queryFn: ({ signal }) => getRunTree(runId, signal) });
  const live = useRealtimeStore((s) => (tree.data ? s.tasks[tree.data.task.id] : undefined));
  const task = live ?? tree.data?.task;
  if (!task || !tree.data) return null;
  return (
    <div className="flex flex-col gap-1.5">
      <Link href={taskHref(task)} className="inline-flex items-center gap-1.5 px-1 text-xs text-muted-foreground underline-offset-2 hover:underline">
        <Network className="size-3.5" aria-hidden /> {t("agentsTask")}
      </Link>
      <TaskPanel task={task} run={tree.data.run} subtasks={tree.data.subtasks} />
    </div>
  );
}

/**
 * The chat's right panel. With work handed to the agents: that task (its state, model,
 * approvals, changes, cost). Always: who answers here (role, model), whether the chat teaches
 * moloko's memory, and what the chat has cost. Changing them stays in the message box.
 */
export function ChatPanel({
  chat,
  messages,
  persona,
  model,
  project,
}: {
  chat: ConversationOut | undefined;
  messages: MessageOut[];
  persona: PersonaOut | undefined;
  model: ModelOut | undefined;
  /** The chat's project (#128 fills this slot). */
  project?: ReactNode;
}) {
  const t = useTranslations("chat.panel");
  const tUsed = useTranslations("chat.used.parts");
  const format = useFormatter();
  const runId = [...messages].reverse().find((m) => m.role === "user" && m.agent_run_id)?.agent_run_id;
  const answers = messages.filter((m) => m.role === "assistant");
  const tokens = answers.reduce((n, m) => n + (m.input_tokens ?? 0) + (m.output_tokens ?? 0), 0);
  const cost = answers.reduce((n, m) => n + Number(m.cost_usd ?? 0), 0);
  // What moloko's memory gave the latest answer that used any («3 факта · профиль»).
  const lastUsed = [...answers].reverse().map((m) => usedSummary(m.memory_used)).find((parts) => parts.length > 0) ?? [];
  const models = [...new Set(answers.map((m) => m.model).filter((x): x is string => Boolean(x) && x !== "orchestrator"))];
  return (
    <div className="flex flex-col gap-3">
      {runId && <RunPanel runId={runId} />}
      <div className="flex flex-col rounded-2xl bg-surface text-sm pixel-frame" data-testid="chat-info">
        <Section title={t("who")}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
            <dt className="text-muted-foreground">{t("role")}</dt>
            <dd>{persona ? `${persona.emoji ? `${persona.emoji} ` : ""}${persona.name}` : t("roleDefault")}</dd>
            <dt className="text-muted-foreground">{t("model")}</dt>
            <dd className="break-words">{model ? modelLabel(model) : "—"}</dd>
            {models.length > 0 && (
              <>
                <dt className="text-muted-foreground">{t("answered")}</dt>
                <dd className="break-all">{models.join(", ")}</dd>
              </>
            )}
          </dl>
        </Section>
        {project && <Section title={t("project")}>{project}</Section>}
        <Section title={t("memory")}>
          <p className="text-xs">{chat?.learn_memory === false ? t("learnOff") : t("learnOn")}</p>
          {lastUsed.length > 0 && (
            <p className="text-xs text-muted-foreground" data-testid="chat-memory-used">
              {t("memoryUsed", { parts: lastUsed.map((p) => (p.kind === "profile" ? tUsed("profile") : tUsed(p.kind, { count: p.count }))).join(", ") })}
            </p>
          )}
          {chat?.summary_updated_at && <p className="text-xs text-muted-foreground">{t("summarized", { count: chat.summary_messages ?? 0 })}</p>}
        </Section>
        <Section title={t("spend")}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
            <dt className="text-muted-foreground">{t("messages")}</dt>
            <dd>{format.number(messages.length)}</dd>
            <dt className="text-muted-foreground">{t("tokens")}</dt>
            <dd>{format.number(tokens)}</dd>
            <dt className="text-muted-foreground">{t("cost")}</dt>
            <dd data-testid="chat-cost">${format.number(cost, { maximumFractionDigits: 4 })}</dd>
          </dl>
        </Section>
      </div>
    </div>
  );
}
