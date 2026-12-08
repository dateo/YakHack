// The colour theme, as data-theme on <html>. "system" sets none: the dateo tokens
// then follow the browser's light or dark preference themselves.
export type Theme = "system" | "light" | "dark";

const KEY = "yakhack-theme";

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
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", theme);
}
