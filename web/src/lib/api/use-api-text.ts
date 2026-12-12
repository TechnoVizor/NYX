"use client";

import { useTranslations } from "next-intl";
import { apiMessage } from "./messages";

/** Turns a sentence the API sent into the viewer's language; a sentence it does not know is shown as written. */
export function useApiText() {
  const t = useTranslations();
  return (raw: string): string => {
    const m = apiMessage(raw);
    return m ? t(m.key, m.values) : raw;
  };
}
