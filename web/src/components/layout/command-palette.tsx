"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { Monitor, Moon, Palette, Plus, Sun } from "lucide-react";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";
import { useMe } from "@/lib/api/hooks";
import { navGroups } from "@/lib/nav";
import { deriveTokens, THEMES } from "@/lib/themes";
import { useTheme } from "@/lib/use-theme";
import { useUiStore } from "@/stores/ui-store";

export function CommandPalette() {
  const router = useRouter();
  const t = useTranslations();
  const { paletteOpen, setPaletteOpen } = useUiStore();
  const canScan = useMe().data?.role !== "viewer";
  const { pick, setMode } = useTheme();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        const { paletteOpen, setPaletteOpen } = useUiStore.getState();
        setPaletteOpen(!paletteOpen);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const go = (href: string) => {
    setPaletteOpen(false);
    router.push(href);
  };

  return (
    <CommandDialog open={paletteOpen} onOpenChange={setPaletteOpen} className="sm:max-w-xl" title={t("palette.title")} description={t("palette.description")}>
      <Command>
      <CommandInput placeholder={t("palette.placeholder")} />
      <CommandList label={t("palette.results")}>
        <CommandEmpty>{t("palette.empty")}</CommandEmpty>
        {canScan && (
          <>
            <CommandGroup heading={t("palette.actions")}>
              <CommandItem onSelect={() => go("/app/scans/new")}>
                <Plus /> {t("nav.newScan")}
              </CommandItem>
            </CommandGroup>
            <CommandSeparator />
          </>
        )}
        {navGroups.map((group) => (
          <CommandGroup key={group.key} heading={t(`nav.group.${group.key}`)}>
            {group.items.map(({ key, href, icon: Icon }) => (
              <CommandItem key={href} value={`${t(`nav.group.${group.key}`)} ${t(`nav.${key}`)}`} onSelect={() => go(href)}>
                <Icon /> {t(`nav.${key}`)}
              </CommandItem>
            ))}
          </CommandGroup>
        ))}
        <CommandSeparator />
        <CommandGroup heading={t("palette.theme")}>
          {THEMES.map((th) => {
            const k = deriveTokens(th);
            return (
              <CommandItem key={th.id} value={`${t("palette.themeNamed", { name: th.name })}`} onSelect={() => { pick(th.id); setPaletteOpen(false); }}>
                <Palette /> {t("palette.themeNamed", { name: th.name })}
                <span className="ml-auto flex overflow-hidden rounded-sm" aria-hidden>
                  {[k.background, k.brand, k["sev-critical"], k["sev-low"]].map((c, i) => <span key={i} className="h-3 w-2" style={{ background: c }} />)}
                </span>
              </CommandItem>
            );
          })}
          {([["light", Sun], ["dark", Moon], ["system", Monitor]] as const).map(([m, Icon]) => (
            <CommandItem key={m} value={t("palette.modeNamed", { mode: t(`appearance.mode.${m}`) })} onSelect={() => { setMode(m); setPaletteOpen(false); }}>
              <Icon /> {t("palette.modeNamed", { mode: t(`appearance.mode.${m}`) })}
            </CommandItem>
          ))}
        </CommandGroup>
      </CommandList>
      </Command>
    </CommandDialog>
  );
}
