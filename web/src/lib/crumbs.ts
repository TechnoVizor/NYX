// Breadcrumbs from the URL: section › record › tab. Record ids show their name when a query already knows it.
// Section and tab labels are message keys: the caller translates them (`label`), record names stay as they are.

import { navGroups, scanTabs, settingsNav, settingsTabs } from "./nav.ts";

export type Crumb = { label: string; href?: string; mono?: boolean };

const sections = [...navGroups.flatMap((g) => g.items), settingsNav];
// Path words with no menu item or scan tab of their own.
const others = ["evidence", "audit", "experiments", "graph", "reports"];
// Of those, the ones with no list page of their own: their crumb is a word, not a link (no 404).
const noPage = ["evidence"];
const words: Record<string, string> = { new: "crumbs.newScan", report: "crumbs.report", changes: "crumbs.changes", graph: "crumbs.graph", ...Object.fromEntries(scanTabs.filter((t) => t.path).map((t) => [t.path.slice(1), `scanTabs.${t.key}`])) };

/** `parent`: where the record lives when its own path does not say, e.g. a scan's evidence tab for one evidence item. */
export function crumbs(pathname: string, names: Record<string, string>, label: (key: string) => string = (k) => k, parent?: string): Crumb[] {
  if (parent) {
    const id = pathname.split("/").filter(Boolean).at(-1)!;
    return [...crumbs(parent, names, label).map((c, i, a) => (i === a.length - 1 ? { ...c, href: parent } : c)), { label: names[id] ?? id.slice(0, 8), mono: true }];
  }
  const [, , first, ...rest] = pathname.split("/").filter((_, i, a) => i === 0 || a[i] !== "");
  if (!first) return [];
  const section = sections.find((s) => s.href.split("/")[2] === first);
  const top = section ? label(`nav.${section.key}`) : others.includes(first) ? label(`crumbs.${first}`) : first;
  const out: Crumb[] = [noPage.includes(first) ? { label: top } : { label: top, href: section?.href ?? `/app/${first}` }];
  let href = `/app/${first}`;
  for (const seg of rest) {
    href += `/${seg}`;
    const tab = first === "settings" ? settingsTabs.find((t) => t.href === href) && `settingsTabs.${settingsTabs.find((t) => t.href === href)!.key}` : words[seg];
    out.push(tab ? { label: label(tab), href } : { label: names[seg] ?? seg.slice(0, 8), href, mono: true });
  }
  delete out[out.length - 1].href;
  return out;
}
