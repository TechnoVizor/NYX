import { titled } from "@/i18n/meta";
import { ScanEvidence } from "@/components/evidence/scan-evidence";

export const generateMetadata = titled("scanEvidence");

export default async function Page(props: PageProps<"/app/scans/[scanId]/evidence">) {
  const { scanId } = await props.params;
  return <ScanEvidence scanId={scanId} />;
}
