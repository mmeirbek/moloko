import type { MemoryOpOut, MessageOut } from "@moloko/shared-types";

/** The answer with one more memory op (from the live stream); an op it already has is kept once. Pure: tested. */
export function withOp(message: MessageOut, op: MemoryOpOut): MessageOut {
  const used = message.memory_used ?? {};
  const ops = used.ops ?? [];
  if (op.id && ops.some((o) => o.id === op.id)) return message;
  const clean: MemoryOpOut = { op: op.op, title: op.title, id: op.id ?? null, undo: op.undo ?? null, undone: op.undone ?? false };
  return { ...message, memory_used: { ...used, ops: [...ops, clean] } };
}

/** What a chip says: a search still running, or what was done to memory. Pure: tested. */
export function opLabel(op: MemoryOpOut, running: boolean): "searching" | "searched" | "remembered" | "corrected" | "forgot" | "other" {
  if (op.op === "search") return running ? "searching" : "searched";
  if (op.op === "remember") return "remembered";
  if (op.op === "correct") return "corrected";
  if (op.op === "forget") return "forgot";
  return "other";
}
