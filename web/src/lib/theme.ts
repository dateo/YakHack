// The colour theme. The dateo tokens switch only on data-theme on <html>, so
// "system" is resolved here from the browser's preference and kept up to date.
export type Theme = "system" | "light" | "dark";

const KEY = "yakhack-theme";

const darkQuery = (): MediaQueryList | undefined =>
  typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : undefined;

export function storedTheme(): Theme {
  try {
    const t = localStorage.getItem(KEY);
    return t === "light" || t === "dark" ? t : "system";
  } catch {
    return "system";
  }
}

export function storeTheme(theme: Theme): void {
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    /* storage unavailable: theme lasts for this visit */
  }
}

export function applyTheme(theme: Theme): void {
  const dark = theme === "dark" || (theme === "system" && darkQuery()?.matches === true);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
}

/** Applies the theme and, for "system", follows changes of the browser's preference. Returns the cleanup. */
export function followTheme(theme: Theme): () => void {
  applyTheme(theme);
  const q = theme === "system" ? darkQuery() : undefined;
  if (!q) return () => {};
  const onChange = () => applyTheme("system");
  q.addEventListener("change", onChange);
  return () => q.removeEventListener("change", onChange);
}
