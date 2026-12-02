import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // A cycle makes module initialisation order-dependent and the graph impossible to read.
      "import/no-cycle": "error",
      // lib/api is the only place that talks to the backend (CSRF, errors, auth in one place).
      "no-restricted-globals": [
        "error",
        { name: "fetch", message: "Call the backend through lib/api, not fetch()." },
      ],
    },
  },
  {
    files: ["lib/api/**", "**/*.test.ts", "**/*.test.tsx", "public/**"],
    rules: { "no-restricted-globals": "off" },
  },
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts"]),
]);
