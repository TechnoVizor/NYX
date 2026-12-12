import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("scanChanges");

export default async function Page(props: PageProps<"/app/scans/[scanId]/changes">) {
  const { scanId } = await props.params;
  return <PlaceholderPage id="scanChanges" route={`/app/scans/${scanId}/changes`} subject={scanId} />;
}
