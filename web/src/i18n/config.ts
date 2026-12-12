// Alias-free on purpose: node --test imports it directly.
// Adding a language = add its code here, one messages/<code>.json, and its name below.

export const locales = ["en", "ru"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "en";
export const LOCALE_COOKIE = "NYX_LOCALE";

/** Each language in its own words: the switcher never depends on the current language. */
export const localeNames: Record<Locale, string> = { en: "English", ru: "Русский" };

export const isLocale = (v: unknown): v is Locale => locales.includes(v as Locale);
