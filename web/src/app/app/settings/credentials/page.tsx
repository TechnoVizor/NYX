import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("settingsCredentials");

export default function Page() {
  return <PlaceholderPage id="settingsCredentials" route="/app/settings/credentials" />;
}
