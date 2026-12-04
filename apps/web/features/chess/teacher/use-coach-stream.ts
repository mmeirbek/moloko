"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { CoachDone, CoachFacts, CoachStreamHandlers } from "@/lib/api/chess-coach";

export interface CoachAnswer {
  key: string;
  sentences: string[];
  facts: CoachFacts | null;
  done: CoachDone | null;
  error: unknown;
  streaming: boolean;
}

const EMPTY: CoachAnswer = { key: "", sentences: [], facts: null, done: null, error: null, streaming: false };

/** One streamed answer of the teacher at a time; a new one (or leaving the page) stops the old. */
export function useCoachStream() {
  const [answer, setAnswer] = useState<CoachAnswer>(EMPTY);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  const run = useCallback(
    async (key: string, start: (handlers: CoachStreamHandlers, signal: AbortSignal) => Promise<void>) => {
      controller.current?.abort();
      const abort = new AbortController();
      controller.current = abort;
      setAnswer({ ...EMPTY, key, streaming: true });
      const update = (patch: (a: CoachAnswer) => CoachAnswer) => {
        if (!abort.signal.aborted) setAnswer((a) => (a.key === key ? patch(a) : a));
      };
      try {
        await start(
          {
            onFacts: (facts) => update((a) => ({ ...a, facts })),
            onSentence: (text) => update((a) => ({ ...a, sentences: [...a.sentences, text] })),
            onDone: (done) => update((a) => ({ ...a, done })),
            onError: (message) => update((a) => ({ ...a, error: new Error(message) })),
          },
          abort.signal,
        );
      } catch (error) {
        if (!abort.signal.aborted) update((a) => ({ ...a, error }));
      } finally {
        update((a) => ({ ...a, streaming: false }));
      }
    },
    [],
  );

  const clear = useCallback(() => {
    controller.current?.abort();
    setAnswer(EMPTY);
  }, []);

  return { answer, run, clear };
}
