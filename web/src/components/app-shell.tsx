import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { Activity, MessageSquareText, Monitor, Moon, Podcast, Sun } from "lucide-react";
import { cn } from "@/lib/utils";

/*
 * dateo AppShell for YakHack: dark sidebar (stays dark in both themes) with
 * the product mark, the navigation in task order (questions first, then the
 * library, then processing), and the page. No sidebar groups yet: YakHack
 * has four places, not forty.
 */

const nav = [
  { to: "/ask", label: "Ask", icon: MessageSquareText },
  { to: "/podcasts", label: "Podcasts", icon: Podcast },
  { to: "/processing", label: "Processing", icon: Activity },
];

type Theme = "system" | "light" | "dark";
const themeIcons = { system: Monitor, light: Sun, dark: Moon } as const;
const themeNext: Record<Theme, Theme> = { system: "light", light: "dark", dark: "system" };
const themeLabel: Record<Theme, string> = { system: "Theme: system", light: "Theme: light", dark: "Theme: dark" };

function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    try {
      return (localStorage.getItem("yakhack-theme") as Theme) || "system";
    } catch {
      return "system";
    }
  });
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("yakhack-theme", theme);
    } catch {
      /* storage unavailable: theme lasts for this visit */
    }
  }, [theme]);
  return [theme, () => setTheme((t) => themeNext[t])];
}

export function AppShell() {
  const [theme, cycleTheme] = useTheme();
  const ThemeIcon = themeIcons[theme];
  return (
    <div className="flex h-full">
      <aside className="flex w-[var(--sidebar-w)] shrink-0 flex-col bg-nav text-nav-foreground max-md:w-14">
        <div className="flex h-[var(--topbar-h)] items-center px-4 max-md:justify-center max-md:px-0">
          <img src="/brand/yakhack-horizontal-dark.svg" alt="YakHack" className="h-7 max-md:hidden" />
          <img src="/brand/yakhack-symbol-small-light.svg" alt="YakHack" className="hidden size-7 rounded-sm bg-white p-0.5 max-md:block" />
        </div>
        <nav aria-label="Main" className="flex flex-1 flex-col gap-0.5 px-2 py-2">
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              title={label}
              className={({ isActive }) =>
                cn(
                  "relative flex h-9 items-center gap-3 rounded-md px-3 type-label transition-colors duration-[var(--duration-in)] max-md:justify-center max-md:px-0",
                  isActive
                    ? "bg-nav-hover text-nav-active before:absolute before:inset-y-1.5 before:left-0 before:w-[var(--marker-w)] before:rounded-full before:bg-primary"
                    : "hover:bg-nav-hover hover:text-nav-active",
                )
              }
            >
              <Icon className="size-[18px] shrink-0" aria-hidden />
              <span className="max-md:sr-only">{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center justify-between border-t border-white/10 px-3 py-2 max-md:justify-center">
          <span className="type-caption text-nav-section max-md:hidden">by dateo</span>
          <button
            type="button"
            onClick={cycleTheme}
            aria-label={themeLabel[theme]}
            title={themeLabel[theme]}
            className="grid size-8 place-items-center rounded-md hover:bg-nav-hover hover:text-nav-active"
          >
            <ThemeIcon className="size-4" aria-hidden />
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}

/** Page frame: breadcrumb, title, actions on the right, then content up to content-max. */
export function Page({
  title,
  breadcrumb,
  actions,
  children,
  wide = false,
}: {
  title: string;
  breadcrumb?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <div className={cn("mx-auto flex flex-col gap-4 p-6 max-sm:p-4", wide ? "max-w-[var(--content-max)]" : "max-w-5xl")}>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          {breadcrumb && <div className="type-caption text-muted-foreground">{breadcrumb}</div>}
          <h1 className="type-page-title text-balance">{title}</h1>
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}
