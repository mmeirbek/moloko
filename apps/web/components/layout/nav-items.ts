import { Building2, ChessKnight, Clapperboard, Search, Settings, type IconComponent } from "@/components/icons";

type LabelKey =
  | "chat"
  | "agentOffice"
  | "tasks"
  | "schedules"
  | "videos"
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
  /** Highlighted on every page under this path (the office's tabs), not only on `href`. */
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
const SETTINGS: NavItem = { href: "/settings", labelKey: "settings", icon: Settings };

/** The phone's bottom bar has the office next to «Работа» and «Новое». */
export const OFFICE = AGENT_OFFICE;

/** Next to «Новое» at the top of the sidebar. */
export const SEARCH: NavItem = { href: "/search", labelKey: "search", icon: Search };

// The owner's work — tasks and chats together, grouped «ждут вас · в работе · недавние» — is
// the sidebar's list (features/work); these are the other places, right under «Новое» and
// «Поиск» above it (owner's decision 2026-12-04; at its bottom since 2026-11-03 before that). Approvals are where they belong: in their task
// and in «Ждут вас»; search is next to «Новое». Nested since 2026-12-04 (owner's «Сетка +
// вложенность»): the schedule is a tab of the office (/office/schedules), integrations and the
// theme/language switches are sections of the settings.
export const SECTIONS: NavItem[] = [AGENT_OFFICE, CHESS, VIDEOS, SETTINGS];
