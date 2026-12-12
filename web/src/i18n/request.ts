import { cookies } from "next/headers";
import { getRequestConfig } from "next-intl/server";
import { defaultLocale, isLocale, LOCALE_COOKIE } from "./config";

// No locale in the URL: the choice lives in a cookie, so every route keeps its address and the
// server renders the right language on the first byte (no flash of English, unlike localStorage).
export default getRequestConfig(async () => {
  const saved = (await cookies()).get(LOCALE_COOKIE)?.value;
  const locale = isLocale(saved) ? saved : defaultLocale;
  return { locale, messages: (await import(`../messages/${locale}.json`)).default };
});
