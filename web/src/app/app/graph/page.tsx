import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("graph");

export default function Page() {
  return <PlaceholderPage id="graph" route="/app/graph" />;
}
