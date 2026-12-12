import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

/** `export const generateMetadata = titled("assets")`: the tab title from messages "meta.<key>", in the viewer's language. */
export const titled = (key: string) => async (): Promise<Metadata> => ({ title: (await getTranslations("meta"))(key) });
