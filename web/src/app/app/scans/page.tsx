import { titled } from "@/i18n/meta";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/shared/page-header";
import { ScansTable } from "@/components/scans/scans-table";
import { buttonVariants } from "@/components/ui/button";

export const generateMetadata = titled("scans");

export default function Page() {
  const t = useTranslations("nav");
  return (
    <>
      <PageHeader title={t("scans")} actions={<Link href="/app/scans/new" className={buttonVariants()}>{t("newScan")}</Link>} />
      <ScansTable />
    </>
  );
}
