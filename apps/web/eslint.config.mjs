import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["**/*.test.*", "src/locales/**"],
    rules: {
      "no-restricted-globals": [
        "error",
        {
          name: "localStorage",
          message:
            "Use ahooks useLocalStorageState instead of direct localStorage; if direct access is required, document why in an eslint-disable comment.",
        },
      ],
      "no-restricted-properties": [
        "error",
        {
          object: "window",
          property: "localStorage",
          message:
            "Use ahooks useLocalStorageState instead of window.localStorage; if direct access is required, document why in an eslint-disable comment.",
        },
        {
          object: "globalThis",
          property: "localStorage",
          message:
            "Use ahooks useLocalStorageState instead of globalThis.localStorage; if direct access is required, document why in an eslint-disable comment.",
        },
      ],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    ".lingui/**",
    // Compiled Lingui catalogs (gitignored). The build recompiles them while
    // turbo runs lint in parallel, so linting them races with file deletion.
    "src/locales/**/*.mjs",
    // Verbatim third-party liquid-glass primitives (liquidglass.onemorethink.dev).
    "src/components/liquid-glass/**",
  ]),
]);

export default eslintConfig;
