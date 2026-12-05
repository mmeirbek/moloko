/*
 * Voice mode: did the owner finish the phrase? Checked on the transcript of a short pause
 * (vad.ts "pause"), so a finished phrase ends the turn without waiting out the whole silence
 * setting. GigaAM writes punctuation, so a finished phrase ends in . ! or ?; a phrase that stops
 * on a word that needs a continuation («и», «потому что», «в», "and") or trails off («…») is
 * not finished, whatever the punctuation. When unsure, the turn waits for the full silence.
 */

const GOES_ON = new Set([
  // ru: conjunctions, prepositions, particles and fillers that need what follows
  "и", "а", "но", "или", "либо", "что", "чтобы", "потому", "поэтому", "если", "когда", "пока",
  "который", "которая", "которое", "которые", "как", "чем", "то", "ну", "вот", "это", "типа",
  "например", "значит", "короче", "просто", "ещё", "еще", "тоже", "также", "в", "во", "на", "с",
  "со", "к", "ко", "по", "за", "для", "из", "от", "до", "о", "об", "про", "у", "при", "над", "под",
  "без", "не", "ни", "мне", "мой", "моя", "мои", "э", "эм", "ммм",
  // en
  "and", "but", "or", "so", "because", "if", "when", "while", "that", "which", "the", "a", "an",
  "to", "of", "in", "on", "at", "for", "with", "from", "about", "like", "my", "um", "uh", "er",
]);

/** The transcript ends a finished phrase (the turn can end at a short pause). */
export function soundsFinished(text: string): boolean {
  const t = text.trim();
  if (!/[.!?]["'»”)]*$/u.test(t) || /(\.\.\.|…)["'»”)]*$/u.test(t)) return false;
  const words = t
    .toLowerCase()
    .replace(/[.!?"'»”)]+$/u, "")
    .split(/[\s,;:—-]+/u)
    .filter(Boolean);
  const last = words.at(-1);
  return last !== undefined && !GOES_ON.has(last);
}
