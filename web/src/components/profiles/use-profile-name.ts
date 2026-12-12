"use client";

import { useTranslations } from "next-intl";
import type { Profile } from "@/lib/types";

/** Built-in profiles are seeded in English by the API; their names have messages ("profiles.builtinName.<Name>"). Custom ones are the user's own words. */
/** The same for a built-in profile's description ("profiles.builtinDescription.<Name>"). */
export function useProfileDescription() {
  const t = useTranslations("profiles");
  return (p: Pick<Profile, "name" | "builtin" | "description">) => (p.builtin && t.has(`builtinDescription.${p.name}`) ? t(`builtinDescription.${p.name}`) : p.description);
}

export function useProfileName() {
  const t = useTranslations("profiles");
  return (p: Pick<Profile, "name" | "builtin">) => (p.builtin && t.has(`builtinName.${p.name}`) ? t(`builtinName.${p.name}`) : p.name);
}
