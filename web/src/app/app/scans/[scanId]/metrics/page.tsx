import { titled } from "@/i18n/meta";
import { ScanMetrics } from "@/components/scans/scan-metrics";

export const generateMetadata = titled("scanMetrics");

export default async function Page(props: PageProps<"/app/scans/[scanId]/metrics">) {
  const { scanId } = await props.params;
  return <ScanMetrics id={scanId} />;
}
