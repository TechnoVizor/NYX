import { titled } from "@/i18n/meta";
import { HomeView } from "@/components/home/home-view";

export const generateMetadata = titled("home");

export default function Page() {
  return <HomeView />;
}
