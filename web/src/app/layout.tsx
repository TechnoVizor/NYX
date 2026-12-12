import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import { Providers } from "@/providers/providers";
import { bootScript } from "@/lib/theme-pref";
import "./globals.css";

// Dovetail pairing: Inter for the interface, JetBrains Mono for data, ids and numbers.
const inter = localFont({
  variable: "--font-inter",
  display: "swap",
  src: [
    { path: "../fonts/inter-latin-400-normal.woff2", weight: "400" },
    { path: "../fonts/inter-latin-500-normal.woff2", weight: "500" },
    { path: "../fonts/inter-latin-600-normal.woff2", weight: "600" },
  ],
  fallback: ["system-ui", "arial"],
});
const mono = localFont({
  variable: "--font-jetbrains-mono",
  display: "swap",
  src: [
    { path: "../fonts/jetbrains-mono-latin-400-normal.woff2", weight: "400" },
    { path: "../fonts/jetbrains-mono-latin-500-normal.woff2", weight: "500" },
  ],
  fallback: ["ui-monospace", "monospace"],
});

export async function generateMetadata(): Promise<Metadata> {
  return {
    title: { default: "NYX", template: "%s · NYX" },
    description: (await getTranslations("meta"))("description"),
    applicationName: "NYX",
    robots: { index: false, follow: false },
  };
}

export const viewport: Viewport = { themeColor: "#0a0a0c" };

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const locale = await getLocale();
  return (
    <html lang={locale} className={`${inter.variable} ${mono.variable} dark h-full`} data-theme="nyx" suppressHydrationWarning>
      <head>
        {/* Applies the saved theme before first paint; see bootScript(). */}
        <script dangerouslySetInnerHTML={{ __html: bootScript() }} />
      </head>
      <body className="min-h-full">
        <NextIntlClientProvider>
          <Providers>{children}</Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
