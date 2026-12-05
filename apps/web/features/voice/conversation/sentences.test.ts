import { describe, expect, it } from "vitest";

import { SentenceSplitter, speakable } from "./sentences";

/** Stream `text` in small pieces, the way a model writes it. */
function stream(text: string, options = {}, step = 3): { live: string[]; all: string[] } {
  const splitter = new SentenceSplitter(options);
  const live: string[] = [];
  for (let i = 0; i < text.length; i += step) live.push(...splitter.push(text.slice(i, i + step)));
  return { live, all: [...live, ...splitter.flush()] };
}

/** No early first clause: these cases are about where sentences end. */
const WHOLE = { firstClause: 1000, firstMax: 1000 };

describe("sentence splitter", () => {
  it("gives Russian sentences while the answer is still streaming", () => {
    const { live, all } = stream("Привет! Как дела? Я рядом… Расскажи, что случилось.");
    expect(live).toEqual(["Привет!", "Как дела?", "Я рядом…"]);
    expect(all).toEqual(["Привет!", "Как дела?", "Я рядом…", "Расскажи, что случилось."]);
  });

  it("gives English sentences", () => {
    expect(stream("Hi there. How are you? Great!").all).toEqual(["Hi there.", "How are you?", "Great!"]);
  });

  it("does not split on abbreviations and initials", () => {
    expect(stream("Это важно, т.е. нужно сделать. И т. д. и т. п. всё. Готово.").all).toEqual([
      "Это важно, т.е. нужно сделать.",
      "И т. д. и т. п. всё.",
      "Готово.",
    ]);
    expect(stream("А. С. Пушкин родился в 1799 г. в Москве. Да.").all).toEqual([
      "А. С. Пушкин родился в 1799 г. в Москве.",
      "Да.",
    ]);
    expect(stream("Ask Dr. Smith, e.g. tomorrow. Then call Mr. Brown.", WHOLE).all).toEqual([
      "Ask Dr. Smith, e.g. tomorrow.",
      "Then call Mr. Brown.",
    ]);
  });

  it("keeps numbers whole and reads list items one by one", () => {
    expect(stream("Число пи равно 3.14, а e — 2,718. Запомни.", WHOLE).all).toEqual([
      "Число пи равно 3.14, а e — 2,718.",
      "Запомни.",
    ]);
    expect(stream("Три шага:\n1. Встать.\n2. Умыться\n3. Выпить кофе").all).toEqual([
      "Три шага:",
      "Встать.",
      "Умыться",
      "Выпить кофе",
    ]);
  });

  it("skips code blocks and says a short note instead", () => {
    const text = "Вот пример:\n```python\nprint('a. B. c!')\nx = 1.5\n```\nЗапусти его. Всё.";
    expect(stream(text, { codeNote: "Код — на экране." }).all).toEqual([
      "Вот пример:",
      "Код — на экране.",
      "Запусти его.",
      "Всё.",
    ]);
    // Without a note the code is simply not read; an unclosed block at the end is dropped.
    expect(stream("Смотри.\n```js\nlet a = 1;").all).toEqual(["Смотри."]);
  });

  it("strips markdown, links, citations and emoji", () => {
    expect(speakable("## **Итог** [см. доку](https://x.y) `cfg` [2] 🎉")).toBe("Итог см. доку cfg");
    expect(speakable("👍 ---")).toBe("");
  });

  it("cuts a long first sentence early so speech starts fast", () => {
    const long = "Если коротко, то это зависит от того, сколько у тебя времени и сил сегодня вечером и завтра утром";
    const { live } = stream(long + " и вообще.", { firstMax: 60 });
    expect(live[0]!.length).toBeLessThanOrEqual(60);
    expect(live[0]!.endsWith(",")).toBe(true);
  });

  it("lets the voice start at the first clause, then goes by sentences", () => {
    const { all: live } = stream("Сейчас в Алматы около нуля, а ночью до минус десяти, так что возьмите куртку. Удачи!");
    expect(live).toEqual(["Сейчас в Алматы около нуля,", "а ночью до минус десяти, так что возьмите куртку.", "Удачи!"]);
    // a comma right at the start is not a clause yet; a short whole sentence goes out as it is
    expect(stream("Да, конечно. Сейчас.").live).toEqual(["Да, конечно."]);
    // no comma: a space after about 40 characters
    const first = stream("Погода в Алматы в декабре обычно морозная и довольно сухая.").live[0]!;
    expect(first.length).toBeLessThanOrEqual(40);
    expect(first.startsWith("Погода в Алматы")).toBe(true);
  });

  it("waits for the next word before deciding", () => {
    const splitter = new SentenceSplitter();
    expect(splitter.push("Встреча в 10 ч.")).toEqual([]);
    expect(splitter.push(" утра")).toEqual([]);
    expect(splitter.push(" завтра. Ок")).toEqual(["Встреча в 10 ч. утра завтра."]);
    expect(splitter.flush()).toEqual(["Ок"]);
  });
});
