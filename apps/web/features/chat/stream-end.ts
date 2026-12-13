/**
 * How our own stream of an answer ended, and so what the thread does next.
 * - `aborted`: we left the page; the server keeps generating.
 * - `rejected`: the server never took the message: show the error, the caller restores the draft.
 * - `dropped`: the connection broke while the answer was still being written. The server keeps
 *   writing it, so this is no error: reload the thread and re-attach if it is still running.
 * - `done`: the answer arrived (a failed answer shows its own error), or it waits in line.
 */
export type StreamEnd = "aborted" | "rejected" | "dropped" | "done";

export function streamEnd(error: unknown, accepted: boolean, answerOpen: boolean): StreamEnd {
  if (error instanceof DOMException && error.name === "AbortError") return "aborted";
  if (!accepted) return error ? "rejected" : "done";
  return answerOpen ? "dropped" : "done";
}
