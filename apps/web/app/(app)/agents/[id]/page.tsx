import { redirect } from "next/navigation";

/** One page shows both agents (Claude Code and Codex); old links to an agent land there. */
export default function AgentPage() {
  redirect("/agents");
}
