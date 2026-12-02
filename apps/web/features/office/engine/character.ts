/** One person (or the cow) in the office: its sprite, what is drawn around it and where it goes. */
import type * as Phaser from "phaser";

import type { Behavior, CowBehavior } from "./behavior";
import type { AgentHud, OfficeAgent } from "./bus";
import type { Activity } from "./life";
import type { Spot } from "./map";
import type { Cell } from "./pathfinding";

export type TagStyle = "plain" | "focus" | "approval";

/** colours of the caption over an agent's progress bar, by style */
export const TAG_STYLES: Record<TagStyle, { background: string; color: string }> = {
  plain: { background: "rgba(16,20,43,0.86)", color: "#f5ecd6" },
  focus: { background: "#f5ecd6", color: "#10142b" },
  approval: { background: "#f0b43c", color: "#10142b" },
};

export interface Character {
  agent: OfficeAgent;
  sprite: Phaser.GameObjects.Sprite;
  shadow: Phaser.GameObjects.Image;
  badge: Phaser.GameObjects.Image;
  label: Phaser.GameObjects.Text;
  cell: Cell;
  path: Cell[];
  target: Spot | null;
  behavior: Behavior;
  leaving: boolean;
  desk: number | null;
  /** the Orchestrator = the cow */
  cow: CowBehavior | null;
  bubble: Phaser.GameObjects.Image | null;
  pet: Phaser.GameObjects.Image | null;
  patrol: { index: number; timer: Phaser.Time.TimerEvent | null } | null;
  clicks: number[];
  mooUntil: number;
  hovered: boolean;
  /** progress over the head (from React; null = nothing to show) */
  hud: AgentHud | null;
  hudKey: string;
  bar: Phaser.GameObjects.Image;
  /** the filled part of the bar, or the running "busy" stripes when progress is unknown */
  fill: Phaser.GameObjects.Sprite;
  /** caption over the bar ("42%", "шаг 3", "ждёт одобрения" + what it does when focused) */
  tag: Phaser.GameObjects.Text;
  tagStyle: TagStyle | null;
  /** the caption sits under the name tag (no room above, e.g. at the task board) */
  tagBelow: boolean;
  /** its sprite sheet (the agent's animal) */
  texture: string;
  /** free between tasks: what it is doing (life.ts), and when it does the next thing */
  activity: Activity | null;
  life: Phaser.Time.TimerEvent | null;
  /** walking back with a coffee, then sipping it at the desk */
  carrying: boolean;
  /** the colleague it chats with */
  partner: string | null;
  /** "…" over the head while chatting */
  talk: Phaser.GameObjects.Image | null;
  /** the way it walks: towards the viewer, away, or sideways (flipped for left) */
  dir: "down" | "up" | "side";
  /** it has already cheered for the task it just finished */
  cheered: boolean;
}
