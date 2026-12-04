// Generate CSS custom properties from the dateo design system's tokens.json.
//
//   node scripts/gen-tokens.mjs design/dateo-tokens.json src/styles/tokens.css
//
// Light values go on :root (light is the default). Dark values apply under
// [data-theme="dark"] and, when no theme is chosen, under prefers-color-scheme.
// Copy a new tokens.json from the design system into design/ to update; never
// edit the generated CSS.
import { readFileSync, writeFileSync } from "node:fs";

const [, , src, out] = process.argv;
const t = JSON.parse(readFileSync(src, "utf8"));
const themes = t.color.themes.map((th) => th.id);
const [first] = themes;

const alias = (v) => (typeof v === "string" ? v.replace(/^\{(.+)\}$/, "var(--$1)") : v);
const valueFor = (value, theme) =>
  typeof value === "object" && value !== null ? alias(value[theme] ?? value[first]) : alias(value);

const light = [];
const dark = [];

for (const tok of t.color.tokens) {
  light.push(`  --${tok.name}: ${valueFor(tok.value, "light")};`);
  if (typeof tok.value === "object" && tok.value.dark) dark.push(`  --${tok.name}: ${valueFor(tok.value, "dark")};`);
}
for (const fam of ["spacing", "radius", "size", "duration", "easing", "textMetrics", "shadow"]) {
  for (const tok of t[fam]?.tokens ?? []) {
    light.push(`  --${tok.name}: ${valueFor(tok.value, "light")};`);
    if (typeof tok.value === "object" && tok.value.dark) dark.push(`  --${tok.name}: ${valueFor(tok.value, "dark")};`);
  }
}
for (const [name, stack] of Object.entries(t.type.families)) light.push(`  --font-${name}: ${stack};`);
for (const group of t.type.groups) {
  for (const s of group.styles) {
    const family = `var(--font-${group.family ?? "sans"})`;
    const style = s.fontStyle ? `${s.fontStyle} ` : "";
    light.push(`  --type-${s.name}: ${style}${s.fontWeight} ${s.fontSize}/${s.lineHeight} ${family};`);
  }
}

const css = `/* ${t.name} — generated from tokens.json by scripts/gen-tokens.mjs; do not edit */
:root {
  color-scheme: light;
${light.join("\n")}
}
:root[data-theme="dark"] {
  color-scheme: dark;
${dark.join("\n")}
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
${dark.map((l) => "  " + l).join("\n")}
  }
}
`;
writeFileSync(out, css);
console.log(`tokens: ${light.length} light, ${dark.length} dark -> ${out}`);
