import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("scanGraph");

export default async function Page(props: PageProps<"/app/scans/[scanId]/graph">) {
  const { scanId } = await props.params;
  return <PlaceholderPage id="scanGraph" route={`/app/scans/${scanId}/graph`} subject={scanId} />;
}
