import type { Metadata } from "next";
import { ScanEvidence } from "@/components/evidence/scan-evidence";

export const metadata: Metadata = { title: "Scan evidence" };

export default async function Page(props: PageProps<"/app/scans/[scanId]/evidence">) {
  const { scanId } = await props.params;
  return <ScanEvidence scanId={scanId} />;
}
