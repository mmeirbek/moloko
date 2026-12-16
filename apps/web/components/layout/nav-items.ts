import { AppWindow, Building2, CalendarDays, ChessKnight, Clapperboard, Search, Settings, type IconComponent } from "@/components/icons";

type LabelKey =
  | "chat"
  | "agentOffice"
  | "tasks"
  | "schedules"
  | "videos"
  | "artifacts"
  | "chess"
  | "approvals"
  | "search"
  | "integrations"
  | "settings";

export interface NavItem {
  href: string;
  /** `nav.<labelKey>` is the name, `nav.hints.<labelKey>` a one-line "what is this". */
  labelKey: LabelKey;
  /** Shorter label for the phone tab bar, where space is tight. */
  shortLabelKey?: "agentOfficeShort";
  /** Name on a tile of the phone's «Работа» sheet. */
  tileLabelKey?: "officeShort";
  /** Highlighted on every page under this path, not only on `href`. */
  match?: string;
  icon: IconComponent;
}

const VIDEOS: NavItem = { href: "/videos", labelKey: "videos", icon: Clapperboard };
const CHESS: NavItem = { href: "/chess", labelKey: "chess", icon: ChessKnight };
const AGENT_OFFICE: NavItem = {
  href: "/office/agents",
  labelKey: "agentOffice",
  shortLabelKey: "agentOfficeShort",
  tileLabelKey: "officeShort",
  match: "/office",
  icon: Building2,
};
const ARTIFACTS: NavItem = { href: "/artifacts", labelKey: "artifacts", icon: AppWindow };
const SCHEDULES: NavItem = { href: "/schedules", labelKey: "schedules", icon: CalendarDays };
const SETTINGS: NavItem = { href: "/settings", labelKey: "settings", icon: Settings };

/** The phone's bottom bar has the office next to «Работа» and «Новое». */
export const OFFICE = AGENT_OFFICE;

/** Next to «Новое» at the top of the sidebar. */
export const SEARCH: NavItem = { href: "/search", labelKey: "search", icon: Search };

// The places, right under «Новое», «Поиск» and «Проекты» (owner, 2026-12-04, #123); below them
// the owner's chats and tasks fill the rest (features/work). On the phone: tiles of the
// «Работа» sheet. The schedule is its own section again (#128, owner: «надо отделить его от
// офиса для агентов»); integrations, theme and language are sections of the settings.
export const SECTIONS: NavItem[] = [AGENT_OFFICE, SCHEDULES, ARTIFACTS, CHESS, VIDEOS, SETTINGS];
/** The desktop sidebar has the settings once, as the gear next to the owner's name. */
export const SIDEBAR_SECTIONS: NavItem[] = SECTIONS.filter((s) => s !== SETTINGS);
