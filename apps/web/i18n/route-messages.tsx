import { getMessages } from "next-intl/server";
import type { ReactNode } from "react";

import { ROUTE_NAMESPACES, pickNamespaces, type Route } from "./client-messages";
import { MoreMessages } from "./more-messages";

/** Adds the messages one part of the app needs to the shell's (see client-messages.ts). */
export async function RouteMessages({ route, children }: { route: Route; children: ReactNode }) {
  const messages = await getMessages();
  return <MoreMessages messages={pickNamespaces(messages, ROUTE_NAMESPACES[route])}>{children}</MoreMessages>;
}
