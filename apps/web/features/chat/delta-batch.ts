/**
 * Collects an answer's tokens and hands them over once per animation frame: a fast model sends
 * dozens per frame, and each hand-over re-renders the answer and parses its Markdown again.
 * Nothing is scheduled while no token waits, so nothing repaints after the answer ends.
 */
export function deltaBatch(
  apply: (text: string) => void,
  schedule: (run: () => void) => number = requestAnimationFrame,
  cancel: (handle: number) => void = cancelAnimationFrame,
) {
  let pending = "";
  let handle: number | null = null;
  const flush = () => {
    if (handle !== null) cancel(handle);
    handle = null;
    const text = pending;
    pending = "";
    if (text) apply(text);
  };
  return {
    push(text: string) {
      pending += text;
      handle ??= schedule(flush);
    },
    flush,
    /** Forget waiting tokens: the full text (a snapshot, the saved message, a reload) replaces them. */
    drop() {
      if (handle !== null) cancel(handle);
      handle = null;
      pending = "";
    },
  };
}
