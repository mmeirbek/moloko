import type { ReactNode } from "react";

import { ChatScreen } from "@/features/chat/chat-frame";
import { RouteMessages } from "@/i18n/route-messages";

/** The chat fills the screen (see ChatScreen); a task opens in the same screen. */
export default function ChatLayout({ children }: { children: ReactNode }) {
  return (
    <RouteMessages route="chat">
      <ChatScreen>{children}</ChatScreen>
    </RouteMessages>
  );
}
