import { titled } from "@/i18n/meta";
import { useTranslations } from "next-intl";
import { ScopeManager } from "@/components/scope/scope-manager";
import { PageHeader } from "@/components/shared/page-header";

export const generateMetadata = titled("targets");

export default function Page() {
  const t = useTranslations();
  return (
    <>
      <PageHeader title={t("nav.targets")} info={t("targets.info")} />
      <ScopeManager />
    </>
  );
}
