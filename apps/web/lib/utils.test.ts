import { describe, expect, it } from "vitest";


import { notAfter, plainTitle, safeNextPath } from "./utils";

describe("safeNextPath", () => {
  it.each([
    [null, "/chat"],
    ["", "/chat"],
    ["/tasks", "/tasks"],
    ["/tasks?filter=active", "/tasks?filter=active"],
    ["https://evil.example", "/chat"],
    ["//evil.example", "/chat"],
    ["/\\evil.example", "/chat"],
    ["/login", "/chat"],
    ["/login?next=/x", "/chat"],
  ])("%s -> %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});

describe("plainTitle", () => {
  it.each([
    ["Привет, **moloko**!", "Привет, moloko!"],
    ["# План на неделю", "План на неделю"],
    ["- купить `pgvector` и __Valkey__", "купить pgvector и Valkey"],
    ["Читай [документацию](https://example.org) *внимательно*.", "Читай документацию внимательно."],
    ["fs_write_file и snake_case_name", "fs_write_file и snake_case_name"],
    ["a * b * c", "a * b * c"],
    ["Plan a trip [[mock:plan:2]]", "Plan a trip [[mock:plan:2]]"],
    ["  много   пробелов\nи строк ", "много пробелов и строк"],
  ])("%s -> %s", (input, expected) => {
    expect(plainTitle(input)).toBe(expected);
  });
});

describe("notAfter", () => {
  const now = new Date("2026-11-02T10:00:00Z");
  it("keeps a time in the past", () => {
    const past = new Date("2026-11-02T09:59:00Z");
    expect(notAfter(past, now)).toBe(past);
  });
  it("turns a server time a few seconds ahead into now", () => {
    expect(notAfter(new Date("2026-11-02T10:00:03Z"), now)).toBe(now);
  });
});
