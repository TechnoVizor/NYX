import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("scanReport");

export default async function Page(props: PageProps<"/app/scans/[scanId]/report">) {
  const { scanId } = await props.params;
  return <PlaceholderPage id="scanReport" route={`/app/scans/${scanId}/report`} subject={scanId} />;
}
