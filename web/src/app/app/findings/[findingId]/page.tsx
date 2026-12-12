import { titled } from "@/i18n/meta";
import { FindingDetail } from "@/components/findings/finding-detail";

export const generateMetadata = titled("finding");

export default async function Page(props: PageProps<"/app/findings/[findingId]">) {
  const { findingId } = await props.params;
  return <FindingDetail id={findingId} />;
}
