// DESIGN.md §2: raw colours exist only in tokens.css, and components use
// semantic tokens (--color-*, --status-*), never primitives (--slate-*, --blue-* …).
const PRIMITIVES = "/var[(]--(slate|blue|amber|red|green|yellow|white|ink-shadow)-?/";

export default {
  rules: {
    "color-no-hex": true,
    "color-named": "never",
    "function-disallowed-list": ["rgb", "rgba", "hsl", "hsla", "hwb", "lab", "lch", "oklab", "oklch"],
    "declaration-no-important": true,
    "declaration-property-value-disallowed-list": { "/.*/": [PRIMITIVES] },
  },
  overrides: [
    {
      files: ["src/styles/tokens.css"],
      rules: {
        "color-no-hex": null,
        "function-disallowed-list": null,
        "declaration-property-value-disallowed-list": null,
      },
    },
  ],
};
