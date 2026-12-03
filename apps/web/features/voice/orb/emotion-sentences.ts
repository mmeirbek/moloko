/*
 * Which feeling each spoken sentence has (issue #104). The server sends `message.emotion` marks
 * with the offset in the answer where a feeling starts (the model puts a tag before such a
 * sentence); a sentence gets the feeling that was in force where it began.
 */

import type { SentenceSplitter } from "../conversation/sentences";
import { emotionAt, type Emotion, type EmotionMark } from "./emotions";

export type FeltSentence = { text: string; emotion: Emotion };

/** Where the sentence the splitter is building began (its held text, minus leading spaces). */
function sentenceStart(splitter: SentenceSplitter, text: string, pos: number): number {
  const held = text.slice(Math.max(0, pos - splitter.pending), pos);
  return pos - held.length + (held.length - held.trimStart().length);
}

/**
 * Feed the new part of the answer (`text` from offset `fed`) to the splitter; the finished
 * sentences with their feelings. `final`: the answer ended, flush the rest.
 *
 * Fed one character at a time: a sentence is finished only by the characters after it, so this
 * way each push finishes at most one, and the feeling is read where that sentence began.
 */
export function feedFelt(
  splitter: SentenceSplitter,
  text: string,
  fed: number,
  marks: readonly EmotionMark[],
  final = false,
): FeltSentence[] {
  const out: FeltSentence[] = [];
  const feel = (pos: number) => (marks.length ? emotionAt(marks, sentenceStart(splitter, text, pos)) : "neutral");
  if (!marks.length) {
    for (const sentence of splitter.push(text.slice(fed))) out.push({ text: sentence, emotion: "neutral" });
  } else {
    for (let i = fed; i < text.length; i++) {
      const emotion = feel(i);
      for (const sentence of splitter.push(text[i]!)) out.push({ text: sentence, emotion });
    }
  }
  if (final) {
    const emotion = feel(text.length);
    for (const sentence of splitter.flush()) out.push({ text: sentence, emotion });
  }
  return out;
}
