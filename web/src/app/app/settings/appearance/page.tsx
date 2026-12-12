import { titled } from "@/i18n/meta";
import { AppearanceView } from "@/components/settings/appearance-view";

export const generateMetadata = titled("appearance");

export default function Page() {
  return <AppearanceView />;
}
