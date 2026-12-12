import { titled } from "@/i18n/meta";
import { PlaceholderPage } from "@/components/shared/placeholder-page";

export const generateMetadata = titled("onboarding");

export default function OnboardingPage() {
  return (
    <div className="mx-auto max-w-3xl px-5 py-16">
      <PlaceholderPage id="onboarding" route="/onboarding" />
    </div>
  );
}
