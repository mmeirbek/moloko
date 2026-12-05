"use client";

import { ComposerPrimitive, ThreadPrimitive, useAui, useAuiState } from "@assistant-ui/react";
import { useTranslations } from "next-intl";
import { useState, useSyncExternalStore, type ClipboardEvent, type ReactNode } from "react";

import { ArrowUp, AudioLines, Network, Paperclip, Plus, Square } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { AgentAvatar, AvatarArt } from "@/features/agents/agent-avatar";
import { BOSS_LOOK } from "@/features/agents/agent-looks";
import { MicButton, type VoiceMessage } from "@/features/voice/mic-button";
import { cn } from "@/lib/utils";

import { mentionSuggestions, parseAgentMention } from "./agent-mention";
import { useMentionAgents } from "./use-agent-task";

/** Voice input appends the spoken text to what is already typed, or is sent as a voice message. */
function ComposerMic({ disabled, onVoice }: { disabled?: boolean; onVoice?: (voice: VoiceMessage) => Promise<void> }) {
  const aui = useAui();
  return (
    <MicButton
      disabled={disabled}
      onVoice={onVoice}
      onText={(text) => {
        const composer = aui.composer();
        const current = composer.getState().text;
        composer.setText(current ? `${current.trimEnd()} ${text}` : text);
      }}
    />
  );
}

/** Send; during an answer it appears once something is typed (the message waits in line). */
function SendButton({ voice, label }: { voice: boolean; label?: string }) {
  const t = useTranslations("chat");
  const running = useAuiState((s) => s.thread.isRunning);
  const empty = useAuiState((s) => s.composer.isEmpty);
  if (running && empty) return null;
  const name = label ?? (running ? t("sendQueued") : t("send"));
  return (
    <ComposerPrimitive.Send asChild>
      <Button
        size="icon"
        aria-label={name}
        title={label ?? (running ? t("sendQueued") : undefined)}
        // Phones: a round button; with nothing typed the voice button stands in its place.
        className={cn("shrink-0 max-sm:rounded-full", voice && empty && "max-sm:hidden")}
      >
        <ArrowUp />
      </Button>
    </ComposerPrimitive.Send>
  );
}

/** The agent's face; the Orchestrator's aliases show its crowned cow. */
function MentionFace({ agent, size }: { agent: { id: string; orchestrator?: boolean }; size: number }) {
  return agent.orchestrator ? <AvatarArt look={BOSS_LOOK} size={size} /> : <AgentAvatar agentId={agent.id} size={size} />;
}

/** While «@…» is typed: the agents to pick; once one is named, whose task it becomes. */
function AgentMentions() {
  const t = useTranslations("chat");
  const aui = useAui();
  const text = useAuiState((s) => s.composer.text);
  const agents = useMentionAgents();
  const named = parseAgentMention(text, agents);
  const options = mentionSuggestions(text, agents);
  if (named) {
    return (
      <p className="flex items-center gap-1.5 px-4 pt-3 text-xs text-sky" role="status" data-testid="mention-target">
        <MentionFace agent={named.agent} size={18} /> {t("mention.target", { name: named.agent.name })}
      </p>
    );
  }
  if (options.length === 0) return null;
  return (
    <ul className="flex flex-wrap gap-1 px-3 pt-3" aria-label={t("mention.pick")}>
      {options.map((agent) => (
        <li key={agent.id}>
          <button
            type="button"
            onClick={() => aui.composer().setText(`@${agent.name} `)}
            className="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs hover:bg-accent"
          >
            <MentionFace agent={agent} size={18} /> {agent.name}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** "Hand to agents": the message goes to the Orchestrator instead of one model. */
function AgentsSwitch({
  on,
  onChange,
  disabled,
  labelled,
  className,
}: {
  on: boolean;
  onChange: (on: boolean) => void;
  disabled?: boolean;
  /** Show the words on every screen (the phone's «+» menu). */
  labelled?: boolean;
  className?: string;
}) {
  const t = useTranslations("chat");
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={t("agentsMode")}
      title={t("agentsModeHint")}
      disabled={disabled}
      onClick={() => onChange(!on)}
      className={cn(
        "relative hit-area inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50",
        on
          ? "border-sky/60 bg-sky/15 text-sky"
          : "border-transparent text-muted-foreground hover:bg-accent hover:text-foreground",
        className,
      )}
    >
      <Network className="size-4" aria-hidden />
      <span className={cn("hidden sm:inline", labelled && "inline")}>{t("agentsMode")}</span>
    </button>
  );
}

const PHONE = "(max-width: 639.98px)";
const onPhoneChange = (cb: () => void) => {
  const query = window.matchMedia?.(PHONE);
  query?.addEventListener("change", cb);
  return () => query?.removeEventListener("change", cb);
};
/** A phone-width screen (the one-line composer). Only the placeholder depends on it; the layout is CSS. */
function useNarrow() {
  return useSyncExternalStore(onPhoneChange, () => window.matchMedia?.(PHONE).matches ?? false, () => false);
}

/** Phones, with nothing typed: the round voice-mode button (ChatGPT's), moloko's main colour. */
function VoiceModeButton({ onClick, disabled }: { onClick: () => void; disabled?: boolean }) {
  const tv = useTranslations("voiceMode");
  const running = useAuiState((s) => s.thread.isRunning);
  const empty = useAuiState((s) => s.composer.isEmpty);
  if (!empty || running) return null;
  return (
    <Button
      type="button"
      size="icon"
      disabled={disabled}
      aria-label={tv("open")}
      title={tv("openHint")}
      onClick={onClick}
      className="shrink-0 rounded-full sm:hidden [&_svg]:size-5"
      data-testid="voice-mode-open"
    >
      <AudioLines />
    </Button>
  );
}

/**
 * Phones: «+» on the left of the one-line composer opens a small sheet with what no longer fits
 * in the line — files, «hand to agents», the model (and in an open chat its role and memory).
 */
function PlusMenu({
  agents,
  onAgentsChange,
  onAttach,
  model,
  disabled,
}: {
  agents: boolean;
  onAgentsChange?: (on: boolean) => void;
  onAttach?: () => void;
  /** The sheet's own rows (labelled role, model, memory), or the toolbar's pickers as they are. */
  model?: ReactNode;
  disabled?: boolean;
}) {
  const t = useTranslations("chat");
  const [open, setOpen] = useState(false);
  // Nothing to put in the menu (a task's box without files): no «+».
  if (!onAttach && !onAgentsChange && !model) return null;
  return (
    <>
      <Button
        type="button"
        size="icon"
        variant="ghost"
        disabled={disabled}
        aria-label={t("more")}
        aria-haspopup="dialog"
        aria-expanded={open}
        title={t("more")}
        onClick={() => setOpen(true)}
        className={cn("shrink-0 rounded-full text-muted-foreground sm:hidden [&_svg]:size-5", agents && "text-sky")}
        data-testid="composer-plus"
      >
        <Plus />
      </Button>
      <Dialog open={open} onClose={() => setOpen(false)} variant="sheet" labelledBy="composer-menu-title" data-testid="composer-menu">
        <div className="flex flex-col gap-1 px-3 pt-2 pb-4">
          <span aria-hidden className="mx-auto mb-2 h-1 w-10 rounded-full bg-border" />
          <h2 id="composer-menu-title" className="sr-only">
            {t("more")}
          </h2>
          {onAttach && (
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                onAttach();
              }}
              className="flex min-h-12 items-center gap-3 rounded-lg px-3 text-left text-sm hover:bg-accent focus-visible:bg-accent focus-visible:outline-none"
            >
              <Paperclip className="size-5 text-muted-foreground" aria-hidden />
              {t("attachShort")}
            </button>
          )}
          {onAgentsChange && (
            <AgentsSwitch on={agents} onChange={onAgentsChange} disabled={disabled} labelled className={cn("h-12 justify-start gap-3 rounded-lg px-3 text-sm [&_svg]:size-5", !agents && "text-foreground")} />
          )}
          {agents && <p className="px-3 pb-1 text-xs text-muted-foreground">{t("agentsModeHint")}</p>}
          {model && <div className="flex flex-col gap-2 border-t px-3 pt-3">{model}</div>}
        </div>
      </Dialog>
    </>
  );
}

/**
 * The message box, the same in a new and an open chat and in a task (there without the agents
 * switch and the model: its text goes to the agent, its «stop» cancels the task).
 * Desktop: text on top, then one toolbar — files and the agents switch on the left; model, voice
 * and send on the right. Phones (owner's reference: ChatGPT on iPhone): one line at the bottom —
 * «+» (files, agents, model), the text, dictation and the round voice-mode button, which turns
 * into «send» once something is typed.
 */
export function Composer({
  disabled,
  agents,
  onAgentsChange,
  attach,
  onAttach,
  chips,
  model,
  menu,
  onPaste,
  onVoice,
  onVoiceMode,
  placeholder,
  placeholderShort,
  sendLabel,
  stopLabel,
  mentions = true,
  className,
}: {
  disabled?: boolean;
  agents: boolean;
  /** The «hand to agents» switch; none = no switch (a task's box). */
  onAgentsChange?: (on: boolean) => void;
  /** The attach button (none in agents mode). */
  attach?: ReactNode;
  /** Opens the file chooser (the phone's «+» menu). */
  onAttach?: () => void;
  /** Files waiting to be sent with the message. */
  chips?: ReactNode;
  /** The model picker. */
  model?: ReactNode;
  /** Phones: the «+» sheet's rows for what `model` holds on a wide screen (see `MenuRow`). */
  menu?: ReactNode;
  /** A paste with files in it (screenshots, copied files) attaches them. */
  onPaste?: (e: ClipboardEvent) => void;
  /** Send a recording at once as a voice message (its text plus the audio file). */
  onVoice?: (voice: VoiceMessage) => Promise<void>;
  /** Open the hands-free voice conversation (called inside the tap: iOS unlocks sound there). */
  onVoiceMode?: () => void;
  /** A task's box says what its text does (a note to the agent, a reply, …). */
  placeholder?: string;
  /** …and in a word or two on a phone's one-line box. */
  placeholderShort?: string;
  sendLabel?: string;
  stopLabel?: string;
  /** «@Агент …» suggestions (not in a task: its text goes to its own agent). */
  mentions?: boolean;
  className?: string;
}) {
  const t = useTranslations("chat");
  const tv = useTranslations("voiceMode");
  const narrow = useNarrow();
  return (
    <div className={cn("flex flex-col gap-1.5", className)} data-composer>
      <ComposerPrimitive.Root
        onPaste={onPaste}
        className={cn(
          "group/composer flex flex-col bg-card transition-colors focus-within:ring-2 focus-within:ring-ring/40 pixel-frame max-sm:rounded-[1.625rem]",
          agents && "border-sky/60 max-sm:[--frame-color:var(--color-sky)]",
        )}
      >
        {chips}
        {mentions && <AgentMentions />}
        <div className="flex flex-col max-sm:flex-row max-sm:items-end max-sm:gap-0.5 max-sm:p-1.5">
          <span className="contents group-has-data-[testid=mic-recording]/composer:hidden">
            <PlusMenu agents={agents} onAgentsChange={onAgentsChange} onAttach={onAttach} model={menu ?? model} disabled={disabled} />
          </span>
          <ComposerPrimitive.Input
            rows={1}
            autoFocus
            disabled={disabled}
            placeholder={(narrow ? placeholderShort : placeholder) ?? (agents ? t("placeholderAgents") : t("placeholder"))}
            // The «@agent» tip lives here and under the box, not in a placeholder too long for a phone.
            title={mentions && !agents && !placeholder ? t("mentionTip") : undefined}
            className="max-h-60 min-h-14 w-full resize-none bg-transparent px-4 pt-4 pb-1 text-base outline-none placeholder:text-muted-foreground max-sm:max-h-36 max-sm:min-h-9 max-sm:min-w-0 max-sm:flex-1 max-sm:px-1.5 max-sm:py-1.5 max-sm:leading-6 group-has-data-[testid=mic-recording]/composer:max-sm:hidden"
          />
          <div className="flex flex-wrap items-center gap-1 px-2 pb-2 max-sm:shrink-0 max-sm:flex-nowrap max-sm:p-0">
            {/* Phones: these live in the «+» menu (the file input stays here, mounted). */}
            {attach && <span className="contents max-sm:[&>button]:hidden">{attach}</span>}
            {onAgentsChange && <AgentsSwitch on={agents} onChange={onAgentsChange} disabled={disabled} className="max-sm:hidden" />}
            <div className="min-w-0 flex-1 max-sm:hidden" />
            {model && <div className="flex min-w-0 items-center gap-1 max-sm:hidden">{model}</div>}
            {onVoiceMode && (
              <Button
                type="button"
                size="icon"
                variant="ghost"
                disabled={disabled}
                aria-label={tv("open")}
                title={tv("openHint")}
                onClick={onVoiceMode}
                className="max-sm:hidden"
                data-testid="voice-mode-open-desktop"
              >
                <AudioLines />
              </Button>
            )}
            <ComposerMic disabled={disabled} onVoice={onVoice} />
            <ThreadPrimitive.If running>
              <ComposerPrimitive.Cancel asChild>
                <Button size="icon" variant="outline" aria-label={stopLabel ?? t("stop")} title={stopLabel} className="shrink-0 max-sm:rounded-full">
                  <Square />
                </Button>
              </ComposerPrimitive.Cancel>
            </ThreadPrimitive.If>
            {onVoiceMode && <VoiceModeButton onClick={onVoiceMode} disabled={disabled} />}
            {/* While an answer is written a typed message goes in line (answered right after). */}
            <SendButton voice={Boolean(onVoiceMode)} label={sendLabel} />
          </div>
        </div>
      </ComposerPrimitive.Root>
      {agents && <p className="px-4 text-xs text-muted-foreground max-sm:hidden">{t("agentsModeHint")}</p>}
    </div>
  );
}

/** A labelled row of the phone's «+» sheet: «Роль», «Модель», … with its control under it. */
export function MenuRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
      {label}
      {children}
    </label>
  );
}
