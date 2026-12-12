import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("auditLog");

export default function Page() {
  return <PlaceholderPage id="audit" route="/app/audit" />;
}
