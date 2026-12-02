/**
 * Office sandbox: the real Pixel Office scene fed with made-up agents whose statuses change on
 * a timer, without the backend. `npm run office:sandbox -w @moloko/web`, then open the URL it
 * prints. ?seed=N picks the cast, ?hour=H the time of day, ?still=1 keeps statuses fixed.
 */
import { ANIMALS } from "@/features/agents/agent-looks";
import { OfficeBus, type AgentHud, type OfficeAgent } from "@/features/office/engine/bus";
import { createOfficeGame } from "@/features/office/engine/createGame";

const params = new URLSearchParams(location.search);
const STATUSES = ["idle", "idle", "idle", "planning", "working", "working", "waiting", "reviewing", "completed", "failed", "paused"];
const NAMES = ["Кодер", "Исследователь", "Редактор", "Тестировщик", "Дизайнер", "Аналитик", "Архитектор", "Отладчик", "Переводчик", "Юрист"];

let seed = Number(params.get("seed") ?? 1);
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

const bus = new OfficeBus();
const agents: OfficeAgent[] = [
  { id: "cow", name: "Оркестратор", status: "working", kind: "orchestrator" },
  ...NAMES.map((name, i) => ({
    id: `a${i}`,
    name,
    status: STATUSES[i % STATUSES.length]!,
    kind: "autonomous" as const,
    animal: ANIMALS[(i * 3) % ANIMALS.length],
  })),
];

function huds(): Record<string, AgentHud> {
  const out: Record<string, AgentHud> = {};
  for (const a of agents) {
    if (!["planning", "working", "waiting", "reviewing", "paused"].includes(a.status)) continue;
    const percent = Math.round(rnd() * 100);
    out[a.id] = {
      percent,
      tag: a.status === "waiting" ? "ждёт одобрения" : `${percent}%`,
      activity: a.status === "working" ? "запускает тесты" : null,
      task: "Починить вход по ключу",
      tone: a.status === "waiting" ? "approval" : a.status === "paused" ? "paused" : "work",
    };
  }
  return out;
}

function push() {
  bus.emit("agents", [...agents]);
  bus.emit("hud", huds());
  const counts = agents.reduce<Record<string, number>>((m, a) => ((m[a.status] = (m[a.status] ?? 0) + 1), m), {});
  document.getElementById("info")!.textContent = Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(" · ");
}

function cycle() {
  for (const a of agents.slice(1)) if (rnd() < 0.35) a.status = STATUSES[Math.floor(rnd() * STATUSES.length)]!;
  agents[0]!.status = agents.some((a) => a.status === "working") ? "working" : "idle";
  push();
}

function env(hour: number) {
  bus.emit("env", { hour, locale: "ru", season: null, attention: agents.some((a) => a.status === "waiting") });
}

bus.on("ready", () => {
  env(Number(params.get("hour") ?? 11));
  push();
  if (!params.get("still")) setInterval(cycle, 9000);
});
createOfficeGame(document.getElementById("office")!, bus, { zoom: null });

document.getElementById("cycle")!.addEventListener("click", cycle);
for (const b of document.querySelectorAll<HTMLButtonElement>("[data-hour]")) b.addEventListener("click", () => env(Number(b.dataset.hour)));
(window as unknown as { officeBus: OfficeBus }).officeBus = bus;
