import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";

import { ROUTE_NAMESPACES, SHELL_NAMESPACES } from "./client-messages";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const NAMESPACES = new Set(Object.keys(en));
const IMPORT = /(?:from\s+|import\s*\(\s*|import\s+)["']([^"']+)["']/g;
// useTranslations("ns.sub") / getTranslations({ namespace: "ns" }) …
const NAMESPACE_ARG = /\b(?:useTranslations|getTranslations)\(\s*(?:\{[^}]*namespace:\s*)?["'`]([A-Za-z]+)/g;
// … and keys a root translator is given ("nav.chat", `realtime.${status}`).
const KEY = /["'`]([A-Za-z]+)\.[A-Za-z${]/g;

function resolve(from: string, spec: string): string | null {
  let base: string;
  if (spec.startsWith("@/")) base = path.join(WEB, spec.slice(2));
  else if (spec.startsWith(".")) base = path.resolve(path.dirname(from), spec);
  else return null;
  for (const ext of ["", ".ts", ".tsx", "/index.ts", "/index.tsx"]) {
    const file = base + ext;
    if (/\.tsx?$/.test(file) && existsSync(file) && statSync(file).isFile()) return file;
  }
  return null;
}

/** The message namespaces used by `entries` and everything they import. */
function usedNamespaces(entries: string[]): Set<string> {
  const seen = new Set<string>();
  const used = new Set<string>();
  const stack = [...entries];
  while (stack.length) {
    const file = stack.pop()!;
    if (seen.has(file)) continue;
    seen.add(file);
    const source = readFileSync(file, "utf8");
    for (const [, ns] of source.matchAll(NAMESPACE_ARG)) used.add(ns!);
    for (const [, ns] of source.matchAll(KEY)) if (NAMESPACES.has(ns!)) used.add(ns!);
    for (const [, spec] of source.matchAll(IMPORT)) {
      const next = resolve(file, spec!);
      if (next) stack.push(next);
    }
  }
  return used;
}

function sources(dir: string): string[] {
  return readdirSync(dir, { recursive: true, encoding: "utf8" })
    .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f))
    .map((f) => path.join(dir, f));
}

const app = (...parts: string[]) => path.join(WEB, "app", ...parts);
const routeDir = (route: string) => (existsSync(app("(app)", route)) ? app("(app)", route) : app(route));
const missing = (used: Set<string>, given: readonly string[]) => [...used].filter((ns) => !given.includes(ns)).sort();

describe("messages sent to the browser", () => {
  it("the shell gets every namespace it uses", () => {
    const shell = ["layout.tsx", "providers.tsx", "not-found.tsx", "page.tsx", "(app)/layout.tsx", "(app)/error.tsx"];
    expect(missing(usedNamespaces(shell.map((f) => app(f))), SHELL_NAMESPACES)).toEqual([]);
  });

  it.each(Object.keys(ROUTE_NAMESPACES))("/%s gets every namespace it uses", (route) => {
    const given = [...SHELL_NAMESPACES, ...ROUTE_NAMESPACES[route as keyof typeof ROUTE_NAMESPACES]];
    expect(missing(usedNamespaces(sources(routeDir(route))), given)).toEqual([]);
  });

  it("every page is inside a part of the app that adds its messages", () => {
    const pages = sources(app()).filter((f) => f.endsWith("page.tsx") && f !== app("page.tsx"));
    for (const page of pages) {
      const route = path.relative(app(), page).split(path.sep).find((p) => !p.startsWith("("))!;
      expect(Object.keys(ROUTE_NAMESPACES), page).toContain(route);
      const layout = readFileSync(path.join(routeDir(route), "layout.tsx"), "utf8");
      expect(layout, page).toContain(`<RouteMessages route="${route}">`);
    }
  });
});
