import { titled } from "@/i18n/meta";
import { FindingsTable } from "@/components/findings/findings-table";

export const generateMetadata = titled("scanFindings");

export default async function Page(props: PageProps<"/app/scans/[scanId]/findings">) {
  const [{ scanId }, searchParams] = await Promise.all([props.params, props.searchParams]);
  return <FindingsTable scanId={scanId} searchParams={searchParams} />;
}
