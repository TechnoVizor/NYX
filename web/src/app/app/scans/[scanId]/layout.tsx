import { getTranslations } from "next-intl/server";
import { ScanHeader } from "@/components/scans/scan-header";
import { SubNav } from "@/components/shared/sub-nav";
import { scanTabs } from "@/lib/nav";

export default async function ScanLayout({ children, params }: LayoutProps<"/app/scans/[scanId]">) {
  const [t, { scanId }] = [await getTranslations(), await params];
  const items = scanTabs.map((tab) => ({ label: t(`scanTabs.${tab.key}`), href: `/app/scans/${scanId}${tab.path}` }));
  return (
    <>
      <ScanHeader id={scanId} />
      <SubNav label={t("scanTabs.label")} items={items} />
      {children}
    </>
  );
}
