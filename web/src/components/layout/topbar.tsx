"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { CircleHelp, Search } from "lucide-react";
import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { UserMenu } from "@/components/layout/user-menu";
import { LocaleSwitch } from "@/components/shared/locale-switch";
import { TOUR_RESTART } from "@/components/tour/tour";
import { api, ApiError } from "@/lib/api/client";
import { useApiText } from "@/lib/api/use-api-text";
import { useMe } from "@/lib/api/hooks";
import { useUiStore } from "@/stores/ui-store";

export function useSignOut() {
  const router = useRouter();
  const qc = useQueryClient();
  const t = useTranslations("common");
  const text = useApiText();
  const [error, setError] = useState("");
  const signOut = async () => {
    // Leaving the page while the server still holds the session would only look like signing out.
    try {
      await api.logout();
    } catch (x) {
      setError(x instanceof ApiError ? text(x.message) : t("somethingWrong"));
      return;
    }
    qc.clear();
    router.replace("/login");
  };
  return { signOut, error };
}

export function Topbar() {
  const setPaletteOpen = useUiStore((s) => s.setPaletteOpen);
  const t = useTranslations("topbar");
  const { data: me, error } = useMe();
  const router = useRouter();

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) router.replace("/login");
  }, [error, router]);

  return (
    <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b border-border bg-background/85 px-4 backdrop-blur-md md:px-6">
      <Breadcrumbs />
      <div className="ml-auto flex items-center gap-2">
        <button
          type="button"
          onClick={() => setPaletteOpen(true)}
          aria-label={t("searchAria")}
          className="flex h-8 items-center gap-2 rounded-lg border border-border bg-surface-1 px-2.5 text-[13px] text-subtle transition-colors hover:border-border-strong hover:text-muted-foreground md:w-72"
        >
          <Search className="size-4" />
          <span className="hidden flex-1 text-left md:inline">{t("search")}</span>
          <span className="hidden md:inline-flex"><kbd className="kbd">Ctrl K</kbd></span>
        </button>
        {me && me.role !== "viewer" && (
          <button
            type="button"
            onClick={() => dispatchEvent(new Event(TOUR_RESTART))}
            aria-label={t("restartTour")}
            title={t("restartTour")}
            className="flex size-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            <CircleHelp className="size-4" />
          </button>
        )}
        <LocaleSwitch className="max-md:hidden" />
        <UserMenu />
      </div>
    </header>
  );
}
