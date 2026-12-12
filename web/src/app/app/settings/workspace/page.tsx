import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("settingsWorkspace");

export default function Page() {
  return <PlaceholderPage id="settingsWorkspace" route="/app/settings/workspace" />;
}
