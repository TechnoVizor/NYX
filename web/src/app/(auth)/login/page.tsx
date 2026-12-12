import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { LocaleSwitch } from "@/components/shared/locale-switch";
import { Logo } from "@/components/layout/logo";
import { Grain } from "@/components/auth/grain";
import { LoginView } from "@/components/auth/login-view";
import { siteUrl } from "@/lib/site";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("auth"))("signIn") };
}

export default async function LoginPage() {
  const t = await getTranslations("auth");
  return (
    <div className="relative min-h-dvh">
      <header className="fixed inset-x-0 top-0 z-50 flex h-16 items-center justify-between px-6 text-white mix-blend-difference">
        <Logo />
        <p className="hidden font-mono text-xs uppercase leading-[1.35] tracking-[0.14em] md:block">{t("release")}<br />{t("access")}</p>
        <span className="flex items-center gap-3">
          <LocaleSwitch tone="onDark" />
          <a href={siteUrl} className="flex h-9 items-center rounded-full border border-current px-4 font-mono text-xs uppercase tracking-[0.12em] transition-colors hover:bg-white hover:text-black">{t("backToSite")}</a>
        </span>
      </header>
      <LoginView />
      <Grain />
    </div>
  );
}
