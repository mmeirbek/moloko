/**
 * moloko's own roles are stored with English names; while the owner has not renamed one, show it
 * in the interface's language.
 */
const BUILTIN_NAMES: Record<string, string> = {
  friend: "Friend",
  mentor: "Mentor",
  teacher: "Teacher",
  coach: "Coach",
  reviewer: "Code reviewer",
};

export function personaName(
  persona: { key?: string | null; name: string },
  translate: (key: string) => string,
): string {
  const key = persona.key ?? "";
  return BUILTIN_NAMES[key] === persona.name ? translate(key) : persona.name;
}
