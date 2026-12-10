import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";
import ru from "@/messages/ru.json";

const API_APP = fileURLToPath(new URL("../../../api/app", import.meta.url));

// Codes that are run/turn outcomes, not API error responses the web shows through `errors.*`.
const NOT_API_ERRORS = new Set(["restarted", "shutdown", "interrupted"]);
// ProviderError kinds come back as `provider_<kind>` (services/providers.py).
const PROVIDER_KINDS = ["auth_failed", "rate_limited", "timeout", "unavailable", "bad_request", "model_not_found", "unknown"];

function pythonFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return pythonFiles(path);
    return name.endsWith(".py") ? [path] : [];
  });
}

/** Every literal error code the backend sets: `code = "x"` on an AppError or `code="x"` in a raise. */
function backendCodes(): string[] {
  const codes = new Set<string>();
  for (const file of pythonFiles(API_APP)) {
    for (const match of readFileSync(file, "utf8").matchAll(/(?<![\w.])code\s*=\s*"([a-z0-9_]+)"/g)) {
      if (match[1]) codes.add(match[1]);
    }
  }
  for (const kind of PROVIDER_KINDS) codes.add(`provider_${kind}`);
  return [...codes].filter((code) => !NOT_API_ERRORS.has(code)).sort();
}

describe("backend error codes", () => {
  const codes = backendCodes();

  it("finds the backend's codes", () => {
    expect(codes).toContain("paid_keys_disabled");
    expect(codes.length).toBeGreaterThan(80);
  });

  it.each([
    ["ru", ru.errors],
    ["en", en.errors],
  ])("each has a %s text", (_, errors) => {
    expect(codes.filter((code) => !(code in errors))).toEqual([]);
  });
});
