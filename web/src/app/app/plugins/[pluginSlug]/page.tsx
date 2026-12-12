import { titled } from "@/i18n/meta";
import { PluginDetailView } from "@/components/plugins/plugin-detail";

export const generateMetadata = titled("plugin");

export default async function Page(props: PageProps<"/app/plugins/[pluginSlug]">) {
  const { pluginSlug } = await props.params;
  return <PluginDetailView id={decodeURIComponent(pluginSlug)} />;
}
