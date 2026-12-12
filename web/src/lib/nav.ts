import { Activity, Boxes, Crosshair, Home, Layers, type LucideIcon, Puzzle, Settings, ShieldAlert } from "lucide-react";

// `step` numbers the path a new user follows; `tour` is the data-tour id the guided tour points at.
// `key` names the label in messages ("nav.<key>", "scanTabs.<key>", "settingsTabs.<key>").
export type NavItem = { key: string; href: string; icon: LucideIcon; tour: string; step?: number };
export type NavGroup = { key: "path" | "setup"; items: NavItem[] };

// Only screens that work. Graph, reports, experiments, audit log and settings come back with their phases.
export const primaryNav: NavItem[] = [
  { key: "home", href: "/app/dashboard", icon: Home, tour: "nav-home" },
  { key: "targets", href: "/app/targets", icon: Crosshair, tour: "nav-targets", step: 1 },
  { key: "scans", href: "/app/scans", icon: Activity, tour: "nav-scans", step: 2 },
  { key: "findings", href: "/app/findings", icon: ShieldAlert, tour: "nav-findings", step: 3 },
  { key: "assets", href: "/app/assets", icon: Boxes, tour: "nav-assets", step: 4 },
];

export const navGroups: NavGroup[] = [
  { key: "path", items: primaryNav },
  {
    key: "setup",
    items: [
      { key: "profiles", href: "/app/profiles", icon: Layers, tour: "nav-profiles" },
      { key: "plugins", href: "/app/plugins", icon: Puzzle, tour: "nav-plugins" },
    ],
  },
];

export const settingsNav: NavItem = { key: "settings", href: "/app/settings/appearance", icon: Settings, tour: "nav-settings" };

// Other settings (workspace, credentials, AI, resources, system) return with their phases; their routes stay URL-only.
export const settingsTabs = [
  { key: "appearance", href: "/app/settings/appearance" },
];

export const scanTabs = [
  { key: "overview", path: "" },
  { key: "findings", path: "/findings" },
  { key: "evidence", path: "/evidence" },
  { key: "metrics", path: "/metrics" },
];
