import type { ReactNode } from "react";

import { ChatScreen } from "@/features/chat/chat-frame";

/** The chat fills the screen (see ChatScreen); a task opens in the same screen. */
export default function ChatLayout({ children }: { children: ReactNode }) {
  return <ChatScreen>{children}</ChatScreen>;
}
