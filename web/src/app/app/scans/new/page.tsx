import { titled } from "@/i18n/meta";
import { getTranslations } from "next-intl/server";
import { PageHeader } from "@/components/shared/page-header";
import { NewScanForm } from "@/components/scans/new-scan-form";

export const generateMetadata = titled("newScan");

export default async function Page(props: PageProps<"/app/scans/new">) {
  const [t, { profile }] = [await getTranslations("crumbs"), await props.searchParams];
  return (
    <>
      <PageHeader title={t("newScan")} />
      <NewScanForm initialProfile={typeof profile === "string" ? profile : undefined} />
    </>
  );
}
