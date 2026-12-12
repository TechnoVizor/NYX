import { titled } from "@/i18n/meta";
import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/shared/page-header";
import { PluginsTable } from "@/components/plugins/plugins-table";

export const generateMetadata = titled("plugins");

export default function Page() {
  const t = useTranslations("nav");
  return (
    <>
      <PageHeader title={t("plugins")} />
      <PluginsTable />
    </>
  );
}
