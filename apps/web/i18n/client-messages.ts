import type messages from "@/messages/en.json";

export type Namespace = keyof typeof messages;

/**
 * Which message namespaces reach the browser. Every page gets the shell's; each part of the app
 * adds its own in its layout (RouteMessages), so a page does not ship the whole messages file.
 * client-messages.test.ts checks these lists against the namespaces the code uses.
 */
export const SHELL_NAMESPACES: readonly Namespace[] = [
  "auth", "chat", "common", "errorPage", "errors", "mascot", "memory", "nav", "notifications",
  "preferences", "projects", "realtime", "status", "work",
];

export const ROUTE_NAMESPACES = {
  approvals: ["approvals", "tools"],
  artifacts: ["artifacts", "chess", "pages"],
  chat: [
    "agents", "approvals", "artifacts", "chess", "ownerProfile", "pages", "personas", "schedules", "settings",
    "start", "tasks", "tools", "voice", "voiceMode", "workspaces",
  ],
  chess: ["chess", "pages"],
  office: ["agents", "animals", "approvals", "office", "pages", "tasks", "tools", "voice"],
  runs: [],
  schedules: ["pages", "planner", "schedules"],
  search: ["search", "voice"],
  settings: [
    "agents", "aiServices", "approvals", "audit", "backups", "costs", "episodes", "helpPrefs", "ide",
    "integrations", "outreach", "ownerProfile", "ownerSettings", "pages", "passkeys", "personas",
    "profile", "settings", "skills", "sleep", "system", "tasks", "tools", "voice", "voiceMode",
    "workspaces",
  ],
  tasks: [
    "agents", "approvals", "artifacts", "chess", "export", "pages", "schedules", "settings", "skills", "tasks",
    "tools", "voice", "voiceMode", "workspaces",
  ],
  videos: ["pages", "videos", "voice"],
  island: ["agents", "approvals", "island", "office", "tasks", "tools", "voice"],
  login: ["passkeys"],
  quick: ["approvals", "chess", "quick", "tools"],
} satisfies Record<string, readonly Namespace[]>;

export type Route = keyof typeof ROUTE_NAMESPACES;

export function pickNamespaces<T extends Record<string, unknown>>(all: T, namespaces: readonly string[]): Partial<T> {
  return Object.fromEntries(namespaces.filter((ns) => ns in all).map((ns) => [ns, all[ns]])) as Partial<T>;
}
