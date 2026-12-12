import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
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

export const metadata: Metadata = {
  title: { default: "NYX", template: "%s · NYX" },
  description: "NYX workspace: scans, findings, evidence.",
  applicationName: "NYX",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#0a0a0c" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable} dark h-full`} data-theme="nyx" suppressHydrationWarning>
      <head>
        {/* Applies the saved theme before first paint; see bootScript(). */}
        <script dangerouslySetInnerHTML={{ __html: bootScript() }} />
      </head>
      <body className="min-h-full">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
