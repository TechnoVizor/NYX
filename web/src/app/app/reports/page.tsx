import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("reports");

export default function Page() {
  return <PlaceholderPage id="reports" route="/app/reports" />;
}
