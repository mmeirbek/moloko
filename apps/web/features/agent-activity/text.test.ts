import { describe, expect, it } from "vitest";

import { ACTIVITY_CHARS, cleanActivity, taskPercent } from "./text";

const task = (id: string, extra: { status?: string; progress?: number } = {}) => ({
  id,
  status: "running",
  progress: 0,
  ...extra,
});

describe("activity label (untrusted model text → a few words of plain text)", () => {
  it("keeps the first sentence, a few words, with an ellipsis when cut", () => {
    expect(cleanActivity("Сначала найду все обработчики, затем напишу тесты. Потом отчёт.")).toBe("Сначала найду все…");
    expect(cleanActivity("Читаю файл")).toBe("Читаю файл");
    expect(cleanActivity("Готово!")).toBe("Готово!");
  });

  it("drops HTML, Markdown, links, code, emoji, control and direction-override characters", () => {
    expect(cleanActivity("<script>alert(1)</script><b>Пишу</b> отчёт.")).toBe("Пишу отчёт");
    expect(cleanActivity("**Сравниваю** `цены` 🥛")).toBe("Сравниваю цены");
    expect(cleanActivity("Смотри [справку](https://evil.example/x) сейчас")).toBe("Смотри справку сейчас");
    expect(cleanActivity("Смотри [документацию](https://evil.example/x) сейчас")).toBe("Смотри документацию…");
    expect(cleanActivity("Открываю https://evil.example/a?b=c и читаю")).toBe("Открываю и читаю");
    expect(cleanActivity("‮текст‬ наоборот\u0007")).toBe("текст наоборот");
    expect(cleanActivity("```js\nrm -rf /\n```\nПроверяю код")).toBe("Проверяю код");
    expect(cleanActivity("# План\n- первый шаг")).toBe("План");
    // whatever is left is plain text drawn on a canvas: no markup characters or entities survive
    for (const out of [
      cleanActivity("&lt;img src=x onerror=alert(1)&gt; привет"),
      cleanActivity("<img src=x onerror=alert(1)>"),
      cleanActivity("a < b > c"),
    ]) {
      expect(out ?? "").not.toMatch(/[<>]|&[a-z#]/i);
    }
  });

  it("skips empty lines and list markers, never returns markup-only text", () => {
    expect(cleanActivity("\n\n  1. Ищу новости о рынке")).toBe("Ищу новости о рынке");
    expect(cleanActivity("")).toBeNull();
    expect(cleanActivity("***  ---  ```")).toBeNull();
    expect(cleanActivity(undefined)).toBeNull();
    expect(cleanActivity(42)).toBeNull();
  });

  it("is never longer than the limit (plus the ellipsis)", () => {
    const long = cleanActivity("Суперкалифрагилистикэкспиалидоциозный антидисэстаблишментарианизм");
    expect(long!.length).toBeLessThanOrEqual(ACTIVITY_CHARS);
    expect(long!.endsWith("…")).toBe(true);
    expect(cleanActivity("x".repeat(10_000))!.length).toBeLessThanOrEqual(ACTIVITY_CHARS);
  });
});

describe("task progress", () => {
  it("comes from subtasks (done / all, like the server) or from the task's own progress", () => {
    const children = [
      task("c1", { status: "completed" }),
      task("c2", { status: "failed" }),
      task("c3", { status: "running" }),
      task("c4", { status: "queued" }),
    ];
    expect(taskPercent(task("t"), children)).toBe(50);
    expect(taskPercent(task("t", { progress: 75 }), children)).toBe(75);
    expect(taskPercent(task("t"), [task("c", { status: "running" })])).toBe(0);
    expect(taskPercent(task("t", { progress: 42 }), [])).toBe(42);
  });

  it("is unknown at 0 % without subtasks, and never 100 % before the task is done", () => {
    expect(taskPercent(task("t"), [])).toBeNull();
    expect(taskPercent(task("t"), [task("c", { status: "completed" })])).toBe(99);
    expect(taskPercent(task("t", { status: "completed", progress: 100 }), [])).toBe(100);
  });
});
