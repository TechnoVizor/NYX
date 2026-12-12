import { titled } from "@/i18n/meta";
import { getTranslations } from "next-intl/server";
import { FindingsTable } from "@/components/findings/findings-table";
import { PageHeader } from "@/components/shared/page-header";

export const generateMetadata = titled("findings");

export default async function Page(props: PageProps<"/app/findings">) {
  const [t, searchParams] = [await getTranslations("nav"), await props.searchParams];
  return (
    <>
      <PageHeader title={t("findings")} />
      <FindingsTable searchParams={searchParams} />
    </>
  );
}
