import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/shared/page-header";
import { SubNav } from "@/components/shared/sub-nav";
import { settingsTabs } from "@/lib/nav";

export default function SettingsLayout({ children }: LayoutProps<"/app/settings">) {
  const t = useTranslations();
  return (
    <>
      <PageHeader title={t("nav.settings")} />
      <SubNav label={t("settingsTabs.label")} items={settingsTabs.map((tab) => ({ label: t(`settingsTabs.${tab.key}`), href: tab.href }))} />
      {children}
    </>
  );
}
