import { titled } from "@/i18n/meta";
import { EvidenceDetail } from "@/components/evidence/evidence-detail";

export const generateMetadata = titled("evidence");

export default async function Page(props: PageProps<"/app/evidence/[evidenceId]">) {
  const [{ evidenceId }, { line }] = await Promise.all([props.params, props.searchParams]);
  const n = Number(Array.isArray(line) ? line[0] : line);
  return <EvidenceDetail id={evidenceId} line={Number.isInteger(n) && n > 0 ? n : undefined} />;
}
