import {
  AppWindow,
  BookUser,
  Bot,
  CalendarDays,
  ChessKnight,
  Clapperboard,
  Folders,
  ListChecks,
  MessageSquare,
  Search,
  Settings,
  ShieldAlert,
  type IconComponent,
} from "@/components/icons";

type LabelKey =
  | "chats"
  | "projects"
  | "tasks"
  | "approvals"
  | "memory"
  | "agents"
  | "schedules"
  | "videos"
  | "chess"
  | "artifacts"
  | "search"
  | "settings";

export interface NavItem {
  href: string;
  /** `nav.<labelKey>` is the name, `nav.hints.<labelKey>` a one-line "what is this". */
  labelKey: LabelKey;
  icon: IconComponent;
}

export const SEARCH: NavItem = { href: "/search", labelKey: "search", icon: Search };
export const SCHEDULES: NavItem = { href: "/schedules", labelKey: "schedules", icon: CalendarDays };
export const SETTINGS: NavItem = { href: "/settings", labelKey: "settings", icon: Settings };
export const APPROVALS: NavItem = { href: "/approvals", labelKey: "approvals", icon: ShieldAlert };

/**
 * The places of the left bar, under «Новый чат», in the owner's order (2026-12-20: «настройки,
 * чаты, проекты и т.д. будут в левом баре»); «Настройки» sits apart at the bottom. On the phone
 * the same list is the drawer behind the menu button.
 */
export const PLACES: NavItem[] = [
  { href: "/chats", labelKey: "chats", icon: MessageSquare },
  { href: "/projects", labelKey: "projects", icon: Folders },
  { href: "/tasks", labelKey: "tasks", icon: ListChecks },
  APPROVALS,
  { href: "/memory", labelKey: "memory", icon: BookUser },
  { href: "/agents", labelKey: "agents", icon: Bot },
  SCHEDULES,
  { href: "/videos", labelKey: "videos", icon: Clapperboard },
  { href: "/chess", labelKey: "chess", icon: ChessKnight },
  { href: "/artifacts", labelKey: "artifacts", icon: AppWindow },
];

/** The phone's bottom bar besides «Новый чат» (owner, 2026-12-20). */
export const PHONE_TABS: NavItem[] = [SCHEDULES, SEARCH];

export function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}
