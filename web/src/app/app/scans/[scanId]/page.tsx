import { titled } from "@/i18n/meta";
import { ScanOverview } from "@/components/scans/scan-overview";

export const generateMetadata = titled("scan");

export default async function Page(props: PageProps<"/app/scans/[scanId]">) {
  const { scanId } = await props.params;
  return <ScanOverview id={scanId} />;
}
