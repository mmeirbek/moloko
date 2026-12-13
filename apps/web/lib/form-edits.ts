import { useCallback, useState } from "react";

/**
 * A form over server data that can change while it is open (another device, a refetch): the
 * fields the owner touched, on top of the server's latest values. Untouched fields show (and
 * save) what the server has now, never what it had when the form opened.
 */
export function withEdits<T extends object>(latest: T, edits: Partial<T>): T {
  return { ...latest, ...edits };
}

export function useFormEdits<T extends object>(latest: T) {
  const [edits, setEdits] = useState<Partial<T>>({});
  const set = useCallback(<K extends keyof T>(key: K, value: T[K]) => setEdits((e) => ({ ...e, [key]: value })), []);
  const clear = useCallback(() => setEdits({}), []);
  return { values: withEdits(latest, edits), set, clear };
}
