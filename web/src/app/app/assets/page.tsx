import { titled } from "@/i18n/meta";
import { getTranslations } from "next-intl/server";
import { AssetsView } from "@/components/assets/assets-view";
import { PageHeader } from "@/components/shared/page-header";

export const generateMetadata = titled("assets");

export default async function Page(props: PageProps<"/app/assets">) {
  const [t, searchParams] = [await getTranslations("nav"), await props.searchParams];
  return (
    <>
      <PageHeader title={t("assets")} />
      <AssetsView searchParams={searchParams} />
    </>
  );
}
