import { titled } from "@/i18n/meta";
import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/shared/page-header";
import { ProfilesView } from "@/components/profiles/profiles-view";

export const generateMetadata = titled("scanProfiles");

export default function Page() {
  const t = useTranslations("nav");
  return (
    <>
      <PageHeader title={t("profiles")} />
      <ProfilesView />
    </>
  );
}
